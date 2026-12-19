"""Schema model — a named collection of resolved Fields."""

from __future__ import annotations

from dataclasses import dataclass, field
from types import MappingProxyType
from typing import Iterator

from pipeline_smith.schema._field import Field


@dataclass(frozen=True)
class Schema:
    """An immutable dataset schema with resolved fields.

    This is a pure data model.  Backend-specific conversions (Spark
    StructType, Pandas DataFrame, etc.) live in ``pipeline_smith.schema.adapters``.
    """

    name: str
    description: str = ""
    fields: tuple[Field, ...] = field(default_factory=tuple)
    primary_key: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        # Reject duplicate field names
        seen: set[str] = set()
        for schema_field in self.fields:
            if schema_field.name in seen:
                raise ValueError(
                    f"Duplicate field name '{schema_field.name}' in schema '{self.name}'"
                )
            seen.add(schema_field.name)

        unknown_key_columns = [column for column in self.primary_key if column not in seen]
        if unknown_key_columns:
            raise ValueError(
                f"Primary key columns {unknown_key_columns} are not fields of schema '{self.name}'"
            )

        # Build an immutable name → Field index once.  Because the dataclass
        # is frozen we must use object.__setattr__ to set non-declared attrs.
        index = {schema_field.name: schema_field for schema_field in self.fields}
        object.__setattr__(self, "_index", MappingProxyType(index))

    # ------------------------------------------------------------------
    # Introspection helpers
    # ------------------------------------------------------------------

    def field_names(self) -> list[str]:
        """Return field names in declaration order."""
        return [schema_field.name for schema_field in self.fields]

    def column_descriptions(self) -> dict[str, str]:
        """Column name to description, the form ``write_dataframe(column_descriptions=...)``
        takes. Every field is included, an empty string where it has no description, so a
        write clears a description Foundry still holds from an earlier write."""
        return {schema_field.name: schema_field.description for schema_field in self.fields}

    def __getattr__(self, name: str) -> Field:
        # Guard against infinite recursion: __getattr__ is called whenever normal
        # attribute lookup fails, including before _index is set in __post_init__.
        # Without this, accessing self._index here would re-enter __getattr__("_index")
        # → RecursionError.  Raising AttributeError immediately is what Python
        # expects when an attribute simply doesn't exist.
        if name.startswith("_"):
            raise AttributeError(name)
        try:
            return self._index[name]
        except KeyError:
            available = ", ".join(self._index) or "(none)"
            raise AttributeError(
                f"No field '{name}' in schema '{self.name}'. "
                f"Available: {available}"
            ) from None

    def __contains__(self, name: str) -> bool:
        return name in self._index

    def __iter__(self) -> Iterator[Field]:
        return iter(self.fields)

    def __len__(self) -> int:
        return len(self.fields)

    def __repr__(self) -> str:
        return (
            f"Schema(name={self.name!r}, description={self.description!r}, "
            f"fields={self.field_names()})"
        )
