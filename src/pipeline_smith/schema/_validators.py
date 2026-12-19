"""Pydantic models for validating raw parsed input before constructing domain objects."""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, ConfigDict, Field as PydanticField, field_validator

from pipeline_smith.schema._types import validate_field_type


class _WithDescription(BaseModel):
    """Mixin: coerce null description to empty string."""

    description: str = ""

    @field_validator("description", mode="before")
    @classmethod
    def _coerce_null_description(cls, value: Any) -> str:
        return "" if value is None else value


class _WithAcceptedValues(BaseModel):
    """Mixin: optional closed list of values a column may hold."""

    accepted_values: list[str] | None = None

    @field_validator("accepted_values")
    @classmethod
    def _validate_accepted_values(cls, value: list[str] | None) -> list[str] | None:
        if value is not None and (not value or len(set(value)) != len(value)):
            raise ValueError("accepted_values must be a non-empty list without repeats")
        return value


class _CatalogFieldValidator(_WithDescription, _WithAcceptedValues):
    """A field definition as it appears in the field catalog."""

    model_config = ConfigDict(extra="forbid", coerce_numbers_to_str=True)

    type: str
    nullable: bool = True

    @field_validator("type", mode="before")
    @classmethod
    def _validate_type(cls, value: Any) -> str:
        return validate_field_type(str(value))


class _FieldReferenceValidator(_WithAcceptedValues):
    """A schema field entry that pulls its definition from the catalog."""

    model_config = ConfigDict(extra="forbid")

    ref: str
    name: str | None = None          # if set, renames the field in this schema
    type: str | None = None
    description: str | None = None
    nullable: bool | None = None

    @field_validator("type", mode="before")
    @classmethod
    def _validate_type(cls, value: Any) -> str | None:
        if value is None:
            return None
        return validate_field_type(str(value))

    @field_validator("name", mode="before")
    @classmethod
    def _reject_empty_or_whitespace_name(cls, value: Any) -> Any:
        if isinstance(value, str) and not value.strip():
            raise ValueError("name must not be empty or whitespace-only")
        return value


class _WithName(BaseModel):
    """Mixin: reject empty or whitespace-only names."""

    name: str = PydanticField(min_length=1)

    @field_validator("name", mode="before")
    @classmethod
    def _reject_empty_or_whitespace_name(cls, value: Any) -> Any:
        if isinstance(value, str) and not value.strip():
            raise ValueError("name must not be empty or whitespace-only")
        return value


class _InlineFieldValidator(_WithDescription, _WithName, _WithAcceptedValues):
    """A schema field entry defined inline (not referencing the catalog)."""

    model_config = ConfigDict(extra="forbid", coerce_numbers_to_str=True)

    type: str
    nullable: bool = True

    @field_validator("type", mode="before")
    @classmethod
    def _validate_type(cls, value: Any) -> str:
        return validate_field_type(str(value))


class _SchemaDefinitionValidator(_WithDescription):
    """Top-level structure of a schema YAML file."""

    model_config = ConfigDict(extra="forbid", coerce_numbers_to_str=True)

    fields: list[Any] = []
    primary_key: list[str] = []
