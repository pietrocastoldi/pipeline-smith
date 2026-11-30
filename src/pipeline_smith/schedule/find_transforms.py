"""
Collect Transform output aliases from a package — useful for populating
``schedule_build_target`` when registering Foundry schedules via API.

See: https://www.linkedin.com/posts/pietro-castoldi_palantir-foundry-dataengineering-activity-7424402566383484928-uaPj
"""

import importlib
import inspect
import logging
import pkgutil
from types import ModuleType
from typing import Dict, List

from transforms.api._lightweight._transform import ContainerTransform
from transforms.api._transform import Transform

logger = logging.getLogger(__name__)


def find_transform_instances(root_module: ModuleType) -> Dict[str, str]:
    """Walk *root_module* and sub-modules, returning ``{"<module>:<index>": alias}`` for every transform output.

    Transforms are collected from module attributes and from module-level
    lists/tuples of transforms (the Foundry transform-generation pattern).
    """
    if not isinstance(root_module, ModuleType):
        raise TypeError(f"Expected a module/package, got {type(root_module).__name__}")

    module_names = [root_module.__name__]
    if hasattr(root_module, "__path__"):
        module_names.extend(
            module.name for module in pkgutil.walk_packages(root_module.__path__, prefix=f"{root_module.__name__}.")
        )

    result = {}
    for full_name in module_names:
        try:
            module = importlib.import_module(full_name)
        except Exception as exc:
            logger.warning("Could not import %s – skipped (%s)", full_name, exc)
            continue

        aliases = []
        seen_transform_ids = set()
        for _, obj in inspect.getmembers(module):
            members = obj if isinstance(obj, (list, tuple)) else [obj]
            for member in members:
                if getattr(member, "__module__", None) != full_name:
                    continue
                if id(member) in seen_transform_ids:
                    continue
                if isinstance(member, ContainerTransform):
                    seen_transform_ids.add(id(member))
                    aliases.extend(member._transform._output_aliases)
                elif isinstance(member, Transform):
                    seen_transform_ids.add(id(member))
                    aliases.extend(member._output_aliases)

        for idx, alias in enumerate(aliases):
            result[f"{full_name}_{idx}"] = alias

    return result
