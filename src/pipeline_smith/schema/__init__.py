"""pipeline_smith.schema — single source of truth for Palantir Foundry dataset schemas.

Usage::

    from pipeline_smith.schema import load

    store = load("path/to/definitions")

    schema = store.orders               # flat schema
    schema = store.americas.orders      # nested namespace
    field  = schema.customer_id         # field access

    # PySpark adapter
    from pipeline_smith.schema.adapters import pyspark

    struct_type = pyspark.to_schema(schema)
"""

from __future__ import annotations

from pipeline_smith.schema._field import Field
from pipeline_smith.schema.parsers._base import FileParser, LoadError
from pipeline_smith.schema.parsers.yaml import YamlParser
from pipeline_smith.schema._store import SchemaStore, load
from pipeline_smith.schema._schema import Schema
from pipeline_smith.schema._types import PRIMITIVE_TYPES, validate_field_type

__all__ = [
    "Field",
    "FileParser",
    "load",
    "LoadError",
    "PRIMITIVE_TYPES",
    "Schema",
    "SchemaStore",
    "validate_field_type",
    "YamlParser",
]
