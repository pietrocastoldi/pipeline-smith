from __future__ import annotations

import polars as pl

from pipeline_smith.schema._schema import Schema
from pipeline_smith.schema._types import parse_angle_bracket_args
from pipeline_smith.schema.adapters._base import TypeAdapter


class PolarsAdapter(TypeAdapter):
    """Maps type strings to Polars data types and converts schemas to pl.Schema.

    Polars has no column nullability or metadata, so ``nullable`` and
    ``description`` are dropped. Polars has no map type either: ``map<K,V>``
    becomes ``list<struct<key,value>>``, the shape Arrow gives a Spark map.
    """

    _type_map: dict[str, pl.DataType] = {
        "string":    pl.String(),
        "int":       pl.Int32(),
        "long":      pl.Int64(),
        "double":    pl.Float64(),
        "float":     pl.Float32(),
        "boolean":   pl.Boolean(),
        "timestamp": pl.Datetime(time_unit="us"),
        "date":      pl.Date(),
        "binary":    pl.Binary(),
    }

    @classmethod
    def _build_polars_type(cls, type_str: str) -> pl.DataType:
        if type_str in cls._type_map:
            return cls._type_map[type_str]

        if type_str.startswith("timestamp<") and type_str.endswith(">"):
            return pl.Datetime(time_unit="us", time_zone=type_str[10:-1].strip())

        if type_str.startswith("array<") and type_str.endswith(">"):
            return pl.List(inner=cls._build_polars_type(type_str=type_str[6:-1].strip()))

        if type_str.startswith("map<") and type_str.endswith(">"):
            key_str, value_str = parse_angle_bracket_args(s=type_str[4:-1].strip())
            return pl.List(
                inner=pl.Struct(
                    fields={
                        "key": cls._build_polars_type(type_str=key_str),
                        "value": cls._build_polars_type(type_str=value_str),
                    },
                ),
            )

        if type_str.startswith("struct<") and type_str.endswith(">"):
            struct_fields = {}
            for field_def in parse_angle_bracket_args(s=type_str[7:-1].strip()):
                field_name, _, field_type = field_def.partition(":")
                struct_fields[field_name.strip()] = cls._build_polars_type(type_str=field_type.strip())
            return pl.Struct(fields=struct_fields)

        raise ValueError(f"Cannot convert type to Polars data type: {type_str!r}")

    @classmethod
    def to_schema(cls, schema: Schema) -> pl.Schema:
        """Convert a Schema to a Polars Schema."""
        return pl.Schema(
            {schema_field.name: cls._build_polars_type(type_str=schema_field.type) for schema_field in schema.fields},
        )

    @classmethod
    def to_column_types(cls, schema: Schema) -> dict[str, pl.DataType]:
        """Column name to Polars data type, the form ``E.schema().equals`` takes."""
        return {schema_field.name: cls._build_polars_type(type_str=schema_field.type) for schema_field in schema.fields}


to_schema = PolarsAdapter.to_schema
to_column_types = PolarsAdapter.to_column_types
