"""
Schémas Pydantic.

Les schémas de lecture / création / mise à jour des tables sont générés à partir des
modèles SQLAlchemy (une seule source de vérité : models.py). Les schémas des formulaires
publics et des réponses composées sont écrits à la main.
"""
from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, EmailStr, Field, create_model
from sqlalchemy import JSON, Boolean, DateTime, Double, Integer, Numeric, String, Text

from . import models as m


def _py_type(col) -> Any:
    t = col.type
    if isinstance(t, JSON):
        return Any
    if isinstance(t, Boolean):
        return bool
    if isinstance(t, Integer):
        return int
    if isinstance(t, (Numeric, Double)):
        return float
    if isinstance(t, DateTime):
        return datetime
    if isinstance(t, (String, Text)):
        return str
    return Any


def read_schema(model) -> type[BaseModel]:
    fields = {}
    for col in model.__table__.columns:
        t = _py_type(col)
        fields[col.key] = (t | None, None) if col.nullable else (t, ...)
    return create_model(f"{model.__name__}Read", __config__=ConfigDict(from_attributes=True), **fields)


def write_schema(model, columns: list[str], required: list[str] = (), suffix: str = "Create") -> type[BaseModel]:
    cols = model.__table__.columns
    fields = {}
    for name in columns:
        col = cols[name]
        t = _py_type(col)
        if name in required:
            fields[name] = (t, ...)
        else:
            fields[name] = (t | None, None)
    return create_model(f"{model.__name__}{suffix}", __config__=ConfigDict(extra="forbid"), **fields)


def page_schema(read: type[BaseModel]) -> type[BaseModel]:
    return create_model(
        read.__name__.replace("Read", "Page"),
        total=(int, ...),
        limit=(int, ...),
        offset=(int, ...),
        items=(list[read], ...),
    )


# Schémas de lecture générés (utilisés aussi par les routes publiques).
BrandRead = read_schema(m.Brand)
VehicleModelRead = read_schema(m.VehicleModel)
ProductRead = read_schema(m.Product)
SymptomRead = read_schema(m.Symptom)
FaultCodeRead = read_schema(m.FaultCode)
GuideRead = read_schema(m.Guide)


# ---------------------------------------------------------------- Catalogue public


class BrandSummary(BaseModel):
    id: int
    name: str
    slug: str
    logo_url: str | None
    model_count: int


class VehicleModelOut(VehicleModelRead):
    brand_name: str
    brand_slug: str


class BrandDetail(BaseModel):
    id: int
    name: str
    slug: str
    logo_url: str | None
    models: list[VehicleModelRead]


class ProductSummary(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    sku: str
    name: str
    slug: str
    category: str
    short_description: str
    price: float
    compare_at_price: float | None
    stock: int
    warranty_months: int
    capacity: str
    voltage: str
    image_url: str | None


class ProductPage(BaseModel):
    total: int
    limit: int
    offset: int
    items: list[ProductSummary]


class CompatibleVehicle(BaseModel):
    id: int
    name: str
    slug: str
    year_start: int
    year_end: int | None
    powertrain: str
    battery_voltage: int
    battery_chemistry: str
    brand_name: str
    brand_slug: str


class ProductDetail(ProductRead):
    compatible_vehicles: list[CompatibleVehicle]


class VehicleModelDetail(VehicleModelOut):
    products: list[ProductRead]


class CategoryCount(BaseModel):
    category: str
    count: int


class GuideSummary(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    slug: str
    title: str
    excerpt: str
    category: str
    read_minutes: int
    published_at: datetime


# ---------------------------------------------------------------- Formulaires publics


class LeadIn(BaseModel):
    """Formulaire de contact ou de devis du site."""

    type: str = Field(pattern="^(quote|contact)$")
    name: str = Field(min_length=1, max_length=255)
    email: EmailStr | None = None
    phone: str = Field("", max_length=50)
    city: str = Field("", max_length=120)
    vehicle: str = Field("", max_length=255)
    request_type: str = Field("", max_length=50)
    message: str = Field("", max_length=5000)
    wants_callback: bool = False
    details: dict[str, Any] = Field(default_factory=dict)
    website: str = Field("", description="Champ piège anti-robots : doit rester vide.")


class SubmitResult(BaseModel):
    delivered: bool
    reference: str | None = None
    total: float | None = None


class OrderItemIn(BaseModel):
    product_id: int | None = None
    slug: str | None = None
    quantity: int = Field(ge=1, le=99)


class OrderIn(BaseModel):
    customer_name: str = Field(min_length=1, max_length=255)
    email: EmailStr
    phone: str = Field(min_length=1, max_length=50)
    address: str = Field("", max_length=500)
    city: str = Field("", max_length=120)
    postal_code: str = Field("", max_length=20)
    delivery_method: str = Field(min_length=1, max_length=30)
    payment_method: str = Field(min_length=1, max_length=30)
    notes: str = Field("", max_length=2000)
    items: list[OrderItemIn] = Field(min_length=1, max_length=50)


# ---------------------------------------------------------------- Authentification


class LoginIn(BaseModel):
    email: str = Field(min_length=3, max_length=255)
    password: str = Field(min_length=1)


class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    email: str
    full_name: str
    is_admin: bool
    created_at: datetime | None = None


class TokenOut(BaseModel):
    token: str
    token_type: str = "bearer"
    user: UserOut


class ChangePasswordIn(BaseModel):
    current_password: str
    new_password: str = Field(min_length=10)


# ---------------------------------------------------------------- Admin divers


class LeadEventIn(BaseModel):
    kind: str = Field("note", max_length=30)
    title: str = Field(min_length=1, max_length=255)
    detail: str = ""


class CompatibilityIn(BaseModel):
    vehicle_model_ids: list[int]


class SettingIn(BaseModel):
    value: str
