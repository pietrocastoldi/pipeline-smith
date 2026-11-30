import unittest
from unittest.mock import MagicMock

from pyspark.sql import SparkSession

from pipeline_smith.write_dataset import write_spark_dataframe_repartitioned


spark = SparkSession.builder.master("local[1]").appName("test_write_dataset").getOrCreate()


def capture_output():
    """Create a mock output that captures the DataFrame passed to write_dataframe."""
    output = MagicMock()
    output.written = None

    def capture(dataframe, **kwargs):
        output.written = dataframe
        output.write_kwargs = kwargs

    output.write_dataframe.side_effect = capture
    return output


class TestWriteDatasetRowBasedPartitioned(unittest.TestCase):

    def test_produces_expected_number_of_partitions(self):
        dataframe = spark.range(1000)
        output = capture_output()
        write_spark_dataframe_repartitioned(output, dataframe, rows_per_file=100)
        self.assertEqual(output.written.rdd.getNumPartitions(), 10)

        dataframe = spark.range(1050)
        output = capture_output()
        write_spark_dataframe_repartitioned(output, dataframe, rows_per_file=100)
        self.assertEqual(output.written.rdd.getNumPartitions(), 11)

        dataframe = spark.range(50)
        output = capture_output()
        write_spark_dataframe_repartitioned(output, dataframe, rows_per_file=100)
        self.assertEqual(output.written.rdd.getNumPartitions(), 1)


    def test_salt_column_not_in_output(self):
        dataframe = spark.range(200)
        output = capture_output()

        write_spark_dataframe_repartitioned(output, dataframe, rows_per_file=100)

        self.assertNotIn("_salt", output.written.columns)

    def test_partition_columns_passed_to_write(self):
        dataframe = spark.createDataFrame([(1, "a"), (2, "b")], ["number", "region"])
        output = capture_output()

        write_spark_dataframe_repartitioned(output, dataframe, rows_per_file=1, partition_columns=["region"])

        self.assertEqual(output.write_kwargs["partition_cols"], ["region"])



if __name__ == "__main__":
    unittest.main()
