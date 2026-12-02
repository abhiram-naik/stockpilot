"""Concurrency tests: many threads, each with its own DB connection, hitting the
same stock row at once. These would fail without SELECT ... FOR UPDATE."""
import threading
from concurrent.futures import ThreadPoolExecutor

from sqlalchemy import func, select

from app.db import SessionLocal
from app.errors import InsufficientStock
from app.models import Order, Product, StockLevel, StockMovement, Warehouse
from app.schemas import OrderCreate, OrderItemIn
from app.services import inventory, orders


def _setup(db, qty, n_products=1):
    w = Warehouse(code="W", name="W")
    ps = [Product(sku=f"P{i}", name=f"P{i}", unit_price=1) for i in range(n_products)]
    db.add_all([w, *ps])
    db.commit()
    for p in ps:
        inventory.receive(db, p.id, w.id, qty)
    return w, ps


def _run_parallel(fn, n):
    barrier = threading.Barrier(n)  # release all threads at the same moment

    def worker(i):
        barrier.wait()
        session = SessionLocal()
        try:
            return fn(session, i)
        finally:
            session.close()

    with ThreadPoolExecutor(max_workers=n) as pool:
        return list(pool.map(worker, range(n)))


def test_no_overselling_last_units(db):
    """10 units in stock, 30 buyers each want 1: exactly 10 orders succeed."""
    w, (p,) = _setup(db, qty=10)

    def buy(session, _):
        try:
            orders.place_order(session, OrderCreate(customer_name="c", warehouse_id=w.id,
                                                    items=[OrderItemIn(product_id=p.id, quantity=1)]))
            return True
        except InsufficientStock:
            return False

    results = _run_parallel(buy, 30)
    assert results.count(True) == 10
    db.expire_all()
    assert db.scalar(select(StockLevel.quantity).where(StockLevel.product_id == p.id)) == 0
    assert db.scalar(select(func.count()).select_from(Order)) == 10
    # The ledger must agree with the stock level.
    assert db.scalar(select(func.sum(StockMovement.change)).where(StockMovement.product_id == p.id)) == 0


def test_multi_item_orders_in_opposite_order_do_not_deadlock(db):
    """Half the orders list (A, B), half list (B, A). Locking in a fixed order means
    no deadlock, and stock stays consistent."""
    w, (a, b) = _setup(db, qty=20, n_products=2)

    def buy(session, i):
        items = [OrderItemIn(product_id=a.id, quantity=1), OrderItemIn(product_id=b.id, quantity=1)]
        if i % 2:
            items.reverse()
        try:
            orders.place_order(session, OrderCreate(customer_name="c", warehouse_id=w.id, items=items))
            return True
        except InsufficientStock:
            return False

    results = _run_parallel(buy, 24)
    assert results.count(True) == 20
    db.expire_all()
    assert set(db.scalars(select(StockLevel.quantity))) == {0}


def test_concurrent_transfers_both_directions(db):
    """A->B and B->A transfers at the same time: total stock is conserved."""
    w1 = Warehouse(code="A", name="A")
    w2 = Warehouse(code="B", name="B")
    p = Product(sku="P", name="P", unit_price=1)
    db.add_all([w1, w2, p])
    db.commit()
    inventory.receive(db, p.id, w1.id, 50)
    inventory.receive(db, p.id, w2.id, 50)

    def move(session, i):
        src, dst = (w1.id, w2.id) if i % 2 else (w2.id, w1.id)
        inventory.transfer(session, p.id, src, dst, 1)

    _run_parallel(move, 20)
    db.expire_all()
    assert db.scalar(select(func.sum(StockLevel.quantity))) == 100


def test_concurrent_cancel_restocks_once(db):
    w, (p,) = _setup(db, qty=5)
    order, _ = orders.place_order(db, OrderCreate(customer_name="c", warehouse_id=w.id,
                                                  items=[OrderItemIn(product_id=p.id, quantity=5)]))

    def cancel(session, _):
        try:
            orders.cancel_order(session, order.id)
            return True
        except Exception:
            return False

    assert _run_parallel(cancel, 8).count(True) == 1
    db.expire_all()
    assert db.scalar(select(StockLevel.quantity)) == 5


def test_concurrent_same_idempotency_key_creates_one_order(db):
    w, (p,) = _setup(db, qty=10)
    body = OrderCreate(customer_name="c", warehouse_id=w.id, items=[OrderItemIn(product_id=p.id, quantity=1)])

    ids = _run_parallel(lambda s, _: orders.place_order(s, body, idempotency_key="same")[0].id, 10)
    assert len(set(ids)) == 1
    db.expire_all()
    assert db.scalar(select(StockLevel.quantity)) == 9
