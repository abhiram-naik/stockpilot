"""Test setup.

Tests run against a real PostgreSQL database (default: stockpilot_test) because
the behaviour we care most about (row locks, CHECK constraints) is PostgreSQL's.
Override with TEST_DATABASE_URL.
"""
import os

TEST_DB_URL = os.environ.get(
    "TEST_DATABASE_URL", "postgresql+psycopg://postgres:postgres@localhost:5432/stockpilot_test"
)
os.environ["DATABASE_URL"] = TEST_DB_URL  # must be set before app modules are imported

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import text  # noqa: E402

from app.db import Base, SessionLocal, engine  # noqa: E402
from app.main import app  # noqa: E402


@pytest.fixture(scope="session", autouse=True)
def _schema():
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    yield
    engine.dispose()


@pytest.fixture(autouse=True)
def _clean_tables():
    with engine.begin() as conn:
        conn.execute(text("TRUNCATE order_items, orders, stock_movements, stock_levels, products, "
                          "warehouses RESTART IDENTITY CASCADE"))
    yield


@pytest.fixture
def db():
    session = SessionLocal()
    yield session
    session.close()


@pytest.fixture
def client():
    with TestClient(app) as c:
        yield c


@pytest.fixture
def make_product(client):
    def _make(sku="SKU-1", price="10.00", reorder_level=5, name=None):
        r = client.post("/api/products", json={"sku": sku, "name": name or sku, "unit_price": price,
                                               "reorder_level": reorder_level})
        assert r.status_code == 201, r.text
        return r.json()
    return _make


@pytest.fixture
def make_warehouse(client):
    def _make(code="WH-1"):
        r = client.post("/api/warehouses", json={"code": code, "name": code})
        assert r.status_code == 201, r.text
        return r.json()
    return _make


@pytest.fixture
def receive(client):
    def _receive(product_id, warehouse_id, qty):
        r = client.post("/api/inventory/receive",
                        json={"product_id": product_id, "warehouse_id": warehouse_id, "quantity": qty})
        assert r.status_code == 200, r.text
        return r.json()
    return _receive
