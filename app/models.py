"""
Modèles SQLAlchemy calqués sur le schéma existant de la base « voltcare » (dump volteo.sql).

L'API ne crée ni ne modifie aucune table : ces classes ne servent qu'à lire/écrire.
Les colonnes site_id / site ont des valeurs par défaut côté SQL ; l'API les renseigne
de toute façon explicitement avec la configuration (SITE_ID / SITE).
"""
from datetime import datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import (
    JSON,
    Boolean,
    DateTime,
    Double,
    ForeignKey,
    Integer,
    Numeric,
    String,
    Text,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column

from .database import Base

TS = DateTime(timezone=True)
MONEY = Numeric(10, 2)


def site_id_col() -> Mapped[str]:
    return mapped_column(String(32), nullable=False, server_default=text("'hybride-center'"), index=True)


def site_col(default: str = "voltcare") -> Mapped[str]:
    return mapped_column(String(30), nullable=False, server_default=text(f"'{default}'"), index=True)


# ---------------------------------------------------------------- Référentiel


class User(Base):
    __tablename__ = "users"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    email: Mapped[str] = mapped_column(String(255), unique=True, index=True)
    full_name: Mapped[str] = mapped_column(String(255))
    hashed_password: Mapped[str] = mapped_column(String(255))
    is_admin: Mapped[bool] = mapped_column(Boolean)
    created_at: Mapped[datetime] = mapped_column(TS)


class Brand(Base):
    __tablename__ = "brands"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(100), unique=True)
    slug: Mapped[str] = mapped_column(String(120), unique=True, index=True)
    logo_url: Mapped[str | None] = mapped_column(String(500))
    is_active: Mapped[bool] = mapped_column(Boolean)


class VehicleModel(Base):
    __tablename__ = "vehicle_models"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    brand_id: Mapped[int] = mapped_column(ForeignKey("brands.id", ondelete="CASCADE"), index=True)
    name: Mapped[str] = mapped_column(String(150))
    slug: Mapped[str] = mapped_column(String(200), unique=True, index=True)
    body_type: Mapped[str] = mapped_column(String(50))
    year_start: Mapped[int] = mapped_column(Integer)
    year_end: Mapped[int | None] = mapped_column(Integer)
    powertrain: Mapped[str] = mapped_column(String(10))
    battery_kwh: Mapped[float] = mapped_column(Double)
    battery_voltage: Mapped[int] = mapped_column(Integer)
    battery_chemistry: Mapped[str] = mapped_column(String(50))
    image_url: Mapped[str | None] = mapped_column(String(500))
    is_active: Mapped[bool] = mapped_column(Boolean)


class Product(Base):
    __tablename__ = "products"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    sku: Mapped[str] = mapped_column(String(60))
    name: Mapped[str] = mapped_column(String(255))
    slug: Mapped[str] = mapped_column(String(255), index=True)
    category: Mapped[str] = mapped_column(String(50), index=True)
    short_description: Mapped[str] = mapped_column(String(500))
    description: Mapped[str] = mapped_column(Text)
    price: Mapped[Decimal] = mapped_column(MONEY)
    compare_at_price: Mapped[Decimal | None] = mapped_column(MONEY)
    stock: Mapped[int] = mapped_column(Integer)
    warranty_months: Mapped[int] = mapped_column(Integer)
    capacity: Mapped[str] = mapped_column(String(50))
    voltage: Mapped[str] = mapped_column(String(50))
    image_url: Mapped[str | None] = mapped_column(String(500))
    is_active: Mapped[bool] = mapped_column(Boolean)
    created_at: Mapped[datetime] = mapped_column(TS)
    site_id: Mapped[str] = site_id_col()


class ProductCompatibility(Base):
    __tablename__ = "product_compatibility"
    product_id: Mapped[int] = mapped_column(ForeignKey("products.id", ondelete="CASCADE"), primary_key=True)
    vehicle_model_id: Mapped[int] = mapped_column(ForeignKey("vehicle_models.id", ondelete="CASCADE"), primary_key=True)


class Symptom(Base):
    __tablename__ = "symptoms"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    slug: Mapped[str] = mapped_column(String(120), unique=True)
    title: Mapped[str] = mapped_column(String(200))
    description: Mapped[str] = mapped_column(Text)
    category: Mapped[str] = mapped_column(String(50))
    severity: Mapped[int] = mapped_column(Integer)
    advice: Mapped[str] = mapped_column(Text)


class FaultCode(Base):
    __tablename__ = "fault_codes"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    code: Mapped[str] = mapped_column(String(10), unique=True, index=True)
    title: Mapped[str] = mapped_column(String(255))
    description: Mapped[str] = mapped_column(Text)
    severity: Mapped[int] = mapped_column(Integer)
    possible_causes: Mapped[Any] = mapped_column(JSON)
    recommended_action: Mapped[str] = mapped_column(Text)
    can_drive: Mapped[bool] = mapped_column(Boolean)


class Guide(Base):
    __tablename__ = "guides"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    slug: Mapped[str] = mapped_column(String(200), unique=True, index=True)
    title: Mapped[str] = mapped_column(String(255))
    excerpt: Mapped[str] = mapped_column(Text)
    content: Mapped[str] = mapped_column(Text)
    category: Mapped[str] = mapped_column(String(80))
    read_minutes: Mapped[int] = mapped_column(Integer)
    published_at: Mapped[datetime] = mapped_column(TS)


class CompanySetting(Base):
    __tablename__ = "company_settings"
    key: Mapped[str] = mapped_column(String(60), primary_key=True)
    value: Mapped[str] = mapped_column(Text)
    site_id: Mapped[str] = mapped_column(String(32), primary_key=True, server_default=text("'hybride-center'"))


# ---------------------------------------------------------------- CRM


class Lead(Base):
    __tablename__ = "leads"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(255))
    email: Mapped[str] = mapped_column(String(255), index=True)
    phone: Mapped[str] = mapped_column(String(50), index=True)
    city: Mapped[str] = mapped_column(String(120))
    vehicle: Mapped[str] = mapped_column(String(255))
    source: Mapped[str] = mapped_column(String(40))
    status: Mapped[str] = mapped_column(String(30), index=True)
    value_estimate: Mapped[Decimal] = mapped_column(MONEY)
    tags: Mapped[Any] = mapped_column(JSON)
    notes: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(TS, index=True)
    updated_at: Mapped[datetime] = mapped_column(TS)
    site_id: Mapped[str] = site_id_col()
    site: Mapped[str] = site_col()


class LeadEvent(Base):
    __tablename__ = "lead_events"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    lead_id: Mapped[int] = mapped_column(ForeignKey("leads.id", ondelete="CASCADE"), index=True)
    kind: Mapped[str] = mapped_column(String(30))
    title: Mapped[str] = mapped_column(String(255))
    detail: Mapped[str] = mapped_column(Text)
    ref_type: Mapped[str] = mapped_column(String(30))
    ref_id: Mapped[int | None] = mapped_column(Integer)
    created_at: Mapped[datetime] = mapped_column(TS)
    site_id: Mapped[str] = site_id_col()


class Appointment(Base):
    __tablename__ = "appointments"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    lead_id: Mapped[int | None] = mapped_column(ForeignKey("leads.id", ondelete="SET NULL"), index=True)
    title: Mapped[str] = mapped_column(String(255))
    kind: Mapped[str] = mapped_column(String(30))
    start: Mapped[datetime] = mapped_column(TS, index=True)
    end: Mapped[datetime] = mapped_column(TS)
    location: Mapped[str] = mapped_column(String(255))
    notes: Mapped[str] = mapped_column(Text)
    done: Mapped[bool] = mapped_column(Boolean)
    site_id: Mapped[str] = site_id_col()
    site: Mapped[str] = site_col()


class Document(Base):
    """Devis (kind='devis') et factures (kind='facture')."""

    __tablename__ = "documents"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    kind: Mapped[str] = mapped_column(String(10), index=True)
    number: Mapped[str] = mapped_column(String(40), unique=True, index=True)
    lead_id: Mapped[int | None] = mapped_column(ForeignKey("leads.id", ondelete="SET NULL"), index=True)
    quote_id: Mapped[int | None] = mapped_column(ForeignKey("documents.id", ondelete="SET NULL"))
    client_name: Mapped[str] = mapped_column(String(255))
    client_email: Mapped[str] = mapped_column(String(255))
    client_phone: Mapped[str] = mapped_column(String(50))
    client_address: Mapped[str] = mapped_column(String(500))
    vehicle: Mapped[str] = mapped_column(String(255))
    lines: Mapped[Any] = mapped_column(JSON)
    subtotal: Mapped[Decimal] = mapped_column(MONEY)
    vat_total: Mapped[Decimal] = mapped_column(MONEY)
    total: Mapped[Decimal] = mapped_column(MONEY)
    status: Mapped[str] = mapped_column(String(20), index=True)
    notes: Mapped[str] = mapped_column(Text)
    issued_at: Mapped[datetime] = mapped_column(TS, index=True)
    valid_until: Mapped[datetime | None] = mapped_column(TS)
    sent_at: Mapped[datetime | None] = mapped_column(TS)
    accepted_at: Mapped[datetime | None] = mapped_column(TS)
    paid_at: Mapped[datetime | None] = mapped_column(TS)
    site_id: Mapped[str] = site_id_col()
    site: Mapped[str] = site_col()


class Expense(Base):
    __tablename__ = "expenses"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    label: Mapped[str] = mapped_column(String(255))
    category: Mapped[str] = mapped_column(String(50))
    amount: Mapped[Decimal] = mapped_column(MONEY)
    date: Mapped[datetime] = mapped_column(TS, index=True)
    site_id: Mapped[str] = site_id_col()
    site: Mapped[str] = site_col("")


class MailMessage(Base):
    __tablename__ = "mail_messages"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    direction: Mapped[str] = mapped_column(String(3))
    lead_id: Mapped[int | None] = mapped_column(ForeignKey("leads.id", ondelete="SET NULL"), index=True)
    from_addr: Mapped[str] = mapped_column(String(255))
    to_addr: Mapped[str] = mapped_column(String(255))
    subject: Mapped[str] = mapped_column(String(500))
    body_html: Mapped[str] = mapped_column(Text)
    body_text: Mapped[str] = mapped_column(Text)
    read: Mapped[bool] = mapped_column(Boolean)
    error: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(TS, index=True)
    site_id: Mapped[str] = site_id_col()
    site: Mapped[str] = site_col()


class ContactRequest(Base):
    __tablename__ = "contact_requests"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(255))
    email: Mapped[str] = mapped_column(String(255))
    phone: Mapped[str] = mapped_column(String(50))
    city: Mapped[str] = mapped_column(String(120))
    request_type: Mapped[str] = mapped_column(String(50))
    vehicle: Mapped[str] = mapped_column(String(255))
    message: Mapped[str] = mapped_column(Text)
    wants_callback: Mapped[bool] = mapped_column(Boolean)
    status: Mapped[str] = mapped_column(String(30))
    created_at: Mapped[datetime] = mapped_column(TS)
    site_id: Mapped[str] = site_id_col()
    site: Mapped[str] = site_col()


class DiagnosticRequest(Base):
    __tablename__ = "diagnostic_requests"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    reference: Mapped[str] = mapped_column(String(30), unique=True, index=True)
    vehicle_model_id: Mapped[int | None] = mapped_column(ForeignKey("vehicle_models.id"))
    vehicle_year: Mapped[int | None] = mapped_column(Integer)
    mileage_km: Mapped[int | None] = mapped_column(Integer)
    symptom_ids: Mapped[Any] = mapped_column(JSON)
    fault_codes: Mapped[Any] = mapped_column(JSON)
    health_score: Mapped[int] = mapped_column(Integer)
    verdict: Mapped[str] = mapped_column(String(30))
    recommended_service: Mapped[str] = mapped_column(String(50))
    estimate_min: Mapped[Decimal] = mapped_column(MONEY)
    estimate_max: Mapped[Decimal] = mapped_column(MONEY)
    explanation: Mapped[Any] = mapped_column(JSON)
    customer_name: Mapped[str | None] = mapped_column(String(255))
    email: Mapped[str | None] = mapped_column(String(255))
    phone: Mapped[str | None] = mapped_column(String(50))
    city: Mapped[str | None] = mapped_column(String(120))
    status: Mapped[str] = mapped_column(String(30))
    created_at: Mapped[datetime] = mapped_column(TS)
    site_id: Mapped[str] = site_id_col()
    site: Mapped[str] = site_col()


# ---------------------------------------------------------------- Appels (agent vocal)


class CallSession(Base):
    __tablename__ = "call_sessions"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    call_sid: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    channel: Mapped[str] = mapped_column(String(10))
    from_number: Mapped[str] = mapped_column(String(50))
    to_number: Mapped[str] = mapped_column(String(50))
    status: Mapped[str] = mapped_column(String(30))
    answered: Mapped[bool] = mapped_column(Boolean)
    employee_number: Mapped[str] = mapped_column(String(50))
    transcript_status: Mapped[str] = mapped_column(String(20))
    transcript_error: Mapped[str | None] = mapped_column(Text)
    recording_sid: Mapped[str | None] = mapped_column(String(64))
    recording_channels: Mapped[int] = mapped_column(Integer)
    turns: Mapped[int] = mapped_column(Integer)
    started_at: Mapped[datetime] = mapped_column(TS)
    ended_at: Mapped[datetime | None] = mapped_column(TS)
    duration_seconds: Mapped[int | None] = mapped_column(Integer)
    recording_url: Mapped[str | None] = mapped_column(String(500))
    site_id: Mapped[str] = site_id_col()
    site: Mapped[str] = site_col()


class CallMessage(Base):
    __tablename__ = "call_messages"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    call_id: Mapped[int] = mapped_column(ForeignKey("call_sessions.id", ondelete="CASCADE"), index=True)
    role: Mapped[str] = mapped_column(String(10))
    content: Mapped[str] = mapped_column(Text)
    offset_seconds: Mapped[float | None] = mapped_column(Double)
    created_at: Mapped[datetime] = mapped_column(TS)
    site_id: Mapped[str] = site_id_col()


class CallReport(Base):
    __tablename__ = "call_reports"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    call_id: Mapped[int] = mapped_column(ForeignKey("call_sessions.id", ondelete="CASCADE"), unique=True)
    summary: Mapped[str] = mapped_column(Text)
    caller_intent: Mapped[str] = mapped_column(String(80))
    sentiment: Mapped[str] = mapped_column(String(20))
    urgency: Mapped[str] = mapped_column(String(20))
    lead_score: Mapped[int] = mapped_column(Integer)
    customer_name: Mapped[str] = mapped_column(String(255))
    callback_number: Mapped[str] = mapped_column(String(50))
    vehicle: Mapped[str] = mapped_column(String(255))
    symptoms: Mapped[Any] = mapped_column(JSON)
    action_items: Mapped[Any] = mapped_column(JSON)
    outcome: Mapped[str] = mapped_column(String(40))
    commitments: Mapped[Any] = mapped_column(JSON)
    employee_score: Mapped[int | None] = mapped_column(Integer)
    employee_strengths: Mapped[Any] = mapped_column(JSON)
    employee_improvements: Mapped[Any] = mapped_column(JSON)
    raw: Mapped[Any] = mapped_column(JSON)
    email_sent: Mapped[bool] = mapped_column(Boolean)
    email_sent_at: Mapped[datetime | None] = mapped_column(TS)
    email_error: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(TS)
    site_id: Mapped[str] = site_id_col()


# ---------------------------------------------------------------- Boutique


class Order(Base):
    __tablename__ = "orders"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    reference: Mapped[str] = mapped_column(String(30), unique=True, index=True)
    customer_name: Mapped[str] = mapped_column(String(255))
    email: Mapped[str] = mapped_column(String(255))
    phone: Mapped[str] = mapped_column(String(50))
    address: Mapped[str] = mapped_column(String(500))
    city: Mapped[str] = mapped_column(String(120))
    postal_code: Mapped[str] = mapped_column(String(20))
    delivery_method: Mapped[str] = mapped_column(String(30))
    payment_method: Mapped[str] = mapped_column(String(30))
    notes: Mapped[str] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(30))
    subtotal: Mapped[Decimal] = mapped_column(MONEY)
    installation_fee: Mapped[Decimal] = mapped_column(MONEY)
    total: Mapped[Decimal] = mapped_column(MONEY)
    created_at: Mapped[datetime] = mapped_column(TS)
    site_id: Mapped[str] = site_id_col()
    site: Mapped[str] = site_col()


class OrderItem(Base):
    __tablename__ = "order_items"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    order_id: Mapped[int] = mapped_column(ForeignKey("orders.id", ondelete="CASCADE"))
    product_id: Mapped[int] = mapped_column(ForeignKey("products.id"))
    product_name: Mapped[str] = mapped_column(String(255))
    quantity: Mapped[int] = mapped_column(Integer)
    unit_price: Mapped[Decimal] = mapped_column(MONEY)
    site_id: Mapped[str] = site_id_col()
