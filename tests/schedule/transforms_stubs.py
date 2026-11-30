"""Stub classes and SDK module bootstrap for find_transforms tests."""
import sys
import types


class StubTransform:
    def __init__(self, output_aliases):
        self._output_aliases = output_aliases


class _InnerTransform:
    def __init__(self, output_aliases):
        self._output_aliases = output_aliases


class StubContainerTransform:
    def __init__(self, output_aliases):
        self._transform = _InnerTransform(output_aliases)


class StubInput:
    def __init__(self, alias):
        self.alias = alias


class StubPipeline:
    def __init__(self):
        self.transforms = []
        self.container_transforms_configurations = []


class StubIncrementalCompute:
    pass


def _build_transform_stub_modules():
    """Return a dict of stub modules for the transforms SDK."""
    modules = {
        "transforms": types.ModuleType("transforms"),
        "transforms.api": types.ModuleType("transforms.api"),
        "transforms.api._incremental": types.ModuleType("transforms.api._incremental"),
        "transforms.api._transform": types.ModuleType("transforms.api._transform"),
        "transforms.api._lightweight": types.ModuleType("transforms.api._lightweight"),
        "transforms.api._lightweight._transform": types.ModuleType("transforms.api._lightweight._transform"),
    }
    modules["transforms.api"].Input = StubInput
    modules["transforms.api"].Pipeline = StubPipeline
    modules["transforms.api._incremental"]._IncrementalCompute = StubIncrementalCompute
    modules["transforms.api._transform"].Transform = StubTransform
    modules["transforms.api._lightweight._transform"].ContainerTransform = StubContainerTransform
    return modules


sys.modules.update(_build_transform_stub_modules())
