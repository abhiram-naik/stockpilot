"""Integration tests: HTTP API + real PostgreSQL."""


def test_health(client):
    assert client.get("/api/health").json() == {"status": "ok"}


# ---------- products & warehouses ----------
def test_create_and_list_products(client, make_product):
    make_product("B-2")
    make_product("A-1")
    r = client.get("/api/products")
    assert [p["sku"] for p in r.json()] == ["A-1", "B-2"]
    assert r.json()[0]["total_quantity"] == 0


def test_duplicate_sku_returns_409(client, make_product):
    make_product("DUP")
    r = client.post("/api/products", json={"sku": "dup", "name": "x", "unit_price": "1"})
    assert r.status_code == 409


def test_product_search(client, make_product):
    make_product("KB-1", name="Keyboard")
    make_product("MS-1", name="Mouse")
    r = client.get("/api/products", params={"q": "key"})
    assert [p["sku"] for p in r.json()] == ["KB-1"]


def test_update_product(client, make_product):
    p = make_product("P")
    r = client.patch(f"/api/products/{p['id']}", json={"unit_price": "99.50", "reorder_level": 3})
    assert r.status_code == 200
    assert r.json()["unit_price"] == "99.50" and r.json()["reorder_level"] == 3


def test_missing_product_404(client):
    assert client.get("/api/products/999").status_code == 404


def test_duplicate_warehouse_code_409(client, make_warehouse):
    make_warehouse("W1")
    assert client.post("/api/warehouses", json={"code": "w1", "name": "x"}).status_code == 409


# ---------- inventory ----------
def test_receive_creates_stock_and_movement(client, make_product, make_warehouse, receive):
    p, w = make_product(), make_warehouse()
    receive(p["id"], w["id"], 30)
    out = receive(p["id"], w["id"], 20)
    assert out["quantity"] == 50
    moves = client.get("/api/inventory/movements", params={"product_id": p["id"]}).json()
    assert [m["change"] for m in moves] == [20, 30]
    assert all(m["reason"] == "RECEIPT" for m in moves)


def test_receive_unknown_product_404(client, make_warehouse):
    w = make_warehouse()
    r = client.post("/api/inventory/receive", json={"product_id": 42, "warehouse_id": w["id"], "quantity": 1})
    assert r.status_code == 404


def test_adjust_cannot_go_negative(client, make_product, make_warehouse, receive):
    p, w = make_product(), make_warehouse()
    receive(p["id"], w["id"], 5)
    r = client.post("/api/inventory/adjust",
                    json={"product_id": p["id"], "warehouse_id": w["id"], "change": -6, "reference": "damaged"})
    assert r.status_code == 409
    assert r.json()["available"] == 5
    r = client.post("/api/inventory/adjust",
                    json={"product_id": p["id"], "warehouse_id": w["id"], "change": -2, "reference": "damaged"})
    assert r.status_code == 200 and r.json()["quantity"] == 3


def test_transfer_moves_stock(client, make_product, make_warehouse, receive):
    p, a, b = make_product(), make_warehouse("A"), make_warehouse("B")
    receive(p["id"], a["id"], 10)
    r = client.post("/api/inventory/transfer", json={"product_id": p["id"], "from_warehouse_id": a["id"],
                                                     "to_warehouse_id": b["id"], "quantity": 4})
    assert r.status_code == 200
    src, dst = r.json()
    assert (src["quantity"], dst["quantity"]) == (6, 4)


def test_transfer_insufficient_is_atomic(client, make_product, make_warehouse, receive):
    p, a, b = make_product(), make_warehouse("A"), make_warehouse("B")
    receive(p["id"], a["id"], 3)
    r = client.post("/api/inventory/transfer", json={"product_id": p["id"], "from_warehouse_id": a["id"],
                                                     "to_warehouse_id": b["id"], "quantity": 4})
    assert r.status_code == 409
    levels = {s["warehouse_code"]: s["quantity"] for s in client.get("/api/inventory").json()}
    assert levels == {"A": 3}  # destination row was rolled back too


def test_low_stock_alerts(client, make_product, make_warehouse, receive):
    w = make_warehouse()
    low, ok = make_product("LOW", reorder_level=10), make_product("OK", reorder_level=10)
    receive(low["id"], w["id"], 10)  # at the threshold counts as low
    receive(ok["id"], w["id"], 11)
    alerts = client.get("/api/inventory/low-stock").json()
    assert [a["sku"] for a in alerts] == ["LOW"]
    assert client.get("/api/inventory", params={"low_only": True}).json()[0]["sku"] == "LOW"


# ---------- orders ----------
def _order(client, w, items, key=None):
    headers = {"Idempotency-Key": key} if key else {}
    return client.post("/api/orders", headers=headers, json={
        "customer_name": "Test Co", "warehouse_id": w["id"],
        "items": [{"product_id": p["id"], "quantity": q} for p, q in items]})


def test_order_deducts_stock_and_computes_total(client, make_product, make_warehouse, receive):
    w = make_warehouse()
    a, b = make_product("A", price="10.00"), make_product("B", price="2.50")
    receive(a["id"], w["id"], 5)
    receive(b["id"], w["id"], 5)
    r = _order(client, w, [(a, 2), (b, 4)])
    assert r.status_code == 201, r.text
    body = r.json()
    assert body["status"] == "CONFIRMED" and body["total_amount"] == "30.00"
    stock = {s["sku"]: s["quantity"] for s in client.get("/api/inventory").json()}
    assert stock == {"A": 3, "B": 1}


def test_order_insufficient_stock_changes_nothing(client, make_product, make_warehouse, receive):
    w = make_warehouse()
    a, b = make_product("A"), make_product("B")
    receive(a["id"], w["id"], 5)
    receive(b["id"], w["id"], 1)
    r = _order(client, w, [(a, 2), (b, 3)])
    assert r.status_code == 409
    assert r.json()["shortages"] == [{"product_id": b["id"], "sku": "B", "available": 1, "requested": 3}]
    stock = {s["sku"]: s["quantity"] for s in client.get("/api/inventory").json()}
    assert stock == {"A": 5, "B": 1}  # A was NOT deducted: all-or-nothing
    assert client.get("/api/orders").json() == []


def test_order_for_product_never_stocked_in_warehouse(client, make_product, make_warehouse):
    w, p = make_warehouse(), make_product()
    r = _order(client, w, [(p, 1)])
    assert r.status_code == 409 and r.json()["shortages"][0]["available"] == 0


def test_cancel_restocks_and_cannot_repeat(client, make_product, make_warehouse, receive):
    w, p = make_warehouse(), make_product()
    receive(p["id"], w["id"], 5)
    oid = _order(client, w, [(p, 3)]).json()["id"]
    r = client.post(f"/api/orders/{oid}/cancel")
    assert r.status_code == 200 and r.json()["status"] == "CANCELLED"
    assert client.get("/api/inventory").json()[0]["quantity"] == 5
    assert client.post(f"/api/orders/{oid}/cancel").status_code == 409
    reasons = [m["reason"] for m in client.get("/api/inventory/movements").json()]
    assert reasons == ["CANCELLATION", "ORDER", "RECEIPT"]


def test_shipped_order_cannot_be_cancelled(client, make_product, make_warehouse, receive):
    w, p = make_warehouse(), make_product()
    receive(p["id"], w["id"], 5)
    oid = _order(client, w, [(p, 1)]).json()["id"]
    assert client.post(f"/api/orders/{oid}/ship").json()["status"] == "SHIPPED"
    assert client.post(f"/api/orders/{oid}/cancel").status_code == 409


def test_idempotency_key_prevents_duplicate_orders(client, make_product, make_warehouse, receive):
    w, p = make_warehouse(), make_product()
    receive(p["id"], w["id"], 5)
    r1 = _order(client, w, [(p, 2)], key="abc-123")
    r2 = _order(client, w, [(p, 2)], key="abc-123")
    assert (r1.status_code, r2.status_code) == (201, 200)
    assert r1.json()["id"] == r2.json()["id"]
    assert client.get("/api/inventory").json()[0]["quantity"] == 3  # deducted once


def test_price_snapshot_survives_price_change(client, make_product, make_warehouse, receive):
    w, p = make_warehouse(), make_product(price="10.00")
    receive(p["id"], w["id"], 5)
    oid = _order(client, w, [(p, 1)]).json()["id"]
    client.patch(f"/api/products/{p['id']}", json={"unit_price": "99.00"})
    assert client.get(f"/api/orders/{oid}").json()["total_amount"] == "10.00"


def test_list_orders_filter_by_status(client, make_product, make_warehouse, receive):
    w, p = make_warehouse(), make_product()
    receive(p["id"], w["id"], 5)
    o1 = _order(client, w, [(p, 1)]).json()["id"]
    _order(client, w, [(p, 1)])
    client.post(f"/api/orders/{o1}/ship")
    shipped = client.get("/api/orders", params={"status": "SHIPPED"}).json()
    assert [o["id"] for o in shipped] == [o1]


def test_dashboard_summary(client, make_product, make_warehouse, receive):
    w = make_warehouse()
    p = make_product(price="10.00", reorder_level=5)
    receive(p["id"], w["id"], 8)
    _order(client, w, [(p, 3)])  # 5 left -> low (<= reorder level)
    s = client.get("/api/dashboard/summary").json()
    assert s["total_units"] == 5
    assert s["inventory_value"] == "50.00"
    assert s["low_stock_count"] == 1
    assert s["orders_by_status"] == {"CONFIRMED": 1, "SHIPPED": 0, "CANCELLED": 0}
    assert s["revenue_confirmed_and_shipped"] == "30.00"
