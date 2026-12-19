"""Tests for pipeline_smith.schema.adapters.pyspark."""

from __future__ import annotations

from pathlib import Path

import pytest

pyspark = pytest.importorskip("pyspark")

from pyspark.sql import types as T

from pipeline_smith.schema import Field, Schema, load
from pipeline_smith.schema.adapters.pyspark import to_schema as pyspark_schema


@pytest.fixture(scope="module")
def registry(fixtures_dir: Path):
    return load(fixtures_dir)


class TestToSchema:
    def test_orders_conversion(self, registry):
        struct_type = pyspark_schema(registry.orders)
        assert len(struct_type.fields) == 5
        # nullable passes through to StructField
        assert struct_type["customer_id"].nullable is False
        # description populates StructField metadata
        assert struct_type["customer_id"].metadata["description"] == (
            "Unique customer identifier from CRM"
        )

    def test_all_primitive_types_mapped(self):
        """Every primitive type string maps to a valid Spark DataType."""
        type_to_spark = {
            "string":    T.StringType,
            "int":       T.IntegerType,
            "long":      T.LongType,
            "double":    T.DoubleType,
            "float":     T.FloatType,
            "boolean":   T.BooleanType,
            "timestamp": T.TimestampType,
            "date":      T.DateType,
            "binary":    T.BinaryType,
        }
        fields = tuple(
            Field(name=f"col_{type_str}", type=type_str, nullable=False)
            for type_str in type_to_spark
        )
        schema = Schema(name="all_types", fields=fields)
        struct_type = pyspark_schema(schema)

        for type_str, spark_type_class in type_to_spark.items():
            spark_field = struct_type[f"col_{type_str}"]
            assert isinstance(spark_field.dataType, spark_type_class), (
                f"{type_str} should map to {spark_type_class.__name__}"
            )

    @pytest.mark.parametrize("type_str, expected", [
        ("array<string>", T.StructType([
            T.StructField("f", T.ArrayType(T.StringType(), True)),
        ])),
        ("map<string,long>", T.StructType([
            T.StructField("f", T.MapType(T.StringType(), T.LongType(), valueContainsNull=True)),
        ])),
        ("struct<city:string,zip:int>", T.StructType([
            T.StructField("f", T.StructType([
                T.StructField("city", T.StringType()),
                T.StructField("zip", T.IntegerType()),
            ])),
        ])),
        ("array<map<string,double>>", T.StructType([
            T.StructField("f", T.ArrayType(T.MapType(T.StringType(), T.DoubleType(), valueContainsNull=True), True)),
        ])),
    ])
    def test_complex_type(self, type_str: str, expected: T.StructType):
        schema = Schema(name="t", fields=(Field(name="f", type=type_str),))
        assert pyspark_schema(schema) == expected
