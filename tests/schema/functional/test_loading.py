"""Functional tests for field catalog and schema loading."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest

from pipeline_smith.schema import LoadError
from pipeline_smith.schema._loader import load_all_schemas, load_field_catalog, load_schema


class _JsonLikeParser:
    """Minimal in-memory parser used to exercise the FileParser protocol."""

    def __init__(self, data: dict[str, Any]) -> None:
        self._data = data

    @property
    def extensions(self) -> frozenset[str]:
        return frozenset({".fake"})

    def parse(self, path: Path) -> Any:
        return self._data


class TestLoadFieldCatalog:
    def test_missing_directory_returns_empty(self, tmp_path: Path):
        catalog = load_field_catalog(tmp_path / "nonexistent")
        assert catalog == {}

    def test_yml_extension_supported(self, tmp_path: Path):
        (tmp_path / "fields.yml").write_text("col:\n  type: string\n  nullable: false\n")
        catalog = load_field_catalog(tmp_path)
        assert "col" in catalog
        assert catalog["col"].nullable is False

    def test_duplicate_field_across_files_raises(self, tmp_path: Path):
        (tmp_path / "a.yaml").write_text("col:\n  type: string\n")
        (tmp_path / "b.yaml").write_text("col:\n  type: long\n")
        with pytest.raises(LoadError, match="already defined in"):
            load_field_catalog(tmp_path)

    def test_missing_type_raises(self, tmp_path: Path):
        (tmp_path / "f.yaml").write_text("col:\n  description: no type here\n")
        with pytest.raises(LoadError, match="missing required key 'type'"):
            load_field_catalog(tmp_path)

    @pytest.mark.parametrize("type_str", ["bigdecimal", "array<bigdecimal>", "map<string>"])
    def test_invalid_type_raises(self, tmp_path: Path, type_str: str):
        (tmp_path / "f.yaml").write_text(f"col:\n  type: {type_str}\n")
        with pytest.raises(LoadError, match="field 'col'.*'type'"):
            load_field_catalog(tmp_path)

    def test_unknown_key_in_catalog_raises(self, tmp_path: Path):
        (tmp_path / "f.yaml").write_text("col:\n  type: string\n  nulable: false\n")
        with pytest.raises(LoadError, match="unknown key.*nulable"):
            load_field_catalog(tmp_path)

    @pytest.mark.parametrize("yaml_content", [
        "123:\n  type: string\n",
        '"":\n  type: string\n',
    ])
    def test_invalid_field_name_raises(self, tmp_path: Path, yaml_content: str):
        (tmp_path / "f.yaml").write_text(yaml_content)
        with pytest.raises(LoadError, match="field name must be a non-empty string"):
            load_field_catalog(tmp_path)

    def test_non_mapping_top_level_raises(self, tmp_path: Path):
        (tmp_path / "f.yaml").write_text("- item1\n- item2\n")
        with pytest.raises(LoadError, match="expected a mapping"):
            load_field_catalog(tmp_path)

    def test_nullable_defaults_to_true(self, tmp_path: Path):
        (tmp_path / "f.yaml").write_text("col:\n  type: string\n")
        catalog = load_field_catalog(tmp_path)
        assert catalog["col"].nullable is True

    @pytest.mark.parametrize("field_name, type_str", [
        ("tags", "array<string>"),
        ("attrs", "map<string,long>"),
        ("address", "struct<city:string,zip:int>"),
    ])
    def test_complex_type_loaded(self, tmp_path: Path, field_name: str, type_str: str):
        (tmp_path / "f.yaml").write_text(f"{field_name}:\n  type: {type_str}\n")
        catalog = load_field_catalog(tmp_path)
        assert catalog[field_name].type == type_str

    def test_custom_parser_is_used(self, tmp_path: Path):
        (tmp_path / "f.fake").write_text("")
        parser = _JsonLikeParser({"col": {"type": "string"}})
        catalog = load_field_catalog(fields_directory=tmp_path, parser=parser)
        assert "col" in catalog

    def test_fields_loaded_from_nested_subdirectories(self, tmp_path: Path):
        deep = tmp_path / "a" / "b"
        deep.mkdir(parents=True)
        (deep / "f.yaml").write_text("deep_col:\n  type: boolean\n")
        catalog = load_field_catalog(tmp_path)
        assert "deep_col" in catalog


class TestLoadSchema:
    def test_schema_name_derived_from_filename(self, tmp_path: Path):
        schema_file = tmp_path / "my_schema.yaml"
        schema_file.write_text("fields: []\n")
        schema = load_schema(schema_file, {})
        assert schema.name == "my_schema"

    def test_name_key_in_yaml_raises(self, tmp_path: Path):
        schema_file = tmp_path / "s.yaml"
        schema_file.write_text("name: legacy\nfields: []\n")
        with pytest.raises(LoadError, match="unknown key 'name'"):
            load_schema(schema_file, {})

    def test_unknown_ref_raises(self, tmp_path: Path):
        schema_file = tmp_path / "bad.yaml"
        schema_file.write_text("fields:\n  - ref: does_not_exist\n")
        with pytest.raises(LoadError, match="unknown field 'does_not_exist'"):
            load_schema(schema_file, {})

    @pytest.mark.parametrize("yaml_content", [
        "fields:\n  - ref: customer_id\n  - ref: customer_id\n",
        "fields:\n  - ref: customer_id\n  - ref: customer_email\n    name: customer_id\n",
    ], ids=["same_ref_twice", "rename_collision"])
    def test_duplicate_field_raises(self, tmp_path: Path, fixtures_dir: Path, yaml_content: str):
        (tmp_path / "s.yaml").write_text(yaml_content)
        catalog = load_field_catalog(fixtures_dir / "fields")
        with pytest.raises(LoadError, match="duplicate field name 'customer_id'"):
            load_schema(tmp_path / "s.yaml", catalog)

    def test_ref_rename(self, tmp_path: Path, fixtures_dir: Path):
        schema_file = tmp_path / "s.yaml"
        schema_file.write_text(
            "fields:\n"
            "  - ref: customer_email\n"
            "    name: billing_email\n"
            "    nullable: false\n"
            "  - ref: customer_id\n"
            "    name: vendor_id\n"
        )
        catalog = load_field_catalog(fixtures_dir / "fields")
        schema = load_schema(schema_file, catalog)

        # renamed with override
        billing_email_field = schema.billing_email
        assert billing_email_field.type == "string"
        assert billing_email_field.nullable is False

        # renamed without overrides — catalog properties preserved
        vendor_id_field = schema.vendor_id
        source = catalog["customer_id"]
        assert vendor_id_field.type == source.type
        assert vendor_id_field.nullable == source.nullable
        assert vendor_id_field.description == source.description

    @pytest.mark.parametrize("yaml_content, match", [
        ('fields:\n  - name: ""\n    type: string\n', r"fields\[0\]"),
        ('fields:\n  - name: "   "\n    type: string\n', r"fields\[0\]"),
    ])
    def test_invalid_inline_name_raises(self, tmp_path: Path, yaml_content: str, match: str):
        (tmp_path / "s.yaml").write_text(yaml_content)
        with pytest.raises(LoadError, match=match):
            load_schema(tmp_path / "s.yaml", {})

    @pytest.mark.parametrize("name_value", ['""', '"   "'], ids=["empty", "whitespace"])
    def test_ref_rename_to_empty_or_whitespace_raises(
        self, tmp_path: Path, fixtures_dir: Path, name_value: str,
    ):
        schema_file = tmp_path / "s.yaml"
        schema_file.write_text(
            "fields:\n"
            "  - ref: customer_id\n"
            f"    name: {name_value}\n"
        )
        catalog = load_field_catalog(fixtures_dir / "fields")
        with pytest.raises(LoadError, match="name must not be empty"):
            load_schema(schema_file, catalog)

    @pytest.mark.parametrize("override, match", [
        ("type: bigdecimal", r"fields\[0\]"),
        ("nulable: false", "unknown key.*nulable"),
    ])
    def test_ref_invalid_override_raises(
        self, tmp_path: Path, fixtures_dir: Path, override: str, match: str,
    ):
        schema_file = tmp_path / "bad.yaml"
        schema_file.write_text(f"fields:\n  - ref: customer_id\n    {override}\n")
        catalog = load_field_catalog(fixtures_dir / "fields")
        with pytest.raises(LoadError, match=match):
            load_schema(schema_file, catalog)

    @pytest.mark.parametrize("yaml_content, match", [
        ("fields: [unclosed bracket\n", "YAML parse error"),
        ("- item1\n- item2\n", "expected a mapping"),
        ("fields:\n  - just_a_string\n", r"fields\[0\] must be a mapping"),
    ])
    def test_malformed_schema_raises(self, tmp_path: Path, yaml_content: str, match: str):
        (tmp_path / "bad.yaml").write_text(yaml_content)
        with pytest.raises(LoadError, match=match):
            load_schema(tmp_path / "bad.yaml", {})


class TestLoadAllSchemas:
    def test_duplicate_schema_name_raises(self, tmp_path: Path):
        (tmp_path / "dup.yaml").write_text("fields: []\n")
        (tmp_path / "dup.yml").write_text("fields: []\n")
        with pytest.raises(LoadError, match="duplicate schema name 'dup'"):
            load_all_schemas(tmp_path, {})


def test_accepted_values_end_with_none_when_nullable(tmp_path: Path):
    """The YAML lists only real values; the lib adds None for a nullable field and the enum leaves it out."""
    catalog = load_field_catalog(tmp_path / "fields")
    (tmp_path / "orders.yaml").write_text(
        "fields:\n"
        "  - name: tier\n"
        "    type: string\n"
        "    accepted_values: [FREE, PRO]\n"
        "  - name: status\n"
        "    type: string\n"
        "    nullable: false\n"
        "    accepted_values: [OPEN, CLOSED]\n"
    )
    schema = load_schema(tmp_path / "orders.yaml", catalog)
    assert schema.tier.accepted_values == ("FREE", "PRO", None)
    assert schema.status.accepted_values == ("OPEN", "CLOSED")
    assert [member.value for member in schema.tier.enum] == ["FREE", "PRO"]


def test_ref_setting_nullable_false_drops_none(tmp_path: Path):
    """A ref that makes a nullable shared field non-nullable must not inherit its None."""
    (tmp_path / "fields").mkdir()
    (tmp_path / "fields" / "common.yaml").write_text("tier:\n  type: string\n  accepted_values: [FREE, PRO]\n")
    catalog = load_field_catalog(tmp_path / "fields")
    (tmp_path / "orders.yaml").write_text("fields:\n  - ref: tier\n    nullable: false\n")
    assert load_schema(tmp_path / "orders.yaml", catalog).tier.accepted_values == ("FREE", "PRO")


def test_null_in_accepted_values_yaml_raises(tmp_path: Path):
    (tmp_path / "orders.yaml").write_text("fields:\n  - name: tier\n    type: string\n    accepted_values: [FREE, null]\n")
    with pytest.raises(LoadError, match="orders.yaml"):
        load_schema(tmp_path / "orders.yaml", {})
