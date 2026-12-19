"""Field catalog loading, schema loading, and ref resolution.

Format-specific I/O is delegated to a :class:`~pipeline_smith.schema.parsers._base.FileParser`
implementation.  The default parser is :class:`~pipeline_smith.schema.parsers.yaml.YamlParser`.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from pydantic import ValidationError

from pipeline_smith.schema._field import Field
from pipeline_smith.schema._schema import Schema
from pipeline_smith.schema._validators import (
    _CatalogFieldValidator,
    _FieldReferenceValidator,
    _InlineFieldValidator,
    _SchemaDefinitionValidator,
)
from pipeline_smith.schema.parsers._base import FileParser, LoadError
from pipeline_smith.schema.parsers.yaml import YamlParser

# Re-exported so that ``from pipeline_smith.schema._loader import LoadError`` keeps working.
__all__ = ["LoadError", "load_field_catalog", "load_schema", "load_all_schemas"]

_DEFAULT_PARSER: FileParser = YamlParser()


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

def load_field_catalog(
    fields_directory: Path,
    parser: FileParser = _DEFAULT_PARSER,
) -> dict[str, Field]:
    """Load all field definitions from *fields_directory*.

    Each file handled by *parser* may contain an arbitrary number of top-level
    keys, each mapping to a field definition dict.

    Returns a flat ``{field_name: Field}`` catalog.  Raises ``LoadError`` on
    invalid definitions and on a field name defined in two files.
    """
    catalog: dict[str, Field] = {}
    field_paths: dict[str, Path] = {}

    for path in _files_in_dir(fields_directory, parser):
        data = parser.parse(path)
        if not isinstance(data, dict):
            raise LoadError(
                f"{path}: expected a mapping at the top level, "
                f"got {type(data).__name__}"
            )
        for field_name, field_data in data.items():
            if not isinstance(field_name, str) or not field_name.strip():
                raise LoadError(
                    f"{path}: field name must be a non-empty string, "
                    f"got {field_name!r}"
                )
            try:
                field_data_normalised = _CatalogFieldValidator.model_validate(field_data)
            except ValidationError as exc:
                raise _to_load_error(exc, path, context=f"field '{field_name}'") from exc
            if field_name in field_paths:
                raise LoadError(f"{path}: field '{field_name}' is already defined in {field_paths[field_name]}")
            field_paths[field_name] = path
            catalog[field_name] = Field(
                name=field_name,
                type=field_data_normalised.type,
                description=field_data_normalised.description,
                nullable=field_data_normalised.nullable,
                accepted_values=tuple(field_data_normalised.accepted_values or ()),
            )

    return catalog


def load_schema(
    path: Path,
    catalog: dict[str, Field],
    parser: FileParser = _DEFAULT_PARSER,
    schemas_root: Path | None = None,
) -> Schema:
    """Parse a single schema file, resolving field refs against *catalog*.

    Raises ``LoadError`` on structural problems, unknown refs, or unknown
    override keys (catches typos like ``nulable`` before they silently pass).
    """
    data = parser.parse(path)
    if not isinstance(data, dict):
        raise LoadError(f"{path}: expected a mapping, got {type(data).__name__}")

    try:
        data_normalised = _SchemaDefinitionValidator.model_validate(data)
    except ValidationError as exc:
        raise _to_load_error(exc, path) from exc

    if schemas_root is not None:
        relative = path.relative_to(schemas_root).with_suffix("")
        name = ".".join(relative.parts)
    else:
        name = path.stem
    resolved: list[Field] = []
    seen_names: set[str] = set()

    for index, field_entry in enumerate(data_normalised.fields):
        if not isinstance(field_entry, dict):
            raise LoadError(
                f"{path}: fields[{index}] must be a mapping, "
                f"got {type(field_entry).__name__}"
            )

        if "ref" in field_entry:
            resolved_field = _resolve_reference(
                field_entry=field_entry, index=index, catalog=catalog, path=path
            )
        else:
            try:
                field_entry_normalised = _InlineFieldValidator.model_validate(field_entry)
            except ValidationError as exc:
                raise _to_load_error(exc, path, context=f"fields[{index}]") from exc
            resolved_field = Field(
                name=field_entry_normalised.name,
                type=field_entry_normalised.type,
                description=field_entry_normalised.description,
                nullable=field_entry_normalised.nullable,
                accepted_values=tuple(field_entry_normalised.accepted_values or ()),
            )

        if resolved_field.name in seen_names:
            raise LoadError(f"{path}: duplicate field name '{resolved_field.name}'")
        seen_names.add(resolved_field.name)
        resolved.append(resolved_field)

    try:
        return Schema(
            name=name,
            description=data_normalised.description,
            fields=tuple(resolved),
            primary_key=tuple(data_normalised.primary_key),
        )
    except ValueError as exception:
        raise LoadError(f"{path}: {exception}") from exception


def load_all_schemas(
    schemas_directory: Path,
    catalog: dict[str, Field],
    parser: FileParser = _DEFAULT_PARSER,
) -> dict[str, Schema]:
    """Load all schema files from *schemas_directory*.

    Returns ``{schema_name: Schema}``.
    Raises ``LoadError`` on duplicate schema names.
    """
    schemas: dict[str, Schema] = {}

    for path in _files_in_dir(schemas_directory, parser):
        schema = load_schema(path, catalog, parser, schemas_root=schemas_directory)
        if schema.name in schemas:
            raise LoadError(
                f"{path}: duplicate schema name '{schema.name}' "
                f"(already loaded from another file)"
            )
        schemas[schema.name] = schema

    return schemas


# ---------------------------------------------------------------------------
# Internal helpers
# ---------------------------------------------------------------------------

def _resolve_reference(
    field_entry: dict[str, Any],
    index: int,
    catalog: dict[str, Field],
    path: Path,
) -> Field:
    """Resolve a ref entry against the catalog and return the final Field."""
    try:
        field_entry_normalised = _FieldReferenceValidator.model_validate(field_entry)
    except ValidationError as exc:
        raise _to_load_error(exc, path, context=f"fields[{index}]") from exc

    ref_name = field_entry_normalised.ref

    if ref_name not in catalog:
        raise LoadError(
            f"{path}: fields[{index}] references unknown field '{ref_name}'. "
            f"Available: {sorted(catalog)}"
        )

    base = catalog[ref_name]

    v = field_entry_normalised
    return Field(
        name=v.name if v.name is not None else base.name,
        type=v.type if v.type is not None else base.type,
        description=v.description if v.description is not None else base.description,
        nullable=v.nullable if v.nullable is not None else base.nullable,
        accepted_values=tuple(v.accepted_values) if v.accepted_values is not None else base.accepted_values,
    )


def _to_load_error(exc: ValidationError, path: Path, context: str = "") -> LoadError:
    """Convert a Pydantic ValidationError into a human-readable LoadError."""
    parts = []
    for error in exc.errors():
        location = error.get("loc", ())
        location_str = " → ".join(str(part) for part in location) if location else ""
        match error["type"]:
            case "extra_forbidden":
                parts.append(f"unknown key '{location_str}'")
            case "missing":
                parts.append(f"missing required key '{location_str}'")
            case _:
                msg = error["msg"]
                parts.append(f"'{location_str}': {msg}" if location_str else msg)

    detail = "; ".join(parts) or str(exc)
    where = f" ({context})" if context else ""
    return LoadError(f"{path}{where}: {detail}")


def _files_in_dir(directory: Path, parser: FileParser) -> list[Path]:
    if not directory.exists():
        return []
    return sorted(
        path
        for ext in parser.extensions
        for path in directory.rglob(f"*{ext}")
        if path.is_file()
    )
