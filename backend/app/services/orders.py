"""Order placement, cancellation and shipping.

The core guarantee: an order is created only if every line can be fully served
from the chosen warehouse, and stock is deducted in the same database transaction.
Either everything happens or nothing does.
"""
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, selectinload

from app.errors import Conflict, DomainError, InsufficientStock, NotFound
from app.models import MovementReason, Order, OrderItem, OrderStatus, Product, Warehouse
from app.schemas import OrderCreate
from app.services.inventory import _apply_change, lock_stock_row


def _load_order(db: Session, order_id: int) -> Order | None:
    stmt = (
        select(Order)
        .where(Order.id == order_id)
        .options(selectinload(Order.items).selectinload(OrderItem.product), selectinload(Order.warehouse))
    )
    return db.scalars(stmt).first()


def get_order(db: Session, order_id: int) -> Order:
    order = _load_order(db, order_id)
    if order is None:
        raise NotFound(f"Order {order_id} not found")
    return order


def place_order(db: Session, data: OrderCreate, idempotency_key: str | None = None) -> tuple[Order, bool]:
    """Create an order and deduct stock atomically.

    Returns (order, created). created is False when the idempotency key matched an
    existing order, in which case nothing new is written.
    """
    if idempotency_key:
        existing = db.scalars(select(Order).where(Order.idempotency_key == idempotency_key)).first()
        if existing:
            return get_order(db, existing.id), False

    if db.get(Warehouse, data.warehouse_id) is None:
        raise NotFound(f"Warehouse {data.warehouse_id} not found")

    product_ids = [i.product_id for i in data.items]
    products = {p.id: p for p in db.scalars(select(Product).where(Product.id.in_(product_ids)))}
    missing = sorted(set(product_ids) - products.keys())
    if missing:
        raise NotFound(f"Products not found: {missing}")

    try:
        order = Order(
            customer_name=data.customer_name.strip(),
            warehouse_id=data.warehouse_id,
            status=OrderStatus.CONFIRMED,
            total_amount=Decimal("0"),
            idempotency_key=idempotency_key,
        )
        db.add(order)
        db.flush()  # assigns order.id so we can use it as the movement reference

        # Lock stock rows in a fixed order (by product id) to avoid deadlocks
        # between two orders that contain the same products in different order.
        shortages = []
        locked = {}
        for item in sorted(data.items, key=lambda i: i.product_id):
            row = lock_stock_row(db, item.product_id, data.warehouse_id)
            available = row.quantity if row else 0
            if available < item.quantity:
                shortages.append({"product_id": item.product_id, "sku": products[item.product_id].sku,
                                  "available": available, "requested": item.quantity})
            locked[item.product_id] = row
        if shortages:
            # Report every short line at once instead of failing on the first.
            raise InsufficientStock("Insufficient stock for one or more items", {"shortages": shortages})

        total = Decimal("0")
        for item in data.items:
            price = products[item.product_id].unit_price
            order.items.append(OrderItem(product_id=item.product_id, quantity=item.quantity, unit_price=price))
            total += price * item.quantity
            _apply_change(db, locked[item.product_id], -item.quantity, MovementReason.ORDER, f"order #{order.id}")
        order.total_amount = total
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        # Two requests with the same idempotency key raced; the other one won.
        if idempotency_key:
            existing = db.scalars(select(Order).where(Order.idempotency_key == idempotency_key)).first()
            if existing:
                return get_order(db, existing.id), False
        raise Conflict("Order could not be created", {"error": str(exc.orig)}) from exc
    except Exception:
        db.rollback()
        raise
    return get_order(db, order.id), True


def cancel_order(db: Session, order_id: int) -> Order:
    """Cancel a CONFIRMED order and put its stock back."""
    try:
        # Lock the order row so two cancel requests can't both restock.
        order = db.scalars(select(Order).where(Order.id == order_id).with_for_update()).first()
        if order is None:
            raise NotFound(f"Order {order_id} not found")
        if order.status != OrderStatus.CONFIRMED:
            raise Conflict(f"Only CONFIRMED orders can be cancelled (current: {order.status.value})")
        for item in sorted(order.items, key=lambda i: i.product_id):
            row = lock_stock_row(db, item.product_id, order.warehouse_id, create=True)
            _apply_change(db, row, item.quantity, MovementReason.CANCELLATION, f"cancel order #{order.id}")
        order.status = OrderStatus.CANCELLED
        db.commit()
    except Exception:
        db.rollback()
        raise
    return get_order(db, order_id)


def ship_order(db: Session, order_id: int) -> Order:
    try:
        order = db.scalars(select(Order).where(Order.id == order_id).with_for_update()).first()
        if order is None:
            raise NotFound(f"Order {order_id} not found")
        if order.status != OrderStatus.CONFIRMED:
            raise Conflict(f"Only CONFIRMED orders can be shipped (current: {order.status.value})")
        order.status = OrderStatus.SHIPPED
        db.commit()
    except Exception:
        db.rollback()
        raise
    return get_order(db, order_id)


def order_to_out(order: Order) -> dict:
    return {
        "id": order.id,
        "customer_name": order.customer_name,
        "warehouse_id": order.warehouse_id,
        "warehouse_code": order.warehouse.code,
        "status": order.status,
        "total_amount": order.total_amount,
        "created_at": order.created_at,
        "items": [
            {
                "product_id": i.product_id,
                "sku": i.product.sku,
                "product_name": i.product.name,
                "quantity": i.quantity,
                "unit_price": i.unit_price,
                "line_total": i.unit_price * i.quantity,
            }
            for i in order.items
        ],
    }


__all__ = ["place_order", "cancel_order", "ship_order", "get_order", "order_to_out", "DomainError"]
