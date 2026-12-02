from decimal import Decimal

from fastapi import APIRouter, Depends
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.db import get_db
from app.models import Order, OrderStatus, Product, StockLevel, Warehouse
from app.schemas import DashboardSummary

router = APIRouter(prefix="/dashboard", tags=["dashboard"])


@router.get("/summary", response_model=DashboardSummary)
def summary(db: Session = Depends(get_db)):
    total_units, value = db.execute(
        select(
            func.coalesce(func.sum(StockLevel.quantity), 0),
            func.coalesce(func.sum(StockLevel.quantity * Product.unit_price), 0),
        ).join(Product, Product.id == StockLevel.product_id)
    ).one()
    low = db.scalar(
        select(func.count()).select_from(StockLevel)
        .join(Product, Product.id == StockLevel.product_id)
        .where(StockLevel.quantity <= Product.reorder_level)
    )
    by_status = {s.value: 0 for s in OrderStatus}
    for st, cnt in db.execute(select(Order.status, func.count()).group_by(Order.status)):
        by_status[st.value] = cnt
    revenue = db.scalar(
        select(func.coalesce(func.sum(Order.total_amount), 0))
        .where(Order.status.in_([OrderStatus.CONFIRMED, OrderStatus.SHIPPED]))
    )
    return DashboardSummary(
        product_count=db.scalar(select(func.count()).select_from(Product)),
        warehouse_count=db.scalar(select(func.count()).select_from(Warehouse)),
        total_units=int(total_units),
        inventory_value=Decimal(value),
        low_stock_count=low,
        orders_by_status=by_status,
        revenue_confirmed_and_shipped=Decimal(revenue),
    )
