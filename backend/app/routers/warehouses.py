from fastapi import APIRouter, Depends, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.db import get_db
from app.errors import Conflict, NotFound
from app.models import Warehouse
from app.schemas import WarehouseCreate, WarehouseOut

router = APIRouter(prefix="/warehouses", tags=["warehouses"])


@router.get("", response_model=list[WarehouseOut])
def list_warehouses(db: Session = Depends(get_db)):
    return db.scalars(select(Warehouse).order_by(Warehouse.code)).all()


@router.post("", response_model=WarehouseOut, status_code=status.HTTP_201_CREATED)
def create_warehouse(body: WarehouseCreate, db: Session = Depends(get_db)):
    wh = Warehouse(**body.model_dump())
    db.add(wh)
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise Conflict(f"Warehouse code {body.code} already exists") from exc
    db.refresh(wh)
    return wh


@router.get("/{warehouse_id}", response_model=WarehouseOut)
def get_warehouse(warehouse_id: int, db: Session = Depends(get_db)):
    wh = db.get(Warehouse, warehouse_id)
    if wh is None:
        raise NotFound(f"Warehouse {warehouse_id} not found")
    return wh
