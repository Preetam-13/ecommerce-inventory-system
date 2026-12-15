from decimal import Decimal

from fastapi import APIRouter, Depends, Query
from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from app.cache import Cache, get_cache, product_key
from app.config import settings
from app.database import get_db
from app.deps import require_admin
from app.errors import AppError, not_found
from app.models import Product
from app.schemas import ProductCreate, ProductOut, ProductPage, ProductUpdate, StockAdjust

router = APIRouter(prefix="/products", tags=["products"])


@router.get("", response_model=ProductPage)
def list_products(
    page: int = Query(1, ge=1),
    size: int = Query(20, ge=1, le=100),
    category: str | None = None,
    min_price: Decimal | None = Query(None, ge=0),
    max_price: Decimal | None = Query(None, ge=0),
    q: str | None = Query(None, max_length=100, description="Search product names"),
    in_stock: bool = False,
    db: Session = Depends(get_db),
):
    stmt = select(Product)
    if category:
        stmt = stmt.where(Product.category == category)
    if min_price is not None:
        stmt = stmt.where(Product.price >= min_price)
    if max_price is not None:
        stmt = stmt.where(Product.price <= max_price)
    if q:
        stmt = stmt.where(Product.name.ilike(f"%{q}%"))
    if in_stock:
        stmt = stmt.where(Product.stock - Product.reserved > 0)

    total = db.scalar(select(func.count()).select_from(stmt.subquery()))
    items = db.scalars(stmt.order_by(Product.id).offset((page - 1) * size).limit(size)).all()
    return ProductPage(items=items, total=total, page=page, size=size)


@router.get("/{product_id}", response_model=ProductOut)
def get_product(product_id: int, db: Session = Depends(get_db), cache: Cache = Depends(get_cache)):
    key = product_key(product_id)
    cached = cache.get(key)
    if cached is not None:
        return cached
    product = db.get(Product, product_id)
    if product is None:
        raise not_found("Product")
    data = ProductOut.model_validate(product).model_dump(mode="json")
    cache.set(key, data, settings.product_cache_seconds)
    return data


@router.post("", response_model=ProductOut, status_code=201, dependencies=[Depends(require_admin)])
def create_product(body: ProductCreate, db: Session = Depends(get_db)):
    product = Product(**body.model_dump(), reserved=0)
    db.add(product)
    db.commit()
    return product


@router.patch("/{product_id}", response_model=ProductOut, dependencies=[Depends(require_admin)])
def update_product(
    product_id: int, body: ProductUpdate, db: Session = Depends(get_db), cache: Cache = Depends(get_cache)
):
    product = db.get(Product, product_id)
    if product is None:
        raise not_found("Product")
    for field, value in body.model_dump(exclude_unset=True).items():
        if value is None:
            raise AppError(422, "validation_error", f"{field} cannot be null")
        setattr(product, field, value)
    db.commit()
    cache.delete(product_key(product_id))
    return product


@router.post("/{product_id}/stock", response_model=ProductOut, dependencies=[Depends(require_admin)])
def adjust_stock(
    product_id: int, body: StockAdjust, db: Session = Depends(get_db), cache: Cache = Depends(get_cache)
):
    """Restock (positive change) or write off (negative change) units.

    Stock can never drop below the units already reserved by open orders. The check and the
    update happen in one SQL statement, so a checkout running at the same moment cannot slip in between.
    """
    result = db.execute(
        update(Product)
        .where(Product.id == product_id, Product.stock + body.change >= Product.reserved)
        .values(stock=Product.stock + body.change)
        .execution_options(synchronize_session=False)
    )
    if result.rowcount != 1:
        db.rollback()
        if db.get(Product, product_id) is None:
            raise not_found("Product")
        raise AppError(409, "stock_below_reserved", "Stock cannot go below the units reserved by open orders")
    db.commit()
    cache.delete(product_key(product_id))
    product = db.get(Product, product_id)
    db.refresh(product)
    return product
