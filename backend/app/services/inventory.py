"""Inventory operations: receive, adjust, transfer.

Every function changes stock_levels AND writes a stock_movements row in the same
transaction, so the ledger and the current quantity can never disagree.
"""
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.errors import InsufficientStock, NotFound
from app.models import MovementReason, Product, StockLevel, StockMovement, Warehouse


def _ensure_exists(db: Session, product_id: int, warehouse_ids: list[int]) -> None:
    if db.get(Product, product_id) is None:
        raise NotFound(f"Product {product_id} not found")
    for wid in warehouse_ids:
        if db.get(Warehouse, wid) is None:
            raise NotFound(f"Warehouse {wid} not found")


def lock_stock_row(db: Session, product_id: int, warehouse_id: int, create: bool = False) -> StockLevel | None:
    """Fetch a stock row with SELECT ... FOR UPDATE.

    FOR UPDATE makes every other transaction that wants the same row wait until we
    commit or roll back. That is what prevents two requests from both reading
    "quantity = 1" and both selling the last unit.
    """
    stmt = (
        select(StockLevel)
        .where(StockLevel.product_id == product_id, StockLevel.warehouse_id == warehouse_id)
        .with_for_update()
    )
    row = db.scalars(stmt).first()
    if row is None and create:
        # INSERT ... ON CONFLICT DO NOTHING then re-select keeps this safe if two
        # requests try to create the same (product, warehouse) row at once.
        from sqlalchemy.dialects.postgresql import insert

        db.execute(
            insert(StockLevel)
            .values(product_id=product_id, warehouse_id=warehouse_id, quantity=0)
            .on_conflict_do_nothing(constraint="uq_stock_product_warehouse")
        )
        row = db.scalars(stmt).first()
    return row


def _apply_change(
    db: Session, row: StockLevel, change: int, reason: MovementReason, reference: str
) -> StockMovement:
    new_qty = row.quantity + change
    if new_qty < 0:
        raise InsufficientStock(
            "Not enough stock",
            {"product_id": row.product_id, "warehouse_id": row.warehouse_id,
             "available": row.quantity, "requested": -change},
        )
    row.quantity = new_qty
    mv = StockMovement(
        product_id=row.product_id, warehouse_id=row.warehouse_id,
        change=change, reason=reason, reference=reference,
    )
    db.add(mv)
    return mv


def receive(db: Session, product_id: int, warehouse_id: int, quantity: int, reference: str = "") -> StockLevel:
    _ensure_exists(db, product_id, [warehouse_id])
    try:
        row = lock_stock_row(db, product_id, warehouse_id, create=True)
        _apply_change(db, row, quantity, MovementReason.RECEIPT, reference)
        db.commit()
    except Exception:
        db.rollback()
        raise
    return row


def adjust(db: Session, product_id: int, warehouse_id: int, change: int, reference: str) -> StockLevel:
    _ensure_exists(db, product_id, [warehouse_id])
    try:
        row = lock_stock_row(db, product_id, warehouse_id, create=True)
        _apply_change(db, row, change, MovementReason.ADJUSTMENT, reference)
        db.commit()
    except Exception:
        db.rollback()
        raise
    return row


def transfer(
    db: Session, product_id: int, from_wid: int, to_wid: int, quantity: int, reference: str = ""
) -> tuple[StockLevel, StockLevel]:
    _ensure_exists(db, product_id, [from_wid, to_wid])
    try:
        # Always lock rows in the same order (lowest warehouse id first). If two
        # transfers A->B and B->A run together, they would otherwise each hold one
        # lock and wait forever for the other (a deadlock).
        rows: dict[int, StockLevel] = {}
        for wid in sorted([from_wid, to_wid]):
            rows[wid] = lock_stock_row(db, product_id, wid, create=True)
        ref = reference or f"transfer {from_wid}->{to_wid}"
        _apply_change(db, rows[from_wid], -quantity, MovementReason.TRANSFER_OUT, ref)
        _apply_change(db, rows[to_wid], quantity, MovementReason.TRANSFER_IN, ref)
        db.commit()
    except Exception:
        db.rollback()
        raise
    return rows[from_wid], rows[to_wid]
