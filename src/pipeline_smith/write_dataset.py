from __future__ import annotations

import math
from typing import TYPE_CHECKING, List, Optional

from pyspark.sql import DataFrame, Window, functions as F


if TYPE_CHECKING:
    from transforms.api._transform import TransformOutput


def write_spark_dataframe_repartitioned(output_to: TransformOutput, df: DataFrame, rows_per_file: int, partition_columns: Optional[List[str]] = None, **kwargs):
    """Write a Spark *dataframe* to *output_to*, repartitioning to target ~*rows_per_file* rows per output file.

    Controls the number and size of output files — avoids the small-file problem (too many tiny files)
    and oversized partitions (too few large files).

    Example — basic usage with a known rows_per_file:

        write_spark_dataframe_repartitioned(output_to=my_output, df=df, rows_per_file=500_000)

    Example — dynamically calculate rows_per_file from previous build metadata:

        TARGET_FILE_SIZE = 150 * 1024 * 1024  # 150 MB

        previous_files = output_to.filesystem().ls(mode="previous")
        total_size = sum(f.size for f in previous_files)

        previous_df = output_to.dataframe(mode="previous", schema=output_to.dataframe(mode="current").schema)
        combined_df = previous_df.unionByName(df)
        combined_rows = combined_df.count()

        rows_per_file = max(1, int(combined_rows * TARGET_FILE_SIZE / total_size))
        output_to.set_mode("replace")
        write_spark_dataframe_repartitioned(output_to=output_to, df=combined_df, rows_per_file=rows_per_file)
    """
    if not hasattr(output_to, "write_dataframe"):
        raise TypeError(f"Expected a TransformOutput with write_dataframe method, got {type(output_to).__name__}")

    if not isinstance(df, DataFrame):
        raise TypeError(f"Expected a PySpark DataFrame, got {type(df).__name__}")

    if rows_per_file < 1:
        raise ValueError(f"rows_per_file must be >= 1, got {rows_per_file}")

    # The count and the write would otherwise each recompute the upstream plan
    df = df.persist()
    total_rows = df.count()
    num_files = max(1, math.ceil(total_rows / rows_per_file))

    df.sparkSession.conf.set("spark.sql.files.maxRecordsPerFile", rows_per_file)

    salt_column = "_salt"
    if partition_columns:
        partition_window = Window.partitionBy(partition_columns)
        partition_count = F.count("*").over(partition_window)
        files_in_partition = F.greatest(F.lit(1), F.floor(partition_count / rows_per_file))
        salted = df.withColumn(salt_column, (F.rand() * files_in_partition).cast("int"))
    else:
        salted = df.withColumn(salt_column, F.monotonically_increasing_id() % num_files)
        partition_columns = []

    repartition_columns = [F.col(column) for column in partition_columns] + [F.col(salt_column)]
    repartitioned = salted.repartition(num_files, *repartition_columns).drop(salt_column)

    output_to.write_dataframe(repartitioned, partition_cols=partition_columns, **kwargs)
