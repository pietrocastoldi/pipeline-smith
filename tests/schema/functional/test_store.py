"""End-to-end tests for SchemaStore loading and lookup.

Fixture layout used by these tests:

    tests/fixtures/
        fields/
            common.yaml                 customer_id, customer_email, created_at, updated_at
            customer.yaml               customer_name
        schemas/
            customers.yaml
            orders.yaml
            americas/
                orders.yaml             same stem as root orders -- coexists as americas.orders
            europe/
                orders.yaml             same stem as root orders -- coexists as europe.orders
"""

from __future__ import annotations

from pathlib import Path

import pytest

from pipeline_smith.schema import Schema, SchemaStore, load


class TestLoad:
    def test_iter_lists_all_schemas_sorted(self, fixtures_dir: Path):
        store = load(fixtures_dir)
        assert list(store) == [
            "americas.orders", "customers", "europe.orders", "orders",
        ]

    def test_load_empty_dir(self, tmp_path: Path):
        store = load(tmp_path)
        assert list(store) == []


class TestLookup:
    def test_schema_access_and_field_resolution(self, fixtures_dir: Path):
        """Full round-trip: load -> schema access -> field properties."""
        store = load(fixtures_dir)
        orders = store.orders
        assert isinstance(orders, Schema)
        assert orders.name == "orders"
        assert orders.description == "Order events from ERP system"
        assert orders.field_names() == [
            "customer_id", "customer_email", "order_id", "amount", "created_at",
        ]

        # catalog ref without overrides — catalog values preserved
        assert orders.customer_id.type == "string"
        assert orders.customer_id.nullable is False
        assert orders.customer_id.description == "Unique customer identifier from CRM"

        # catalog ref with overrides
        assert orders.customer_email.nullable is False
        assert orders.customer_email.description == "Billing email"

        # inline field
        assert orders.amount.type == "double"
        assert orders.amount.nullable is False
        assert orders.amount.description == "Order total in CHF"

    def test_namespace_returns_sub_store(self, fixtures_dir: Path):
        """Intermediate namespace access returns a SchemaStore with relative keys."""
        store = load(fixtures_dir)
        americas = store.americas
        assert isinstance(americas, SchemaStore)
        assert list(americas) == ["orders"]
        assert "orders" in americas

    @pytest.mark.parametrize("access", [
        lambda s: s.unknown,
        lambda s: s.americas.nonexistent,
    ])
    def test_missing_schema_raises(self, fixtures_dir: Path, access):
        store = load(fixtures_dir)
        with pytest.raises(AttributeError):
            access(store)
