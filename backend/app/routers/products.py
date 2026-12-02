from fastapi import APIRouter, Depends, Query, status
from sqlalchemy import func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.db import get_db
from app.errors import Conflict, NotFound
from app.models import Product, StockLevel
from app.schemas import ProductCreate, ProductOut, ProductUpdate, ProductWithStock

router = APIRouter(prefix="/products", tags=["products"])


@router.get("", response_model=list[ProductWithStock])
def list_products(
    q: str | None = Query(default=None, description="Search by SKU or name"),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
):
    total_qty = func.coalesce(func.sum(StockLevel.quantity), 0).label("total_quantity")
    stmt = (
        select(Product, total_qty)
        .outerjoin(StockLevel, StockLevel.product_id == Product.id)
        .group_by(Product.id)
        .order_by(Product.sku)
        .limit(limit)
        .offset(offset)
    )
    if q:
        like = f"%{q.strip()}%"
        stmt = stmt.where(or_(Product.sku.ilike(like), Product.name.ilike(like)))
    out = []
    for product, qty in db.execute(stmt):
        data = ProductOut.model_validate(product).model_dump()
        out.append(ProductWithStock(**data, total_quantity=qty))
    return out


@router.post("", response_model=ProductOut, status_code=status.HTTP_201_CREATED)
def create_product(body: ProductCreate, db: Session = Depends(get_db)):
    product = Product(**body.model_dump())
    db.add(product)
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise Conflict(f"SKU {body.sku} already exists") from exc
    db.refresh(product)
    return product


@router.get("/{product_id}", response_model=ProductOut)
def get_product(product_id: int, db: Session = Depends(get_db)):
    product = db.get(Product, product_id)
    if product is None:
        raise NotFound(f"Product {product_id} not found")
    return product


@router.patch("/{product_id}", response_model=ProductOut)
def update_product(product_id: int, body: ProductUpdate, db: Session = Depends(get_db)):
    product = db.get(Product, product_id)
    if product is None:
        raise NotFound(f"Product {product_id} not found")
    for field, value in body.model_dump(exclude_unset=True).items():
        if value is not None:
            setattr(product, field, value)
    db.commit()
    db.refresh(product)
    return product
