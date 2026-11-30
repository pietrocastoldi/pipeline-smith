import contextlib
import importlib
import sys
import textwrap

import pytest

from pipeline_smith.schedule.find_transforms import find_transform_instances


def _write_package(tmp_path, files):
    for relative_path, source in files.items():
        file_path = tmp_path / relative_path
        file_path.parent.mkdir(parents=True, exist_ok=True)
        file_path.write_text(textwrap.dedent(source))


@contextlib.contextmanager
def _tmp_package(tmp_path, package_name, files):
    """Create a temporary Python package, yield the imported root module, then clean up."""
    _write_package(tmp_path, files)
    path_string = str(tmp_path)
    sys.path.insert(0, path_string)
    try:
        yield importlib.import_module(package_name)
    finally:
        modules_to_remove = [
            name for name in sys.modules
            if name == package_name or name.startswith(package_name + ".")
        ]
        for name in modules_to_remove:
            del sys.modules[name]
        sys.path.remove(path_string)


class TestFindTransformInstances:

    def test_two_transforms_in_same_file(self, tmp_path):
        with _tmp_package(tmp_path, "twopkg", {
            "twopkg/__init__.py": "",
            "twopkg/pipelines.py": """\
                from transforms.api._transform import Transform
                from transforms.api._lightweight._transform import ContainerTransform
                regular = Transform(["/output/a"])
                regular.__module__ = __name__
                lightweight = ContainerTransform(["/output/b"])
                lightweight.__module__ = __name__
            """,
        }) as root:
            result = find_transform_instances(root)
            assert set(result.values()) == {"/output/a", "/output/b"}
            assert len(result) == 2

    def test_transform_in_submodule(self, tmp_path):
        with _tmp_package(tmp_path, "parentpkg", {
            "parentpkg/__init__.py": "",
            "parentpkg/subpkg/__init__.py": "",
            "parentpkg/subpkg/pipeline.py": """\
                from transforms.api._transform import Transform
                nested = Transform(["/output/nested"])
                nested.__module__ = __name__
            """,
        }) as root:
            result = find_transform_instances(root)
            assert set(result.values()) == {"/output/nested"}
            assert any("subpkg.pipeline" in key for key in result)

    def test_reexported_transform_not_double_counted(self, tmp_path):
        """A transform re-exported from another module should only be counted in its original module."""
        with _tmp_package(tmp_path, "reexportpkg", {
            "reexportpkg/__init__.py": """\
                from reexportpkg.origin import original
            """,
            "reexportpkg/origin.py": """\
                from transforms.api._transform import Transform
                original = Transform(["/output/original"])
                original.__module__ = __name__
            """,
        }) as root:
            result = find_transform_instances(root)
            aliases = list(result.values())
            assert aliases.count("/output/original") == 1

    def test_transforms_in_module_level_list(self, tmp_path):
        """Generated transforms collected in a TRANSFORMS list are found."""
        with _tmp_package(tmp_path, "listpkg", {
            "listpkg/__init__.py": "",
            "listpkg/generated.py": """\
                from transforms.api._transform import Transform
                def _build(alias):
                    built = Transform([alias])
                    built.__module__ = __name__
                    return built
                TRANSFORMS = [_build("/output/gen_a"), _build("/output/gen_b")]
            """,
        }) as root:
            result = find_transform_instances(root)
            assert set(result.values()) == {"/output/gen_a", "/output/gen_b"}
            assert len(result) == 2

    def test_raises_on_non_module(self):
        with pytest.raises(TypeError, match="Expected a module"):
            find_transform_instances("not_a_module")

    def test_empty_package(self, tmp_path):
        with _tmp_package(tmp_path, "emptypkg", {
            "emptypkg/__init__.py": "",
        }) as root:
            result = find_transform_instances(root)
            assert result == {}
