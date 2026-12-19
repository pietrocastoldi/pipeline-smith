"""YAML file format parser."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import yaml

from pipeline_smith.schema.parsers._base import LoadError


class YamlParser:
    """Parser for ``*.yaml`` / ``*.yml`` files."""

    @property
    def extensions(self) -> frozenset[str]:
        return frozenset({".yaml", ".yml"})

    def parse(self, path: Path) -> Any:
        try:
            with path.open(mode="r", encoding="utf-8") as f:
                return yaml.safe_load(f)
        except yaml.YAMLError as exc:
            raise LoadError(f"{path}: YAML parse error — {exc}") from exc
        except OSError as exc:
            raise LoadError(f"{path}: cannot read file — {exc}") from exc
