"""Unit tests for request validation (no database needed)."""
import pytest
from pydantic import ValidationError

from app.schemas import AdjustStock, OrderCreate, ProductCreate, TransferStock


def test_sku_is_normalised_to_uppercase():
    p = ProductCreate(sku="  kb-01 ", name="Keyboard", unit_price="10")
    assert p.sku == "KB-01"


def test_sku_rejects_spaces():
    with pytest.raises(ValidationError):
        ProductCreate(sku="KB 01", name="Keyboard", unit_price="10")


def test_negative_price_rejected():
    with pytest.raises(ValidationError):
        ProductCreate(sku="A", name="A", unit_price="-1")


def test_order_needs_at_least_one_item():
    with pytest.raises(ValidationError):
        OrderCreate(customer_name="x", warehouse_id=1, items=[])


def test_order_rejects_duplicate_products():
    with pytest.raises(ValidationError):
        OrderCreate(customer_name="x", warehouse_id=1,
                    items=[{"product_id": 1, "quantity": 1}, {"product_id": 1, "quantity": 2}])


def test_order_rejects_zero_quantity():
    with pytest.raises(ValidationError):
        OrderCreate(customer_name="x", warehouse_id=1, items=[{"product_id": 1, "quantity": 0}])


def test_adjust_rejects_zero_change():
    with pytest.raises(ValidationError):
        AdjustStock(product_id=1, warehouse_id=1, change=0, reference="count")


def test_transfer_rejects_same_warehouse():
    with pytest.raises(ValidationError):
        TransferStock(product_id=1, from_warehouse_id=2, to_warehouse_id=2, quantity=1)
