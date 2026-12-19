"""Field model — a single column definition."""

from __future__ import annotations

import re
from dataclasses import dataclass
from enum import StrEnum
from functools import cached_property
from typing import Any


@dataclass(frozen=True, eq=False)
class Field(str):
    """Immutable representation of a single dataset column.

    This is a pure data model.  Backend-specific conversions (Spark
    StructField, Pandas dtype, etc.) live in ``pipeline_smith.schema.adapters``.

    ``type`` is a validated type string — either a primitive (e.g.
    ``"string"``, ``"long"``) or a complex type (``"array<string>"``,
    ``"map<string,long>"``, ``"struct<city:string,zip:int>"``).
    Use ``validate_field_type`` to check whether a string is a valid type.

    A Field is a ``str`` whose value is its ``name``, so it works wherever a
    column name does: ``pl.col(schema.order_id)``, ``F.col(schema.order_id)``,
    ``df.select(*schema.fields)``, dict keys.  Equality and hashing are str
    semantics, not dataclass semantics (``eq=False``): ``field == "order_id"``
    is True, ``hash(field) == hash("order_id")``, and two Fields with the same
    name are equal whatever their type.  ``str(field)`` and f-strings give the
    bare name; ``repr`` keeps the dataclass form.
    """

    name: str
    type: str
    description: str = ""
    nullable: bool = True
    accepted_values: tuple[str | None, ...] = ()

    def __new__(
        cls,
        name: str,
        type: str,
        description: str = "",
        nullable: bool = True,
        accepted_values: tuple[str | None, ...] = (),
    ) -> Field:
        return super().__new__(cls, name)

    def __getnewargs_ex__(self) -> tuple[tuple[Any, ...], dict[str, Any]]:
        # str's own __getnewargs__ would call __new__ without ``type``: copy and pickle need this.
        return (self.name, self.type), {}

    def __getstate__(self) -> dict[str, Any]:
        # The cached enum is a dynamic class and cannot be pickled: rebuilt on access.
        return {key: value for key, value in self.__dict__.items() if key != "enum"}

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
