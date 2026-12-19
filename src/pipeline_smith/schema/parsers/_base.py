"""Base protocol for file format parsers."""

from __future__ import annotations

from pathlib import Path
from typing import Any, Protocol, runtime_checkable


class LoadError(Exception):
    """Raised when a file cannot be parsed or is structurally invalid."""


@runtime_checkable
class FileParser(Protocol):
    """Protocol for file-format parsers used by the schema loader.

    Example implementation::

        class JsonParser:
            @property
            def extensions(self) -> frozenset[str]:
                return frozenset({".json"})

            def parse(self, path: Path) -> Any:
                import json
                try:
                    return json.loads(path.read_text(encoding="utf-8"))
                except (json.JSONDecodeError, OSError) as exc:
                    raise LoadError(f"{path}: {exc}") from exc
    """

    @property
    def extensions(self) -> frozenset[str]:
        """File extensions handled by this parser (e.g. ``{'.json'}``).

        The root path passed to the loader (e.g. ``load_field_catalog(root, parser)``)
        is walked using these extensions to discover which files to parse.  Any system
        that manages or mounts the file tree should expose a root path and let
        the loader handle discovery.
        """
        ...

    def parse(self, path: Path) -> Any:
        """Read and parse *path*, returning the deserialised data.

        Raises :exc:`LoadError` on parse or I/O errors.
        """
        ...
