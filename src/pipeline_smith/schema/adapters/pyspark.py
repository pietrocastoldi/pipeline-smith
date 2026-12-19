"""PySpark adapter — converts Field and Schema to Spark types."""

from __future__ import annotations

from pyspark.sql import types as T

from pipeline_smith.schema._field import Field
from pipeline_smith.schema._schema import Schema
from pipeline_smith.schema._types import parse_angle_bracket_args
from pipeline_smith.schema.adapters._base import TypeAdapter


class PySparkAdapter(TypeAdapter):
    """Maps type strings to PySpark DataType and converts schemas to StructType."""

    _type_map: dict[str, T.DataType] = {
        "string":    T.StringType(),
        "int":       T.IntegerType(),
        "long":      T.LongType(),
        "double":    T.DoubleType(),
        "float":     T.FloatType(),
        "boolean":   T.BooleanType(),
        "timestamp": T.TimestampType(),
        "date":      T.DateType(),
        "binary":    T.BinaryType(),
    }

    @classmethod
    def _build_spark_type(cls, type_str: str) -> T.DataType:
        """Convert a validated type string to a PySpark DataType.

        Handles primitives via ``_type_map`` and recursively builds
        ``ArrayType``, ``MapType``, and ``StructType`` for complex types.
        """
        if type_str in cls._type_map:
            return cls._type_map[type_str]

        # Spark timestamps carry no zone: every instant is stored as UTC.
        if type_str.startswith("timestamp<") and type_str.endswith(">"):
            return T.TimestampType()

        if type_str.startswith("array<") and type_str.endswith(">"):
            inner = type_str[6:-1].strip()
            return T.ArrayType(cls._build_spark_type(inner), containsNull=True)

        if type_str.startswith("map<") and type_str.endswith(">"):
            key_str, val_str = parse_angle_bracket_args(type_str[4:-1].strip())
            return T.MapType(cls._build_spark_type(key_str), cls._build_spark_type(val_str), valueContainsNull=True)

        if type_str.startswith("struct<") and type_str.endswith(">"):
            struct_fields = []
            for field_def in parse_angle_bracket_args(type_str[7:-1].strip()):
                field_name, _, field_type = field_def.partition(":")
                struct_fields.append(
                    T.StructField(field_name.strip(), cls._build_spark_type(field_type.strip()))
                )
            return T.StructType(struct_fields)

        raise ValueError(f"Cannot convert type to Spark DataType: {type_str!r}")

    @classmethod
    def _to_struct_field(cls, field: Field) -> T.StructField:
        return T.StructField(
            name=field.name,
            dataType=cls._build_spark_type(field.type),
            nullable=field.nullable,
            metadata={"description": field.description} if field.description else {},
        )

    @classmethod
    def to_schema(cls, schema: Schema) -> T.StructType:
        """Convert a Schema to a PySpark StructType."""
        return T.StructType([cls._to_struct_field(schema_field) for schema_field in schema.fields])

    @classmethod
    def to_column_types(cls, schema: Schema) -> dict[str, T.DataType]:
        """Column name to Spark DataType, the form ``E.schema().equals`` takes."""
        return {schema_field.name: cls._build_spark_type(schema_field.type) for schema_field in schema.fields}


to_schema = PySparkAdapter.to_schema
to_column_types = PySparkAdapter.to_column_types
