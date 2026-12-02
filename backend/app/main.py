from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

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


# Production: serve the built React dashboard from the same server (see Dockerfile).
# Any non-API path returns index.html so the single-page app can handle it.
if settings.static_dir and Path(settings.static_dir, "index.html").is_file():
    _static = Path(settings.static_dir)
    app.mount("/assets", StaticFiles(directory=_static / "assets"), name="assets")

    @app.get("/{path:path}", include_in_schema=False)
    def spa(path: str):
        if path.startswith("api/"):
            return JSONResponse(status_code=404, content={"detail": "Not Found"})
        candidate = (_static / path).resolve()
        if path and candidate.is_file() and _static.resolve() in candidate.parents:
            return FileResponse(candidate)
        return FileResponse(_static / "index.html")
