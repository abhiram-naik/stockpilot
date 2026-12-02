from fastapi import APIRouter, Depends, Query
from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from app.db import get_db
from app.models import Product, StockLevel, StockMovement
from app.schemas import AdjustStock, MovementOut, ReceiveStock, StockLevelOut, TransferStock
from app.services import inventory as svc

router = APIRouter(prefix="/inventory", tags=["inventory"])


def stock_out(row: StockLevel) -> StockLevelOut:
    return StockLevelOut(
        product_id=row.product_id,
        sku=row.product.sku,
        product_name=row.product.name,
        warehouse_id=row.warehouse_id,
        warehouse_code=row.warehouse.code,
        quantity=row.quantity,
        reorder_level=row.product.reorder_level,
        is_low=row.quantity <= row.product.reorder_level,
    )


def _reload(db: Session, row: StockLevel) -> StockLevel:
    return db.scalars(
        select(StockLevel).where(StockLevel.id == row.id)
        .options(joinedload(StockLevel.product), joinedload(StockLevel.warehouse))
    ).one()


@router.get("", response_model=list[StockLevelOut])
def list_stock(
    warehouse_id: int | None = None,
    product_id: int | None = None,
    low_only: bool = False,
    db: Session = Depends(get_db),
):
    stmt = (
        select(StockLevel)
        .join(StockLevel.product)
        .options(joinedload(StockLevel.product), joinedload(StockLevel.warehouse))
        .order_by(Product.sku, StockLevel.warehouse_id)
    )
    if warehouse_id is not None:
        stmt = stmt.where(StockLevel.warehouse_id == warehouse_id)
    if product_id is not None:
        stmt = stmt.where(StockLevel.product_id == product_id)
    if low_only:
        stmt = stmt.where(StockLevel.quantity <= Product.reorder_level)
    return [stock_out(r) for r in db.scalars(stmt).all()]


@router.post("/receive", response_model=StockLevelOut)
def receive_stock(body: ReceiveStock, db: Session = Depends(get_db)):
    row = svc.receive(db, body.product_id, body.warehouse_id, body.quantity, body.reference)
    return stock_out(_reload(db, row))


@router.post("/adjust", response_model=StockLevelOut)
def adjust_stock(body: AdjustStock, db: Session = Depends(get_db)):
    row = svc.adjust(db, body.product_id, body.warehouse_id, body.change, body.reference)
    return stock_out(_reload(db, row))


@router.post("/transfer", response_model=list[StockLevelOut])
def transfer_stock(body: TransferStock, db: Session = Depends(get_db)):
    src, dst = svc.transfer(
        db, body.product_id, body.from_warehouse_id, body.to_warehouse_id, body.quantity, body.reference
    )
    return [stock_out(_reload(db, src)), stock_out(_reload(db, dst))]


@router.get("/movements", response_model=list[MovementOut])
def list_movements(
    product_id: int | None = None,
    warehouse_id: int | None = None,
    limit: int = Query(default=50, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
):
    stmt = (
        select(StockMovement)
        .options(joinedload(StockMovement.product), joinedload(StockMovement.warehouse))
        .order_by(StockMovement.id.desc())
        .limit(limit)
        .offset(offset)
    )
    if product_id is not None:
        stmt = stmt.where(StockMovement.product_id == product_id)
    if warehouse_id is not None:
        stmt = stmt.where(StockMovement.warehouse_id == warehouse_id)
    return [
        MovementOut(
            id=m.id, product_id=m.product_id, sku=m.product.sku, warehouse_id=m.warehouse_id,
            warehouse_code=m.warehouse.code, change=m.change, reason=m.reason,
            reference=m.reference, created_at=m.created_at,
        )
        for m in db.scalars(stmt).all()
    ]


@router.get("/low-stock", response_model=list[StockLevelOut], summary="Low-stock alerts")
def low_stock_alerts(db: Session = Depends(get_db)):
    """Stock rows at or below the product's reorder level, emptiest first."""
    stmt = (
        select(StockLevel)
        .join(StockLevel.product)
        .options(joinedload(StockLevel.product), joinedload(StockLevel.warehouse))
        .where(StockLevel.quantity <= Product.reorder_level)
        .order_by(StockLevel.quantity, Product.sku)
    )
    return [stock_out(r) for r in db.scalars(stmt).all()]
