"""Load sample data so the dashboard has something to show.

Run from backend/:  python -m app.seed          (skips if products already exist)
                    python -m app.seed --reset  (wipes all data first)

All stock goes through the same service functions the API uses, so the seeded
movement ledger is consistent with the stock levels.
"""
import random
import sys
from decimal import Decimal

from sqlalchemy import func, select, text

from app.db import SessionLocal
from app.models import Product, Warehouse
from app.schemas import OrderCreate, OrderItemIn
from app.services import inventory, orders

WAREHOUSES = [
    ("BLR-1", "Bengaluru Central", "Bengaluru, KA"),
    ("DEL-1", "Delhi North", "New Delhi, DL"),
    ("KOL-1", "Kolkata East", "Kolkata, WB"),
]

# (sku, name, price in INR, reorder level)
PRODUCTS = [
    ("KB-MECH-01", "Mechanical Keyboard", "3499.00", 15),
    ("MS-WL-01", "Wireless Mouse", "899.00", 25),
    ("MN-24-FHD", "24\" FHD Monitor", "8999.00", 8),
    ("HD-USB-C", "USB-C Hub 7-in-1", "1999.00", 12),
    ("CB-HDMI-2M", "HDMI Cable 2m", "349.00", 40),
    ("SSD-1TB", "1TB NVMe SSD", "5499.00", 10),
    ("RAM-16-D4", "16GB DDR4 RAM", "3299.00", 10),
    ("HP-BT-01", "Bluetooth Headphones", "2499.00", 12),
    ("WC-1080", "1080p Webcam", "1799.00", 10),
    ("LS-ALU", "Aluminium Laptop Stand", "1299.00", 10),
    ("PB-20K", "20000mAh Power Bank", "1599.00", 20),
    ("CH-65W", "65W GaN Charger", "2199.00", 15),
]

CUSTOMERS = ["Asha Traders", "Nimbus Labs", "Riverside School", "Kiran Electronics",
             "Orbit Cafe", "Patel & Sons", "Zenith Coworking", "Meera Rao"]


def reset(db) -> None:
    db.execute(text("TRUNCATE order_items, orders, stock_movements, stock_levels, products, warehouses "
                    "RESTART IDENTITY CASCADE"))
    db.commit()


def seed(db, rng: random.Random) -> None:
    whs = [Warehouse(code=c, name=n, location=l) for c, n, l in WAREHOUSES]
    prods = [Product(sku=s, name=n, unit_price=Decimal(p), reorder_level=r,
                     description=f"Sample product: {n}") for s, n, p, r in PRODUCTS]
    db.add_all(whs + prods)
    db.commit()

    for p in prods:
        for w in whs:
            qty = rng.randint(0, 120)
            if qty:
                inventory.receive(db, p.id, w.id, qty, "initial stock (seed)")

    # A few orders so the dashboard and ledger aren't empty. Orders that would
    # oversell are simply skipped (the service raises InsufficientStock).
    placed = []
    for _ in range(25):
        w = rng.choice(whs)
        items = rng.sample(prods, k=rng.randint(1, 3))
        body = OrderCreate(
            customer_name=rng.choice(CUSTOMERS), warehouse_id=w.id,
            items=[OrderItemIn(product_id=p.id, quantity=rng.randint(1, 8)) for p in items],
        )
        try:
            order, _ = orders.place_order(db, body)
            placed.append(order.id)
        except Exception:
            pass
    for oid in placed[:6]:
        orders.ship_order(db, oid)
    for oid in placed[6:9]:
        orders.cancel_order(db, oid)
    print(f"Seeded {len(whs)} warehouses, {len(prods)} products, {len(placed)} orders.")


def main() -> None:
    db = SessionLocal()
    try:
        if "--reset" in sys.argv:
            reset(db)
        elif db.scalar(select(func.count()).select_from(Product)):
            print("Data already present; use --reset to wipe and reseed.")
            return
        seed(db, random.Random(42))  # fixed seed -> same sample data every run
    finally:
        db.close()


if __name__ == "__main__":
    main()
