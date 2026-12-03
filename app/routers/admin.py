"""Back-office : toutes les routes exigent un administrateur authentifié (Bearer)."""
import re
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import delete, func, insert, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.orm import Session

from ..config import settings
from ..crud import Resource, crud_router, scoped_get
from ..database import get_db
from .. import models as m
from ..schemas import CompatibilityIn, LeadEventIn, SettingIn, read_schema
from ..security import require_admin
from ..services.leads import add_lead_event, now

router = APIRouter(prefix="/api/admin", dependencies=[Depends(require_admin)])

# ================================================================ Définitions CRUD


def _lead_created(db: Session, lead: m.Lead) -> None:
    add_lead_event(db, lead.id, "created", "Lead créé (back-office)")


def _lead_updated(db: Session, before: dict, lead: m.Lead) -> None:
    if before["status"] != lead.status:
        add_lead_event(db, lead.id, "status", f"Statut : {before['status']} → {lead.status}")


LEADS = Resource(
    m.Lead,
    "Lead",
    columns=["name", "email", "phone", "city", "vehicle", "source", "status", "value_estimate", "tags", "notes"],
    required=["name"],
    scoped=True,
    site_col=True,
    filters=["status", "source"],
    search=["name", "email", "phone", "city", "vehicle"],
    order_by=[("created_at", "desc")],
    sortable=["created_at", "updated_at", "name", "value_estimate", "status"],
    date_col="created_at",
    defaults=lambda: dict(
        email="", phone="", city="", vehicle="", source="manuel", status="nouveau",
        value_estimate=0, tags=[], notes="", created_at=now(), updated_at=now(),
    ),
    on_update=lambda: {"updated_at": now()},
    after_create=_lead_created,
    after_update=_lead_updated,
)

RESOURCES: list[tuple[str, str, Resource]] = [
    ("/leads", "CRM · Leads", LEADS),
    ("/lead-events", "CRM · Leads", Resource(
        m.LeadEvent, "Événement", scoped=True, read_only=True,
        filters=["lead_id", "kind", "ref_type"], order_by=[("created_at", "desc")], date_col="created_at",
    )),
    ("/appointments", "CRM · Rendez-vous", Resource(
        m.Appointment, "Rendez-vous",
        columns=["lead_id", "title", "kind", "start", "end", "location", "notes", "done"],
        required=["title", "kind", "start", "end"],
        scoped=True, site_col=True,
        filters=["lead_id", "kind", "done"], search=["title", "location", "notes"],
        order_by=[("start", "asc")], sortable=["start", "end"], date_col="start",
        defaults=lambda: dict(location="", notes="", done=False),
    )),
    ("/documents", "CRM · Devis et factures", Resource(
        m.Document, "Document",
        columns=[
            "kind", "number", "lead_id", "quote_id", "client_name", "client_email", "client_phone", "client_address",
            "vehicle", "lines", "subtotal", "vat_total", "total", "status", "notes",
            "issued_at", "valid_until", "sent_at", "accepted_at", "paid_at",
        ],
        required=["kind", "number", "client_name"],
        scoped=True, site_col=True,
        filters=["kind", "status", "lead_id", "quote_id"], search=["number", "client_name", "client_email", "vehicle"],
        order_by=[("issued_at", "desc")], sortable=["issued_at", "total", "number"], date_col="issued_at",
        defaults=lambda: dict(
            client_email="", client_phone="", client_address="", vehicle="", lines=[],
            subtotal=0, vat_total=0, total=0, status="brouillon", notes="", issued_at=now(),
        ),
    )),
    ("/expenses", "Finances · Dépenses", Resource(
        m.Expense, "Dépense",
        columns=["label", "category", "amount", "date"], required=["label", "category", "amount"],
        scoped=True, site_col=True,
        filters=["category"], search=["label"],
        order_by=[("date", "desc")], sortable=["date", "amount"], date_col="date",
        defaults=lambda: dict(date=now()),
    )),
    ("/mail-messages", "CRM · E-mails", Resource(
        m.MailMessage, "E-mail", columns=["read", "lead_id"], creatable=False,
        scoped=True, filters=["direction", "lead_id", "read"], search=["subject", "from_addr", "to_addr", "body_text"],
        order_by=[("created_at", "desc")], date_col="created_at",
    )),
    ("/contact-requests", "Demandes du site", Resource(
        m.ContactRequest, "Demande", columns=["status"], creatable=False,
        scoped=True, filters=["status", "request_type"], search=["name", "email", "phone", "vehicle", "message"],
        order_by=[("created_at", "desc")], date_col="created_at",
    )),
    ("/diagnostic-requests", "Demandes du site", Resource(
        m.DiagnosticRequest, "Diagnostic", columns=["status"], creatable=False,
        scoped=True, filters=["status", "verdict", "vehicle_model_id"], search=["reference", "customer_name", "email", "phone"],
        order_by=[("created_at", "desc")], date_col="created_at",
    )),
    ("/calls", "Appels", Resource(
        m.CallSession, "Appel", read_only=True, scoped=True,
        filters=["status", "channel", "answered", "transcript_status"], search=["from_number", "to_number", "call_sid"],
        order_by=[("started_at", "desc")], date_col="started_at",
    )),
    ("/call-reports", "Appels", Resource(
        m.CallReport, "Rapport d’appel", read_only=True, scoped=True,
        filters=["call_id", "sentiment", "urgency", "outcome", "caller_intent"],
        search=["summary", "customer_name", "callback_number", "vehicle"],
        order_by=[("created_at", "desc")], date_col="created_at",
    )),
    ("/orders", "Boutique · Commandes", Resource(
        m.Order, "Commande", columns=["status", "notes", "installation_fee", "total"], creatable=False,
        scoped=True, filters=["status", "delivery_method", "payment_method"], search=["reference", "customer_name", "email", "phone"],
        order_by=[("created_at", "desc")], date_col="created_at",
    )),
    ("/products", "Boutique · Produits", Resource(
        m.Product, "Produit",
        columns=[
            "sku", "name", "slug", "category", "short_description", "description", "price", "compare_at_price",
            "stock", "warranty_months", "capacity", "voltage", "image_url", "is_active",
        ],
        required=["sku", "name", "slug", "category", "price"],
        scoped=True, filters=["category", "is_active"], search=["sku", "name", "slug"],
        order_by=[("id", "asc")], sortable=["price", "stock", "name", "created_at"],
        defaults=lambda: dict(
            short_description="", description="", stock=0, warranty_months=24, capacity="", voltage="",
            is_active=True, created_at=now(),
        ),
    )),
    ("/brands", "Référentiel", Resource(
        m.Brand, "Marque", columns=["name", "slug", "logo_url", "is_active"], required=["name", "slug"],
        filters=["is_active"], search=["name", "slug"], order_by=[("name", "asc")],
        defaults=lambda: dict(is_active=True),
    )),
    ("/vehicle-models", "Référentiel", Resource(
        m.VehicleModel, "Modèle",
        columns=[
            "brand_id", "name", "slug", "body_type", "year_start", "year_end", "powertrain",
            "battery_kwh", "battery_voltage", "battery_chemistry", "image_url", "is_active",
        ],
        required=["brand_id", "name", "slug", "year_start", "powertrain", "battery_kwh", "battery_voltage", "battery_chemistry"],
        filters=["brand_id", "powertrain", "is_active"], search=["name", "slug"],
        order_by=[("brand_id", "asc"), ("name", "asc")],
        defaults=lambda: dict(body_type="", is_active=True),
    )),
    ("/symptoms", "Référentiel", Resource(
        m.Symptom, "Symptôme", columns=["slug", "title", "description", "category", "severity", "advice"],
        required=["slug", "title", "category", "severity"], filters=["category"], search=["title", "slug"],
        order_by=[("id", "asc")], defaults=lambda: dict(description="", advice=""),
    )),
    ("/fault-codes", "Référentiel", Resource(
        m.FaultCode, "Code défaut",
        columns=["code", "title", "description", "severity", "possible_causes", "recommended_action", "can_drive"],
        required=["code", "title", "severity"], search=["code", "title"], order_by=[("code", "asc")],
        defaults=lambda: dict(description="", possible_causes=[], recommended_action="", can_drive=False),
    )),
    ("/guides", "Référentiel", Resource(
        m.Guide, "Guide", columns=["slug", "title", "excerpt", "content", "category", "read_minutes", "published_at"],
        required=["slug", "title", "category"], filters=["category"], search=["title", "slug"],
        order_by=[("published_at", "desc")],
        defaults=lambda: dict(excerpt="", content="", read_minutes=5, published_at=now()),
    )),
]

_BY_PATH = {path: res for path, _, res in RESOURCES}

# ================================================================ Routes spécifiques
# Déclarées AVANT les routeurs génériques pour garder un ordre clair dans la doc.

LeadEventRead = read_schema(m.LeadEvent)
AppointmentRead = read_schema(m.Appointment)
DocumentRead = read_schema(m.Document)
MailRead = read_schema(m.MailMessage)
CallRead = read_schema(m.CallSession)
CallMessageRead = read_schema(m.CallMessage)
CallReportRead = read_schema(m.CallReport)
OrderItemRead = read_schema(m.OrderItem)
LeadRead = read_schema(m.Lead)


@router.get("/leads/{lead_id}/timeline", tags=["CRM · Leads"], summary="Fiche lead complète")
def lead_timeline(lead_id: int, db: Session = Depends(get_db)):
    lead = scoped_get(db, LEADS, lead_id)

    def rows(model, order):
        return db.scalars(select(model).where(model.lead_id == lead_id).order_by(order)).all()

    return {
        "lead": LeadRead.model_validate(lead),
        "events": [LeadEventRead.model_validate(x) for x in rows(m.LeadEvent, m.LeadEvent.created_at.desc())],
        "appointments": [AppointmentRead.model_validate(x) for x in rows(m.Appointment, m.Appointment.start.desc())],
        "documents": [DocumentRead.model_validate(x) for x in rows(m.Document, m.Document.issued_at.desc())],
        "mails": [MailRead.model_validate(x) for x in rows(m.MailMessage, m.MailMessage.created_at.desc())],
    }


@router.post("/leads/{lead_id}/events", status_code=201, tags=["CRM · Leads"], summary="Ajouter une note / un événement")
def add_event(lead_id: int, body: LeadEventIn, db: Session = Depends(get_db)):
    scoped_get(db, LEADS, lead_id)
    ev = add_lead_event(db, lead_id, body.kind, body.title, body.detail)
    db.commit()
    return LeadEventRead.model_validate(ev)


@router.get("/calls/{call_id}/full", tags=["Appels"], summary="Appel + transcription + rapport")
def call_full(call_id: int, db: Session = Depends(get_db)):
    call = scoped_get(db, _BY_PATH["/calls"], call_id)
    messages = db.scalars(
        select(m.CallMessage)
        .where(m.CallMessage.call_id == call_id)
        .order_by(m.CallMessage.offset_seconds.asc().nulls_last(), m.CallMessage.id)
    ).all()
    report = db.scalar(select(m.CallReport).where(m.CallReport.call_id == call_id))
    return {
        **CallRead.model_validate(call).model_dump(),
        "messages": [CallMessageRead.model_validate(x) for x in messages],
        "report": CallReportRead.model_validate(report) if report else None,
    }


@router.get("/orders/{order_id}/items", tags=["Boutique · Commandes"], response_model=list[OrderItemRead])
def order_items(order_id: int, db: Session = Depends(get_db)):
    scoped_get(db, _BY_PATH["/orders"], order_id)
    return db.scalars(select(m.OrderItem).where(m.OrderItem.order_id == order_id).order_by(m.OrderItem.id)).all()


@router.get("/products/{product_id}/compatibility", tags=["Boutique · Produits"], response_model=list[int])
def get_compatibility(product_id: int, db: Session = Depends(get_db)):
    scoped_get(db, _BY_PATH["/products"], product_id)
    return db.scalars(
        select(m.ProductCompatibility.vehicle_model_id).where(m.ProductCompatibility.product_id == product_id)
    ).all()


@router.put("/products/{product_id}/compatibility", tags=["Boutique · Produits"], response_model=list[int])
def set_compatibility(product_id: int, body: CompatibilityIn, db: Session = Depends(get_db)):
    """Remplace la liste complète des modèles compatibles."""
    scoped_get(db, _BY_PATH["/products"], product_id)
    ids = sorted(set(body.vehicle_model_ids))
    db.execute(delete(m.ProductCompatibility).where(m.ProductCompatibility.product_id == product_id))
    if ids:
        db.execute(insert(m.ProductCompatibility), [{"product_id": product_id, "vehicle_model_id": i} for i in ids])
    db.commit()
    return ids


# ---------------------------------------------------------------- Paramètres


@router.get("/settings", tags=["Paramètres"], response_model=dict[str, str])
def get_settings(db: Session = Depends(get_db)):
    rows = db.scalars(select(m.CompanySetting).where(m.CompanySetting.site_id == settings.site_id)).all()
    return {r.key: r.value for r in sorted(rows, key=lambda r: r.key)}


@router.put("/settings/{key}", tags=["Paramètres"])
def put_setting(key: str, body: SettingIn, db: Session = Depends(get_db)):
    if not re.fullmatch(r"[a-z0-9_]{1,60}", key):
        raise HTTPException(400, "Clé invalide.")
    stmt = pg_insert(m.CompanySetting).values(key=key, value=body.value, site_id=settings.site_id)
    db.execute(stmt.on_conflict_do_update(index_elements=["site_id", "key"], set_={"value": stmt.excluded.value}))
    db.commit()
    return {"key": key, "value": body.value}


# ---------------------------------------------------------------- Tableau de bord


@router.get("/stats", tags=["Tableau de bord"])
def stats(date_from: datetime | None = None, date_to: datetime | None = None, db: Session = Depends(get_db)):
    """Indicateurs du site. Paramètres optionnels : date_from, date_to (ISO 8601)."""
    sid = settings.site_id

    def rng(col):
        conds = []
        if date_from:
            conds.append(col >= date_from)
        if date_to:
            conds.append(col < date_to)
        return conds

    L, D, E, C, A = m.Lead, m.Document, m.Expense, m.CallSession, m.Appointment

    by_status = db.execute(
        select(L.status, func.count()).where(L.site_id == sid, *rng(L.created_at)).group_by(L.status)
    ).all()
    by_source = db.execute(
        select(L.source, func.count(), func.count().filter(L.status == "gagne"))
        .where(L.site_id == sid, *rng(L.created_at))
        .group_by(L.source)
        .order_by(func.count().desc())
    ).all()
    paid, outstanding, invoices = db.execute(
        select(
            func.coalesce(func.sum(D.total).filter(D.status == "payee"), 0),
            func.coalesce(func.sum(D.total).filter(D.status != "payee"), 0),
            func.count(),
        ).where(D.site_id == sid, D.kind == "facture", *rng(D.issued_at))
    ).one()
    quotes = db.execute(
        select(D.status, func.count(), func.coalesce(func.sum(D.total), 0))
        .where(D.site_id == sid, D.kind == "devis", *rng(D.issued_at))
        .group_by(D.status)
    ).all()
    expenses = db.scalar(select(func.coalesce(func.sum(E.amount), 0)).where(E.site_id == sid, *rng(E.date)))
    calls_total, calls_answered, avg_duration = db.execute(
        select(func.count(), func.count().filter(C.answered.is_(True)), func.coalesce(func.avg(C.duration_seconds), 0))
        .where(C.site_id == sid, *rng(C.started_at))
    ).one()
    upcoming = db.scalars(
        select(A).where(A.site_id == sid, A.done.is_(False), A.start >= now()).order_by(A.start).limit(10)
    ).all()

    return {
        "site_id": sid,
        "leads": {
            "by_status": {s: n for s, n in by_status},
            "by_source": [{"source": s, "count": n, "won": w} for s, n, w in by_source],
        },
        "revenue": {"paid": float(paid), "outstanding": float(outstanding), "invoices": invoices},
        "quotes": [{"status": s, "count": n, "amount": float(a)} for s, n, a in quotes],
        "expenses": float(expenses),
        "margin": round(float(paid) - float(expenses), 2),
        "calls": {"total": calls_total, "answered": calls_answered, "avg_duration": int(avg_duration)},
        "upcoming_appointments": [AppointmentRead.model_validate(x) for x in upcoming],
    }


# ================================================================ Routeurs génériques

for _path, _tag, _res in RESOURCES:
    router.include_router(crud_router(_res, _path, _tag))
