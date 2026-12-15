from datetime import datetime
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, EmailStr, Field

Price = Decimal


class UserCreate(BaseModel):
    email: EmailStr
    password: str = Field(min_length=8, max_length=72)  # bcrypt uses at most 72 bytes


class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    email: str
    role: str


class Token(BaseModel):
    access_token: str
    token_type: str = "bearer"


class ProductCreate(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    description: str = Field(default="", max_length=2000)
    category: str = Field(min_length=1, max_length=100)
    price: Price = Field(gt=0, max_digits=10, decimal_places=2)
    stock: int = Field(default=0, ge=0)


class ProductUpdate(BaseModel):
    """Every field is optional; only the fields sent are changed. Stock has its own endpoint."""

    name: str | None = Field(default=None, min_length=1, max_length=200)
    description: str | None = Field(default=None, max_length=2000)
    category: str | None = Field(default=None, min_length=1, max_length=100)
    price: Price | None = Field(default=None, gt=0, max_digits=10, decimal_places=2)


class StockAdjust(BaseModel):
    change: int = Field(description="Units to add (positive) or remove (negative)")


class ProductOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    description: str
    category: str
    price: Price
    stock: int
    reserved: int
    available: int


class ProductPage(BaseModel):
    items: list[ProductOut]
    total: int
    page: int
    size: int


class CartItemIn(BaseModel):
    product_id: int
    quantity: int = Field(gt=0, le=100)


class CartLine(BaseModel):
    product_id: int
    name: str
    unit_price: Price
    quantity: int
    line_total: Price


class CartOut(BaseModel):
    items: list[CartLine]
    total: Price


class OrderItemOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    product_id: int
    quantity: int
    unit_price: Price


class OrderOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    status: str
    total: Price
    created_at: datetime
    items: list[OrderItemOut]
