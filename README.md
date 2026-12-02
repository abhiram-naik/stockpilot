# StockPilot

An inventory and order management system: products, warehouses, per-warehouse stock
levels, an append-only stock movement ledger, and orders that deduct stock inside a
single database transaction so stock can't be oversold, even under concurrent requests.

**Live demo:** https://stockpilot-3cna.onrender.com (free hosting: the first load after a quiet period can take up to a minute)

**Stack:** FastAPI · SQLAlchemy 2 · PostgreSQL 16 · Alembic · pytest · React 18 + Vite + TypeScript · GitHub Actions

![Dashboard](docs/screenshots/dashboard.png)

## Features

- **Products & warehouses**: create, list, search (SKU or name), update price/reorder level.
- **Stock levels** per (product, warehouse), with a database `CHECK (quantity >= 0)`.
- **Stock operations**: receive (goods in), adjust (with a required reason), transfer between warehouses.
- **Stock movement ledger**: every change writes a row (`RECEIPT`, `ADJUSTMENT`, `ORDER`, `CANCELLATION`, `TRANSFER_OUT`, `TRANSFER_IN`), in the same transaction as the stock change.
- **Orders**: placed against one warehouse, all-or-nothing. If any line is short, nothing is deducted and the API returns `409` listing every short line.
- **Order lifecycle**: `CONFIRMED → SHIPPED` or `CONFIRMED → CANCELLED` (cancelling returns stock).
- **Idempotency keys**: send `Idempotency-Key` on `POST /api/orders`; a retried request returns the original order instead of creating a duplicate.
- **Low-stock alerts**: rows where quantity is at or below the product's reorder level.
- **Dashboard**: totals, inventory value, order counts, low-stock list, recent movements.

| Orders (an oversell attempt is rejected) | Inventory (low-stock filter) |
|---|---|
| ![Orders](docs/screenshots/orders.png) | ![Inventory](docs/screenshots/inventory.png) |

## Quick start

Prerequisites: Python 3.12+, Node 20+, and PostgreSQL 16 (Docker is easiest).

**1. Start PostgreSQL** (from the repo root):

```bash
docker compose up -d
```

This creates two databases: `stockpilot` (app) and `stockpilot_test` (tests).
Using your own Postgres instead? Create those two databases and set `DATABASE_URL`
(see `backend/.env.example`).

**2. Backend** (from `backend/`):

```bash
python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements-dev.txt
alembic upgrade head               # create tables
python -m app.seed                 # optional: sample data (use --reset to wipe and reseed)
uvicorn app.main:app --reload --port 8000
```

API docs (Swagger UI): http://localhost:8000/docs

**3. Frontend** (from `frontend/`, in a second terminal):

```bash
npm install
npm run dev
```

Open http://localhost:5173. Vite forwards `/api/*` to the backend on port 8000.

**4. Tests** (from `backend/`, with Postgres running):

```bash
pytest -v
```

Tests use the `stockpilot_test` database (override with `TEST_DATABASE_URL`) and wipe it between tests.

## Deployment (free live demo)

The repo deploys as **one Docker container** that serves both the API and the built
dashboard (`Dockerfile`: stage 1 builds the React app, stage 2 runs FastAPI and serves
`frontend/dist` as static files). On start, `backend/start.sh` runs migrations, loads
sample data if the database is empty, then starts uvicorn on `$PORT`.

Hosting used: **Render** (free web service, reads `render.yaml`) + **Neon** (free
PostgreSQL). Steps:

1. Create a free Neon project and copy its connection string (`postgresql://...`).
2. In Render: **New → Blueprint**, pick this repo, paste the Neon string as `DATABASE_URL`.
3. Render builds the image and gives you a URL like `https://stockpilot-xxxx.onrender.com`.

Run the same container locally:

```bash
docker build -t stockpilot .
docker run -p 8000:8000 -e DATABASE_URL=postgresql://postgres:postgres@host.docker.internal:5432/stockpilot stockpilot
```

## API overview

| Method | Path | Purpose |
|---|---|---|
| GET/POST | `/api/products` | List (with `q`, `limit`, `offset`) / create |
| GET/PATCH | `/api/products/{id}` | Read / update |
| GET/POST | `/api/warehouses` | List / create |
| GET | `/api/inventory` | Stock levels (`warehouse_id`, `product_id`, `low_only`) |
| GET | `/api/inventory/low-stock` | Low-stock alerts |
| POST | `/api/inventory/receive` | Add stock |
| POST | `/api/inventory/adjust` | Correct stock (+/-, reason required) |
| POST | `/api/inventory/transfer` | Move stock between warehouses |
| GET | `/api/inventory/movements` | Movement ledger |
| GET/POST | `/api/orders` | List (`status` filter) / place order (`Idempotency-Key` header) |
| GET | `/api/orders/{id}` | Read order |
| POST | `/api/orders/{id}/ship` | Mark shipped |
| POST | `/api/orders/{id}/cancel` | Cancel and restock |
| GET | `/api/dashboard/summary` | Dashboard numbers |

Example: an order that can't be filled

```http
POST /api/orders
{"customer_name": "Asha Traders", "warehouse_id": 1, "items": [{"product_id": 5, "quantity": 9999}]}

409 Conflict
{"detail": "Insufficient stock for one or more items",
 "shortages": [{"product_id": 5, "sku": "CB-HDMI-2M", "available": 113, "requested": 9999}]}
```

## Architecture

```
React (Vite, TS)  ──/api──▶  FastAPI routers  ──▶  services (business rules)  ──▶  PostgreSQL
 pages/                       app/routers/*.py      app/services/inventory.py        tables + CHECK
 api.ts (typed client)        schemas.py (Pydantic) app/services/orders.py           constraints
```

- **Routers** handle HTTP only: parse input, call a service, shape the response.
- **Services** hold the rules (locking, all-or-nothing orders, ledger writes). They take a
  SQLAlchemy `Session`, so tests can call them directly without HTTP.
- **Domain errors** (`NotFound`, `Conflict`, `InsufficientStock`) are raised by services and
  turned into `404` / `409` JSON by one exception handler in `main.py`.

### Data model

```
products (id, sku UNIQUE, name, unit_price, reorder_level)
warehouses (id, code UNIQUE, name, location)
stock_levels (product_id, warehouse_id, quantity CHECK >= 0)    UNIQUE(product_id, warehouse_id)
stock_movements (product_id, warehouse_id, change <> 0, reason, reference, created_at)
orders (id, customer_name, warehouse_id, status, total_amount, idempotency_key UNIQUE NULL)
order_items (order_id, product_id, quantity > 0, unit_price)    -- price copied at order time
```

## Design decisions

**Pessimistic row locking (`SELECT ... FOR UPDATE`) for stock changes.** Two requests
that both read "1 in stock" and both write "0" would sell the same unit twice. Locking
the stock row makes the second request wait until the first commits, then re-read the
true value. `tests/test_concurrency.py` fires 30 parallel orders at 10 units and checks
that exactly 10 succeed. With the lock removed, that test and two others fail (all 30
orders succeed), which is how we know the lock is doing the work.

**Fixed lock order to avoid deadlocks.** Order lines are locked sorted by product id, and
transfers lock the lower warehouse id first. Two transactions that need the same rows
then always queue in the same order instead of each holding one row and waiting for the
other. Tested with mixed-order multi-item orders and simultaneous A→B / B→A transfers.

**All-or-nothing orders.** All lines are checked under lock before anything is
deducted; any failure rolls back the whole transaction. The error lists every short
line so the user can fix the order in one go.

**Ledger plus current quantity.** `stock_levels` answers "how many now?" quickly;
`stock_movements` answers "why?". Both are written in the same transaction, and a test
checks that the sum of movements equals the current quantity.

**Database constraints as a safety net.** `CHECK (quantity >= 0)` means a bug in
application code still can't store negative stock.

**Idempotency key on order creation.** A client retry (double click, timeout) with the
same key returns the original order (`200`) rather than creating a second one (`201`). A
unique index handles two simultaneous retries; the loser catches the unique violation and
returns the winner's order.

**Price snapshot on order items**, so changing a product's price later doesn't rewrite
old orders.

**Why not optimistic locking (version column)?** It works well when conflicts are rare.
Popular items at checkout conflict often, and retries would add complexity; row locks
are simpler and correct here. The trade-off is that hot rows serialise writes.

## Testing

`pytest -v` runs 35 tests:

- `test_schemas.py`: request validation (unit tests, no DB).
- `test_api.py`: HTTP endpoints against real PostgreSQL (orders, cancellations, transfers,
  low-stock, idempotency, price snapshot, dashboard numbers).
- `test_concurrency.py`: parallel threads with separate DB connections (overselling,
  deadlock avoidance, double cancel, concurrent idempotent requests).

The frontend is checked by `tsc` + ESLint + production build in CI. It has no automated
UI tests; it was exercised manually with a headless browser (place order, oversell
rejection, cancel, receive stock).

## Limitations (honest MVP scope)

- **No authentication or roles.** Anyone who can reach the API can change stock.
- **One warehouse per order**; no automatic split fulfilment across warehouses.
- **No reservations**: stock is deducted when an order is confirmed, there is no
  "pending payment" hold with expiry.
- **Low-stock alerts only cover existing stock rows.** A product that has never been
  stocked in a warehouse has no row there and isn't flagged.
- **Row locks serialise writes per (product, warehouse).** Fine for this scale; a very
  hot SKU would need a different approach (e.g. sharded counters or a queue).
- **Order ids can have gaps** (failed orders still consume a sequence value).
- Alerts are pull-only (dashboard/API); there are no emails or webhooks.
- No frontend unit tests, no pagination UI (API supports `limit`/`offset`).
- **Live demo caveats:** Render's free tier sleeps after ~15 minutes idle, so the first
  visit can take up to a minute. The demo has no login, so any visitor can change its data.
- Sample data is synthetic and generated by `app/seed.py` with a fixed random seed.

## Project layout

```
backend/
  app/            main.py, config.py, db.py, models.py, schemas.py, errors.py, seed.py
    routers/      products, warehouses, inventory, orders, dashboard
    services/     inventory.py, orders.py   (business rules + locking)
  alembic/        migrations
  tests/          unit, API, concurrency
frontend/
  src/            App.tsx, api.ts, types.ts, hooks.ts, pages/, components/
Dockerfile, render.yaml   (deployment)
docker-compose.yml
.github/workflows/ci.yml
INTERVIEW_NOTES.md
```
