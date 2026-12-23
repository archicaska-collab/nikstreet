"""Pydantic-схемы запросов."""
import re
from typing import Literal

from pydantic import BaseModel, Field, field_validator

EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


class OrderItemIn(BaseModel):
    product_id: int
    size: str = Field(min_length=1, max_length=20)
    color: str = Field(default="", max_length=40)
    qty: int = Field(ge=1, le=20)


class OrderIn(BaseModel):
    name: str = Field(min_length=2, max_length=80)
    phone: str
    email: str
    delivery: Literal["cdek", "post", "pickup"]
    address: str = Field(default="", max_length=250)
    payment: Literal["card", "sbp"]
    comment: str = Field(default="", max_length=500)
    promo: str | None = None
    consent: bool
    items: list[OrderItemIn] = Field(min_length=1, max_length=50)

    @field_validator("phone")
    @classmethod
    def _phone(cls, v: str) -> str:
        digits = re.sub(r"\D", "", v)
        if not 10 <= len(digits) <= 15:
            raise ValueError("Укажите телефон полностью")
        return v.strip()

    @field_validator("email")
    @classmethod
    def _email(cls, v: str) -> str:
        if not EMAIL_RE.match(v.strip()):
            raise ValueError("Некорректный e-mail")
        return v.strip()

    @field_validator("consent")
    @classmethod
    def _consent(cls, v: bool) -> bool:
        if not v:
            raise ValueError("Нужно согласие с офертой")
        return v


class PromoIn(BaseModel):
    code: str = Field(min_length=1, max_length=40)


class LoginIn(BaseModel):
    login: str
    password: str


class Color(BaseModel):
    name: str
    hex: str = Field(pattern=r"^#[0-9a-fA-F]{6}$")


class SizeStock(BaseModel):
    size: str = Field(min_length=1, max_length=20)
    stock: int = Field(ge=0, le=100000)


class ProductIn(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    description: str = ""
    category: Literal["Одежда", "Обувь", "Аксессуары"]
    subcategory: str = ""
    collection: str = ""
    price: int = Field(ge=0)
    old_price: int | None = Field(default=None, ge=0)
    is_new: bool = False
    is_sale: bool = False
    active: bool = True
    colors: list[Color] = []
    specs: list[str] = []
    images: list[str] = []
    sizes: list[SizeStock] = []


class LookIn(BaseModel):
    title: str = Field(min_length=2, max_length=80)
    description: str = Field(default="", max_length=300)
    product_ids: list[int] = Field(default=[], max_length=24)


class SiteImageIn(BaseModel):
    url: str = Field(pattern=r"^/uploads/[A-Za-z0-9_.-]+$")


class StatusIn(BaseModel):
    status: Literal["new", "paid", "shipped", "done", "cancelled"]
