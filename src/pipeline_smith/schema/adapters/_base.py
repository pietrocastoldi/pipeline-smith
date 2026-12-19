"""Base class for framework-specific type adapters."""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Any, ClassVar

from pipeline_smith.schema._schema import Schema
from pipeline_smith.schema._types import PRIMITIVE_TYPES


class TypeAdapter(ABC):
    """Base class for framework-specific type adapters.

    Subclasses that declare ``_type_map`` as a class attribute have it
    validated at class-definition time: every type in ``PRIMITIVE_TYPES``
    must have an entry.  This ensures an adapter is never silently incomplete
    when a new primitive is added to the type system.

    Complex parameterised types (``array<T>``, ``map<K,V>``, ``struct<...>``)
    are open-ended and cannot be enumerated upfront; adapters handle them
    at runtime (e.g. via ``_build_spark_type`` in ``PySparkAdapter``).
    """

    _type_map: ClassVar[dict[str, Any]]

    def __init_subclass__(cls, **kwargs: object) -> None:
        super().__init_subclass__(**kwargs)
        if "_type_map" in cls.__dict__:
            missing = PRIMITIVE_TYPES - set(cls._type_map)
            if missing:
                raise RuntimeError(
                    f"{cls.__name__} is missing mappings for primitive types: "
                    f"{sorted(missing)}"
                )

    @classmethod
    @abstractmethod
    def to_schema(cls, schema: Schema) -> Any:
        """Convert a ``Schema`` to the framework-specific schema type."""
