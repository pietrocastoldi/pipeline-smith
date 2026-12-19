"""Canonical type system for pipeline_smith.schema field types.

All adapters (Spark, Pandas, Polars, …) map from type strings to their
framework-specific equivalents.  ``PRIMITIVE_TYPES`` is the authoritative
set of supported primitives.  ``validate_field_type`` is the entry point
for validating any type string before it is stored in a ``Field``.
"""

from __future__ import annotations

from zoneinfo import available_timezones


PRIMITIVE_TYPES: frozenset[str] = frozenset({
    "string",
    "int",
    "long",
    "double",
    "float",
    "boolean",
    "timestamp",
    "date",
    "binary",
})


def parse_angle_bracket_args(s: str) -> list[str]:
    """Split *s* at commas that are not inside angle brackets.

    Example::

        parse_angle_bracket_args("string,array<int>")
        # → ["string", "array<int>"]
    """
    parts: list[str] = []
    depth = 0
    current: list[str] = []
    for ch in s:
        if ch == "<":
            depth += 1
            current.append(ch)
        elif ch == ">":
            depth -= 1
            current.append(ch)
        elif ch == "," and depth == 0:
            parts.append("".join(current).strip())
            current = []
        else:
            current.append(ch)
    if current:
        parts.append("".join(current).strip())
    return parts


def validate_field_type(type_str: str) -> str:
    """Validate *type_str* and return it unchanged, or raise ``ValueError``.

    Accepts:
    - Any primitive in ``PRIMITIVE_TYPES`` (e.g. ``"string"``, ``"long"``).
    - ``array<T>`` where *T* is itself a valid type.
    - ``map<K,V>`` where *K* and *V* are valid types.
    - ``struct<name:type,...>`` where each *type* is a valid type.

    Inner types are validated recursively, so nested complex types such as
    ``array<map<string,long>>`` are accepted.
    """
    if type_str in PRIMITIVE_TYPES:
        return type_str

    if type_str.startswith("timestamp<") and type_str.endswith(">"):
        time_zone = type_str[10:-1].strip()
        if time_zone not in available_timezones():
            raise ValueError(f"timestamp<> takes an IANA time zone such as UTC or Europe/Rome, got {type_str!r}")
        return type_str

    if type_str.startswith("array<") and type_str.endswith(">"):
        inner = type_str[6:-1].strip()
        if not inner:
            raise ValueError(f"array<> requires an element type, got {type_str!r}")
        validate_field_type(inner)
        return type_str

    if type_str.startswith("map<") and type_str.endswith(">"):
        inner = type_str[4:-1].strip()
        args = parse_angle_bracket_args(inner)
        if len(args) != 2:
            raise ValueError(
                f"map<K,V> requires exactly 2 type arguments, got {len(args)}: {type_str!r}"
            )
        validate_field_type(args[0])
        validate_field_type(args[1])
        return type_str

    if type_str.startswith("struct<") and type_str.endswith(">"):
        inner = type_str[7:-1].strip()
        if not inner:
            raise ValueError(f"struct<> requires at least one field definition, got {type_str!r}")
        for field_def in parse_angle_bracket_args(inner):
            if ":" not in field_def:
                raise ValueError(
                    f"struct field must be 'name:type', got {field_def!r} in {type_str!r}"
                )
            field_type = field_def.partition(":")[2].strip()
            validate_field_type(field_type)
        return type_str

    primitives_list = ", ".join(sorted(PRIMITIVE_TYPES))
    raise ValueError(
        f"Invalid field type {type_str!r}. "
        f"Primitives: {primitives_list}. "
        f"Complex: timestamp<time zone>, array<T>, map<K,V>, struct<name:type,...>"
    )
