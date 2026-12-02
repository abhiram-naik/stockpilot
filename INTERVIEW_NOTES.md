# StockPilot: interview notes

A plain-language guide to explaining this project. Read README.md first for setup.

## 30-second pitch

"StockPilot is an inventory and order management backend with a React dashboard. It
tracks stock per product per warehouse, keeps a ledger of every stock change, and places
orders in a single database transaction so stock can't be oversold, even when many
orders hit the same item at once. I tested that with parallel threads against
PostgreSQL: 30 buyers, 10 units, exactly 10 orders succeed."

## The one problem worth explaining well: overselling

Without protection, two requests run like this:

```
Request A: read quantity = 1
Request B: read quantity = 1
Request A: 1 >= 1, write quantity = 0, order confirmed
Request B: 1 >= 1, write quantity = 0, order confirmed   <-- sold one item twice
```

This is a **race condition** (a "lost update").

**Fix used here:** `SELECT ... FOR UPDATE` (see `lock_stock_row` in
`backend/app/services/inventory.py`). It locks the stock row until the transaction ends.
Request B's read waits until A commits, then sees `0` and is rejected.

**How I know it works:** `tests/test_concurrency.py::test_no_overselling_last_units`
starts 30 threads at the same moment (a `threading.Barrier`), each with its own DB
connection. Exactly 10 succeed and stock ends at 0. I also removed the lock on purpose
and re-ran it: all 30 orders succeeded, so the test really catches the bug.

### Likely follow-up questions

**Q: What's a transaction?** A group of database changes that succeed or fail together
(atomic). If anything fails midway, `rollback()` undoes all of it.

**Q: Couldn't you just use a transaction without the lock?** No. PostgreSQL's default
isolation level (READ COMMITTED) lets two transactions read the same old value. The lock
(or a stricter isolation level) is what stops it.

**Q: Alternatives?**
1. *Atomic conditional update*: `UPDATE stock SET qty = qty - 1 WHERE id = ? AND qty >= 1`,
   then check rows affected. Very fast for a single item; harder to report all shortages
   for a multi-item order.
2. *Optimistic locking*: a `version` column; update only if version unchanged, else retry.
   Good when conflicts are rare; checkout of popular items conflicts often.
3. *SERIALIZABLE isolation*: the database detects conflicts and aborts one transaction;
   the app must retry.
I chose row locks because they're simple, correct, and easy to reason about.

**Q: What's a deadlock and how did you avoid it?** Transaction 1 locks A then wants B;
transaction 2 locks B then wants A; both wait forever (PostgreSQL detects it and kills
one). I always lock rows in a fixed order: order lines sorted by product id, transfers by
warehouse id. There's a test with half the orders listing (A, B) and half (B, A).

**Q: Downside of row locks?** Writes to the same (product, warehouse) row queue up one
at a time. Fine for this scale; for a flash sale on one SKU you'd look at splitting stock
into buckets or putting orders through a queue.

## Other design points

- **All-or-nothing orders.** Check every line under lock first; only then deduct. Any
  error rolls back everything. The 409 response lists every short line.
- **Ledger (`stock_movements`) + current value (`stock_levels`).** Like a bank account
  balance plus statement. Both written in the same transaction; a test checks they agree.
- **CHECK constraints** (`quantity >= 0`, `quantity > 0` on order items): the database
  refuses bad data even if app code has a bug. Defence in depth.
- **Idempotency key.** If a client times out and retries `POST /orders`, it sends the
  same key and gets the same order back instead of a duplicate. A UNIQUE index covers
  the case of two retries arriving at once.
- **Price snapshot.** `order_items.unit_price` is copied at order time, so price changes
  don't rewrite history.
- **Order state machine.** CONFIRMED → SHIPPED or CONFIRMED → CANCELLED. Cancel locks the
  order row so two cancel clicks can't restock twice (tested).
- **Layering.** Routers (HTTP) → services (rules) → models (DB). Services take a session,
  so tests call them directly.
- **Money as `Decimal` / `NUMERIC(12,2)`**, never float (0.1 + 0.2 != 0.3 in floats). The
  API sends money as strings for the same reason.
- **Migrations with Alembic**: schema changes are versioned code; CI checks upgrade and
  downgrade both work.

## Testing story

- 8 unit tests (validation), 22 API integration tests, 5 concurrency tests: 35 total.
- Tests run on real PostgreSQL, not SQLite, because locking and CHECK behaviour is what
  matters and SQLite doesn't support `FOR UPDATE`.
- CI (GitHub Actions) spins up Postgres, runs migrations up/down, runs pytest, and lints
  and builds the frontend.

## Honest limitations (say these before they ask)

No auth; one warehouse per order; no reservation/hold step; low-stock alerts only cover
products that have a stock row in that warehouse; no frontend unit tests; sample data is
synthetic.

## If asked "what would you add next?"

1. Auth with roles (viewer / warehouse staff / admin).
2. Reservations: hold stock for N minutes while payment completes, release on expiry.
3. Split fulfilment across warehouses (nearest first).
4. Purchase orders and suppliers, with automatic reorder suggestions from sales velocity.
5. Event outbox to notify other services (e.g. shipping) reliably.

## Where to look in the code

| Topic | File |
|---|---|
| Row locking | `backend/app/services/inventory.py` → `lock_stock_row` |
| Order placement | `backend/app/services/orders.py` → `place_order` |
| Tables + constraints | `backend/app/models.py` |
| Concurrency tests | `backend/tests/test_concurrency.py` |
| Error → HTTP mapping | `backend/app/main.py` |
| Frontend API client | `frontend/src/api.ts` |
