"""SchemaStore — immutable schema store with chained attribute access."""

from __future__ import annotations

from pathlib import Path
from types import MappingProxyType
from typing import Iterator, Mapping

from pipeline_smith.schema._loader import load_all_schemas, load_field_catalog
from pipeline_smith.schema._schema import Schema


class SchemaStore:
    """Immutable store of schemas, accessible via chained attributes.

    Usage::

        from pipeline_smith.schema import load

        store = load("/path/to/definitions")

        schema = store.orders               # flat schema
        schema = store.americas.orders      # nested namespace — returns SchemaStore
        "americas.orders" in store          # membership test
        list(store)                         # → ["americas.orders", "orders", ...]
    """

    def __init__(self, schemas: Mapping[str, Schema]) -> None:
        self._schemas: Mapping[str, Schema] = MappingProxyType(dict(schemas))

    # ------------------------------------------------------------------
    # Lookup
    # ------------------------------------------------------------------

    def __getattr__(self, name: str) -> Schema | SchemaStore:
        # Guard: _schemas is not yet in __dict__ between __new__ and the end
        # of __init__.  Any probe for it (debugger, copy, pickle) would
        # re-enter __getattr__ and recurse.  Raising AttributeError is the
        # correct signal that the attribute simply doesn't exist.
        if name.startswith("_"):
            raise AttributeError(name)
        if name in self._schemas:
            return self._schemas[name]
        prefix = f"{name}."
        sub = {k[len(prefix):]: v for k, v in self._schemas.items() if k.startswith(prefix)}
        if sub:
            return SchemaStore(sub)
        available = ", ".join(sorted(self._schemas)) or "(none)"
        raise AttributeError(
            f"No schema '{name}' in store. Available: {available}"
        )

    def __contains__(self, name: str) -> bool:
        return name in self._schemas

    def __iter__(self) -> Iterator[str]:
        return iter(sorted(self._schemas))

    def __len__(self) -> int:
        return len(self._schemas)

    def __repr__(self) -> str:
        return f"SchemaStore({sorted(self._schemas)})"


def load(base_path: str | Path) -> SchemaStore:
    """Build a :class:`SchemaStore` by scanning *base_path* for field and schema files.

    Expected layout::

        base_path/
        ├── fields/     ← ``*.yaml`` / ``*.yml`` field catalog files
        └── schemas/    ← ``*.yaml`` / ``*.yml`` schema files
    """
    path = Path(base_path).resolve()
    catalog = load_field_catalog(path / "fields")
    schemas = load_all_schemas(path / "schemas", catalog)
    return SchemaStore(schemas)
