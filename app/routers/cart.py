from decimal import Decimal

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database import get_db
from app.deps import get_current_user
from app.errors import AppError, not_found
from app.models import CartItem, Product, User
from app.schemas import CartItemIn, CartLine, CartOut

router = APIRouter(prefix="/cart", tags=["cart"])


def _cart(db: Session, user_id: int) -> CartOut:
    rows = db.execute(
        select(CartItem, Product)
        .join(Product, CartItem.product_id == Product.id)
        .where(CartItem.user_id == user_id)
        .order_by(CartItem.id)
    ).all()
    lines = [
        CartLine(
            product_id=product.id,
            name=product.name,
            unit_price=product.price,
            quantity=item.quantity,
            line_total=product.price * item.quantity,
        )
        for item, product in rows
    ]
    return CartOut(items=lines, total=sum((line.line_total for line in lines), Decimal("0")))


@router.get("", response_model=CartOut)
def view_cart(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return _cart(db, user.id)


@router.post("/items", response_model=CartOut)
def add_to_cart(body: CartItemIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Add units to the cart. This only checks stock to give early feedback; nothing is
    reserved until checkout, where stock is checked again atomically."""
    product = db.get(Product, body.product_id)
    if product is None:
        raise not_found("Product")
    item = db.scalar(select(CartItem).where(CartItem.user_id == user.id, CartItem.product_id == product.id))
    new_quantity = body.quantity + (item.quantity if item else 0)
    if new_quantity > product.available:
        raise AppError(409, "insufficient_stock", f"Only {product.available} of {product.name} available")
    if item:
        item.quantity = new_quantity
    else:
        db.add(CartItem(user_id=user.id, product_id=product.id, quantity=new_quantity))
    db.commit()
    return _cart(db, user.id)


@router.delete("/items/{product_id}", response_model=CartOut)
def remove_from_cart(product_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    item = db.scalar(select(CartItem).where(CartItem.user_id == user.id, CartItem.product_id == product_id))
    if item is None:
        raise not_found("Cart item")
    db.delete(item)
    db.commit()
    return _cart(db, user.id)
