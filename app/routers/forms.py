"""Envois publics du site : demandes de contact / devis, commandes."""
from datetime import datetime
from decimal import Decimal

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import func, or_, select, text
from sqlalchemy.orm import Session

from ..config import settings
from ..database import get_db
from ..models import ContactRequest, Order, OrderItem, Product
from ..schemas import LeadIn, OrderIn, SubmitResult
from ..security import RateLimit
from ..services.leads import attach_lead, now

# Anti-abus : 10 envois par IP et par route sur 15 minutes.
router = APIRouter(prefix="/api", tags=["Formulaires"], dependencies=[Depends(RateLimit(10, 15 * 60))])

LEAD_TYPES = {
    "quote": ("site_devis", "formulaire de devis du site"),
    "contact": ("contact", "formulaire de contact du site"),
}


@router.post("/leads", response_model=SubmitResult, status_code=201)
def submit_lead(body: LeadIn, db: Session = Depends(get_db)):
    """Formulaire contact / devis → contact_requests + leads + lead_events."""
    if body.website.strip():  # robot
        return SubmitResult(delivered=True)
    if not body.email and not body.phone.strip():
        raise HTTPException(400, "E-mail ou téléphone requis.")

    source, label = LEAD_TYPES[body.type]
    detail_lines = [f"{k} : {v}" for k, v in body.details.items() if str(v or "").strip()]
    message = "\n".join(x for x in [body.message.strip(), *detail_lines] if x)
    email = (body.email or "").lower()

    req = ContactRequest(
        name=body.name.strip(),
        email=email,
        phone=body.phone.strip(),
        city=body.city.strip(),
        request_type=(body.request_type or body.type)[:50],
        vehicle=body.vehicle.strip(),
        message=message,
        wants_callback=body.wants_callback,
        status="nouveau",
        created_at=now(),
        site_id=settings.site_id,
        site=settings.site,
    )
    db.add(req)
    db.flush()

    attach_lead(
        db,
        name=body.name.strip(),
        email=email,
        phone=body.phone,
        city=body.city.strip(),
        vehicle=body.vehicle.strip(),
        source=source,
        tags=[x for x in [body.type, body.request_type] if x],
        notes=message,
        event_title=f"Demande reçue ({label})",
        event_detail=message,
        ref_type="contact_request",
        ref_id=req.id,
    )
    db.commit()
    return SubmitResult(delivered=True, reference=f"DEM-{req.id:05d}")


@router.post("/orders", response_model=SubmitResult, status_code=201)
def submit_order(body: OrderIn, db: Session = Depends(get_db)):
    """
    Commande boutique. Les prix sont TOUJOURS relus en base ; le stock est verrouillé,
    vérifié et décrémenté dans la même transaction. Crée/enrichit un lead « boutique ».
    """
    lines: list[tuple[Product, int]] = []
    for it in body.items:
        if not it.product_id and not it.slug:
            raise HTTPException(400, "Produit manquant dans le panier.")
        p = db.scalar(
            select(Product)
            .where(
                Product.site_id == settings.site_id,
                Product.is_active.is_(True),
                or_(Product.id == (it.product_id or 0), Product.slug == (it.slug or "")),
            )
            .with_for_update()
        )
        if not p:
            raise HTTPException(400, f"Produit introuvable : {it.product_id or it.slug}.")
        if p.stock < it.quantity:
            raise HTTPException(400, f"Stock insuffisant pour « {p.name} » (disponible : {p.stock}).")
        lines.append((p, it.quantity))

    subtotal = sum((p.price * q for p, q in lines), Decimal("0"))
    installation_fee = Decimal("0")  # fixé plus tard par l'atelier (modifiable en admin)
    total = subtotal + installation_fee

    order_id = db.scalar(text("SELECT nextval('orders_id_seq')"))
    reference = f"VC-CMD-{datetime.now().year}-{order_id:04d}"
    order = Order(
        id=order_id,
        reference=reference,
        customer_name=body.customer_name.strip(),
        email=str(body.email).lower(),
        phone=body.phone.strip(),
        address=body.address.strip(),
        city=body.city.strip(),
        postal_code=body.postal_code.strip(),
        delivery_method=body.delivery_method,
        payment_method=body.payment_method,
        notes=body.notes,
        status="nouvelle",
        subtotal=subtotal,
        installation_fee=installation_fee,
        total=total,
        created_at=now(),
        site_id=settings.site_id,
        site=settings.site,
    )
    db.add(order)
    db.flush()
    for p, q in lines:
        db.add(
            OrderItem(
                order_id=order_id,
                product_id=p.id,
                product_name=p.name,
                quantity=q,
                unit_price=p.price,
                site_id=settings.site_id,
            )
        )
        p.stock -= q

    attach_lead(
        db,
        name=body.customer_name.strip(),
        email=str(body.email),
        phone=body.phone,
        city=body.city.strip(),
        source="boutique",
        value_estimate=float(total),
        notes=f"Commande {reference}",
        event_kind="order",
        event_title=f"Commande {reference} ({total:.2f} €)",
        event_detail="\n".join(f"{q} × {p.name}" for p, q in lines),
        ref_type="order",
        ref_id=order_id,
    )
    db.commit()
    return SubmitResult(delivered=True, reference=reference, total=float(total))
