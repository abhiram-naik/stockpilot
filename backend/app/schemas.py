"""Request/response shapes (Pydantic). These are the API contract."""
from datetime import datetime
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.models import MovementReason, OrderStatus


class ORMModel(BaseModel):
    model_config = ConfigDict(from_attributes=True)


# ---------- Products ----------
class ProductCreate(BaseModel):
    sku: str = Field(min_length=1, max_length=64)
    name: str = Field(min_length=1, max_length=200)
    description: str = Field(default="", max_length=1000)
    unit_price: Decimal = Field(ge=0, max_digits=12, decimal_places=2)
    reorder_level: int = Field(default=10, ge=0)

    @field_validator("sku")
    @classmethod
    def normalise_sku(cls, v: str) -> str:
        v = v.strip().upper()
        if not v or " " in v:
            raise ValueError("SKU must be non-empty and contain no spaces")
        return v


class ProductUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=200)
    description: str | None = Field(default=None, max_length=1000)
    unit_price: Decimal | None = Field(default=None, ge=0, max_digits=12, decimal_places=2)
    reorder_level: int | None = Field(default=None, ge=0)


class ProductOut(ORMModel):
    id: int
    sku: str
    name: str
    description: str
    unit_price: Decimal
    reorder_level: int
    created_at: datetime


class ProductWithStock(ProductOut):
    total_quantity: int


# ---------- Warehouses ----------
class WarehouseCreate(BaseModel):
    code: str = Field(min_length=1, max_length=32)
    name: str = Field(min_length=1, max_length=200)
    location: str = Field(default="", max_length=200)

    @field_validator("code")
    @classmethod
    def normalise_code(cls, v: str) -> str:
        return v.strip().upper()


class WarehouseOut(ORMModel):
    id: int
    code: str
    name: str
    location: str


# ---------- Inventory ----------
class StockLevelOut(BaseModel):
    product_id: int
    sku: str
    product_name: str
    warehouse_id: int
    warehouse_code: str
    quantity: int
    reorder_level: int
    is_low: bool


class ReceiveStock(BaseModel):
    product_id: int
    warehouse_id: int
    quantity: int = Field(gt=0, le=1_000_000)
    reference: str = Field(default="", max_length=200)


class AdjustStock(BaseModel):
    product_id: int
    warehouse_id: int
    change: int = Field(description="Positive or negative; cannot be zero")
    reference: str = Field(min_length=1, max_length=200, description="Why the adjustment was made")

    @field_validator("change")
    @classmethod
    def non_zero(cls, v: int) -> int:
        if v == 0:
            raise ValueError("change cannot be 0")
        return v


class TransferStock(BaseModel):
    product_id: int
    from_warehouse_id: int
    to_warehouse_id: int
    quantity: int = Field(gt=0, le=1_000_000)
    reference: str = Field(default="", max_length=200)

    @field_validator("to_warehouse_id")
    @classmethod
    def different_warehouses(cls, v: int, info) -> int:
        if info.data.get("from_warehouse_id") == v:
            raise ValueError("source and destination warehouse must differ")
        return v


class MovementOut(BaseModel):
    id: int
    product_id: int
    sku: str
    warehouse_id: int
    warehouse_code: str
    change: int
    reason: MovementReason
    reference: str
    created_at: datetime


# ---------- Orders ----------
class OrderItemIn(BaseModel):
    product_id: int
    quantity: int = Field(gt=0, le=10_000)


class OrderCreate(BaseModel):
    customer_name: str = Field(min_length=1, max_length=200)
    warehouse_id: int
    items: list[OrderItemIn] = Field(min_length=1, max_length=100)

    @field_validator("items")
    @classmethod
    def unique_products(cls, items: list[OrderItemIn]) -> list[OrderItemIn]:
        ids = [i.product_id for i in items]
        if len(ids) != len(set(ids)):
            raise ValueError("each product may appear only once per order")
        return items


class OrderItemOut(BaseModel):
    product_id: int
    sku: str
    product_name: str
    quantity: int
    unit_price: Decimal
    line_total: Decimal


class OrderOut(BaseModel):
    id: int
    customer_name: str
    warehouse_id: int
    warehouse_code: str
    status: OrderStatus
    total_amount: Decimal
    created_at: datetime
    items: list[OrderItemOut]


# ---------- Dashboard ----------
class DashboardSummary(BaseModel):
    product_count: int
    warehouse_count: int
    total_units: int
    inventory_value: Decimal
    low_stock_count: int
    orders_by_status: dict[str, int]
    revenue_confirmed_and_shipped: Decimal
