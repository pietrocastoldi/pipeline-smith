from __future__ import annotations

from pathlib import Path

import pytest

pl = pytest.importorskip("polars")

from pipeline_smith.schema import Field, Schema, load
from pipeline_smith.schema.adapters.polars import to_schema as polars_schema


def test_orders_conversion(fixtures_dir: Path):
    polars_schema_of_orders = polars_schema(schema=load(base_path=fixtures_dir).orders)
    assert len(polars_schema_of_orders) == 5
    assert polars_schema_of_orders["customer_id"] == pl.String()


def test_all_primitive_types_mapped():
    type_to_polars = {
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
    schema = Schema(
        name="all_types",
        fields=tuple(Field(name=f"col_{type_str}", type=type_str) for type_str in type_to_polars),
    )
    assert polars_schema(schema=schema) == pl.Schema(
        {f"col_{type_str}": polars_type for type_str, polars_type in type_to_polars.items()},
    )


@pytest.mark.parametrize("type_str, expected", [
    ("array<string>", pl.List(pl.String())),
    ("map<string,long>", pl.List(pl.Struct({"key": pl.String(), "value": pl.Int64()}))),
    ("struct<city:string,zip:int>", pl.Struct({"city": pl.String(), "zip": pl.Int32()})),
    ("array<map<string,double>>", pl.List(pl.List(pl.Struct({"key": pl.String(), "value": pl.Float64()})))),
])
def test_complex_type(type_str: str, expected: pl.DataType):
    schema = Schema(name="t", fields=(Field(name="f", type=type_str),))
    assert polars_schema(schema=schema) == pl.Schema({"f": expected})
