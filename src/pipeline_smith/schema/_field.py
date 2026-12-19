"""Field model — a single column definition."""

from __future__ import annotations

import re
from dataclasses import dataclass
from enum import StrEnum
from functools import cached_property


@dataclass(frozen=True)
class Field:
    """Immutable representation of a single dataset column.

    This is a pure data model.  Backend-specific conversions (Spark
    StructField, Pandas dtype, etc.) live in ``pipeline_smith.schema.adapters``.

    ``type`` is a validated type string — either a primitive (e.g.
    ``"string"``, ``"long"``) or a complex type (``"array<string>"``,
    ``"map<string,long>"``, ``"struct<city:string,zip:int>"``).
    Use ``validate_field_type`` to check whether a string is a valid type.
    """

    name: str
    type: str
    description: str = ""
    nullable: bool = True
    accepted_values: tuple[str | None, ...] = ()

    def __post_init__(self) -> None:
        # None follows nullable, so a ref overriding nullable stays consistent.
        # Foundry's is_in fails null rows unless None is listed.
        values = tuple(value for value in self.accepted_values if value is not None)
        object.__setattr__(self, "accepted_values", (*values, None) if values and self.nullable else values)

    @cached_property
    def enum(self) -> type[StrEnum] | None:
        """``accepted_values`` as a StrEnum named after the field
        (``principal_type`` -> ``PrincipalType``), members upper-cased
        (``"live"`` -> ``LIVE``), without the None a nullable field adds.
        None when the field has no accepted values.
        For ``is_in`` pass ``accepted_values``: Polars casts a list of enum
        members to its Enum type and fails on any value outside it."""
        if not self.accepted_values:
            return None
        return StrEnum(
            "".join(part.capitalize() for part in self.name.split("_")),
            {re.sub(r"\W", "_", value).upper(): value for value in self.accepted_values if value is not None},
        )
