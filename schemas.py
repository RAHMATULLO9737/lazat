from pydantic import BaseModel, Field
from typing import Optional, List

class ProductIn(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    description: str = ""
    price: int = Field(gt=0)
    category: str
    stock: int = Field(ge=0)
    discount: int = Field(default=0, ge=0, le=90)
    image: str = ""
    available: bool = True

class CartItemIn(BaseModel):
    product_id: int
    quantity: int = Field(ge=1, le=50)

class CheckoutIn(BaseModel):
    customer_name: str = Field(min_length=3, max_length=120)
    phone: str = Field(min_length=7, max_length=25)
    address: str = Field(min_length=5, max_length=500)
    payment: str
    promo_code: Optional[str] = None
    note: str = Field(default="", max_length=300)
    latitude: Optional[float] = None
    longitude: Optional[float] = None
    items: Optional[List[CartItemIn]] = None   # saytdan to'g'ridan-to'g'ri yuboriladi

class PromoIn(BaseModel):
    code: str = Field(min_length=3, max_length=20)
    percent: int = Field(ge=1, le=90)
