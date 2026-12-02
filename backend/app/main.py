from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.config import settings
from app.errors import DomainError
from app.routers import dashboard, inventory, orders, products, warehouses

app = FastAPI(
    title="StockPilot API",
    version="0.1.0",
    description="Inventory and order management: products, warehouses, stock levels, "
    "stock movements and orders that deduct stock transactionally.",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[o.strip() for o in settings.cors_origins.split(",") if o.strip()],
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.exception_handler(DomainError)
async def domain_error_handler(_: Request, exc: DomainError):
    return JSONResponse(status_code=exc.status_code, content={"detail": exc.message, **exc.details})


@app.get("/api/health", tags=["meta"])
def health():
    return {"status": "ok"}


for r in (products.router, warehouses.router, inventory.router, orders.router, dashboard.router):
    app.include_router(r, prefix="/api")
