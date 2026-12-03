"""
Rattachement des demandes entrantes aux leads.

Conventions reprises des données existantes :
  leads.status : nouveau | contacte | devis_envoye | gagne | perdu
  leads.source : appel | boutique | contact | google_ads | recommandation | site_diagnostic | site_devis
  lead_events.kind : created | status | call | quote_sent | quote_accepted | invoice | payment | visit | email_in | …
"""
from datetime import datetime, timezone

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from ..config import settings
from ..models import Lead, LeadEvent


def now() -> datetime:
    return datetime.now(timezone.utc)


def add_lead_event(
    db: Session, lead_id: int, kind: str, title: str, detail: str = "", ref_type: str = "", ref_id: int | None = None
) -> LeadEvent:
    ev = LeadEvent(
        lead_id=lead_id,
        kind=kind,
        title=title[:255],
        detail=detail,
        ref_type=ref_type,
        ref_id=ref_id,
        created_at=now(),
        site_id=settings.site_id,
    )
    db.add(ev)
    return ev


def attach_lead(
    db: Session,
    *,
    name: str,
    email: str = "",
    phone: str = "",
    city: str = "",
    vehicle: str = "",
    source: str,
    value_estimate: float = 0,
    tags: list | None = None,
    notes: str = "",
    event_title: str,
    event_detail: str = "",
    event_kind: str = "form",
    ref_type: str = "",
    ref_id: int | None = None,
) -> tuple[Lead, bool]:
    """Lead existant (même e-mail ou téléphone sur ce site) enrichi, sinon nouveau lead « nouveau »."""
    email = (email or "").strip().lower()
    phone = (phone or "").strip()

    conds = []
    if email:
        conds.append(func.lower(Lead.email) == email)
    if phone:
        conds.append(Lead.phone == phone)

    lead = None
    if conds:
        lead = db.scalar(
            select(Lead)
            .where(Lead.site_id == settings.site_id, or_(*conds))
            .order_by(Lead.created_at.desc())
            .limit(1)
        )

    if lead:
        is_new = False
        lead.email = lead.email or email
        lead.phone = lead.phone or phone
        lead.city = lead.city or city
        lead.vehicle = lead.vehicle or vehicle
        lead.updated_at = now()
    else:
        is_new = True
        lead = Lead(
            name=name,
            email=email,
            phone=phone,
            city=city,
            vehicle=vehicle,
            source=source,
            status="nouveau",
            value_estimate=value_estimate,
            tags=tags or [],
            notes=notes,
            created_at=now(),
            updated_at=now(),
            site_id=settings.site_id,
            site=settings.site,
        )
        db.add(lead)
    db.flush()

    add_lead_event(
        db,
        lead.id,
        "created" if is_new else event_kind,
        event_title,
        event_detail,
        ref_type,
        ref_id,
    )
    return lead, is_new
