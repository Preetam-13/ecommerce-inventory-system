from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.cache import Cache, get_cache, product_key
from app.database import get_db
from app.deps import get_current_user
from app.models import Order, User
from app.schemas import OrderOut
from app.services import orders as service

router = APIRouter(prefix="/orders", tags=["orders"])


def _forget_products(cache: Cache, order: Order) -> None:
    # Stock numbers changed, so cached product details are out of date.
    cache.delete(*(product_key(item.product_id) for item in order.items))


@router.post("", response_model=OrderOut, status_code=201)
def checkout(user: User = Depends(get_current_user), db: Session = Depends(get_db), cache: Cache = Depends(get_cache)):
    """Place an order from the cart. Stock is reserved until the order is confirmed or cancelled."""
    order = service.place_order(db, user.id)
    _forget_products(cache, order)
    return order


@router.get("", response_model=list[OrderOut])
def my_orders(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return db.scalars(select(Order).where(Order.user_id == user.id).order_by(Order.id.desc())).all()


@router.get("/{order_id}", response_model=OrderOut)
def get_order(order_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return service.get_order_for(db, order_id, user)


@router.post("/{order_id}/confirm", response_model=OrderOut)
def confirm(order_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db), cache: Cache = Depends(get_cache)):
    """Mark the order as paid. In a real shop a payment provider's webhook would call this."""
    order = service.confirm_order(db, service.get_order_for(db, order_id, user))
    _forget_products(cache, order)
    return order


@router.post("/{order_id}/cancel", response_model=OrderOut)
def cancel(order_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db), cache: Cache = Depends(get_cache)):
    order = service.cancel_order(db, service.get_order_for(db, order_id, user))
    _forget_products(cache, order)
    return order
