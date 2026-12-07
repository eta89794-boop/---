from fastapi import APIRouter, HTTPException, Response
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from ..database import begin_write
from ..models import CartItem, Order, OrderItem
from ..schemas import CartAdd, CartItemRead, CartRead, CartUpdate, OrderCreate, OrderRead
from ..security import CurrentUser, Db
from .catalog import RecordId, product_by_id

router = APIRouter(prefix="/api", tags=["Себет және тапсырыс"])
FREE_DELIVERY_MINIMUM = 12_000
DELIVERY_CHARGE = 1_200


def delivery_fee(subtotal: int) -> int:
    return DELIVERY_CHARGE if 0 < subtotal < FREE_DELIVERY_MINIMUM else 0


def cart_lines(db: Session, user_id: int):
    return db.scalars(select(CartItem).where(CartItem.user_id == user_id).order_by(CartItem.product_id)).all()


def cart_read(db: Session, user_id: int):
    lines = cart_lines(db, user_id)
    subtotal = sum(line.quantity * line.product.price for line in lines)
    return CartRead(items=[CartItemRead.model_validate(line) for line in lines],
                    count=sum(line.quantity for line in lines), subtotal=subtotal,
                    delivery_fee=delivery_fee(subtotal))


@router.get("/cart", response_model=CartRead)
def get_cart(db: Db, user: CurrentUser):
    return cart_read(db, user.id)


@router.post("/cart/items", response_model=CartRead)
def add_item(data: CartAdd, db: Db, user: CurrentUser):
    begin_write(db)
    product = product_by_id(db, data.product_id)
    line = db.get(CartItem, (user.id, product.id))
    if line is None:
        db.add(CartItem(user_id=user.id, product_id=product.id, quantity=data.quantity))
    else:
        if line.quantity + data.quantity > 99:
            raise HTTPException(422, "Бір өнімді себетке 99 данаға дейін қосуға болады.")
        line.quantity += data.quantity
    db.commit()
    return cart_read(db, user.id)


@router.put("/cart/items/{product_id}", response_model=CartRead)
def update_item(product_id: RecordId, data: CartUpdate, db: Db, user: CurrentUser):
    begin_write(db)
    line = db.get(CartItem, (user.id, product_id))
    if line is None:
        raise HTTPException(404, "Өнім себетте жоқ.")
    line.quantity = data.quantity
    db.commit()
    return cart_read(db, user.id)


@router.delete("/cart/items/{product_id}", response_model=CartRead)
def remove_item(product_id: RecordId, db: Db, user: CurrentUser):
    begin_write(db)
    line = db.get(CartItem, (user.id, product_id))
    if line is not None:
        db.delete(line)
    db.commit()
    return cart_read(db, user.id)


def user_orders(db: Session, user_id: int):
    return db.scalars(select(Order).where(Order.user_id == user_id).order_by(Order.id.desc())).all()


@router.get("/orders", response_model=list[OrderRead])
def get_orders(db: Db, user: CurrentUser):
    return user_orders(db, user.id)


@router.delete("/orders", status_code=204, response_class=Response)
def clear_orders(db: Db, user: CurrentUser):
    begin_write(db)
    db.execute(delete(Order).where(Order.user_id == user.id))
    db.commit()


@router.post("/orders", response_model=OrderRead, status_code=201)
def create_order(data: OrderCreate, db: Db, user: CurrentUser):
    begin_write(db)
    lines = cart_lines(db, user.id)
    if not lines:
        raise HTTPException(409, "Себетіңіз бос.")
    subtotal = sum(line.quantity * line.product.price for line in lines)
    fee = delivery_fee(subtotal) if data.method == "delivery" else 0
    order = Order(
        user_id=user.id, method=data.method, customer=data.customer, phone=data.phone,
        address=data.address if data.method == "delivery" else None,
        subtotal=subtotal, delivery_fee=fee, total=subtotal + fee,
        items=[OrderItem(product_id=line.product_id, name=line.product.name,
                         unit=line.product.unit, price=line.product.price, quantity=line.quantity)
               for line in lines],
    )
    db.add(order)
    for line in lines:
        db.delete(line)
    db.commit()
    return order
