"""Catalogue public : marques, modèles, produits, compatibilités, diagnostic, guides."""
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import exists, func, or_, select
from sqlalchemy.orm import Session

from ..config import settings
from ..database import get_db
from ..models import Brand, FaultCode, Guide, Product, ProductCompatibility as PC, Symptom, VehicleModel
from ..schemas import (
    BrandDetail,
    BrandSummary,
    CategoryCount,
    FaultCodeRead,
    GuideRead,
    GuideSummary,
    ProductDetail,
    ProductPage,
    SymptomRead,
    VehicleModelDetail,
    VehicleModelOut,
)
from ..services.leads import now

router = APIRouter(prefix="/api", tags=["Catalogue"])


def _row(obj) -> dict:
    return {c.key: getattr(obj, c.key) for c in obj.__table__.columns}


def _site_products():
    return (Product.is_active.is_(True), Product.site_id == settings.site_id)


# ---------------------------------------------------------------- Marques


@router.get("/brands", response_model=list[BrandSummary])
def list_brands(db: Session = Depends(get_db)):
    stmt = (
        select(Brand, func.count(VehicleModel.id).filter(VehicleModel.is_active.is_(True)))
        .outerjoin(VehicleModel, VehicleModel.brand_id == Brand.id)
        .where(Brand.is_active.is_(True))
        .group_by(Brand.id)
        .order_by(Brand.name)
    )
    return [{**_row(b), "model_count": n} for b, n in db.execute(stmt)]


@router.get("/brands/{slug}", response_model=BrandDetail)
def get_brand(slug: str, db: Session = Depends(get_db)):
    brand = db.scalar(select(Brand).where(Brand.slug == slug, Brand.is_active.is_(True)))
    if not brand:
        raise HTTPException(404, "Marque introuvable.")
    models = db.scalars(
        select(VehicleModel)
        .where(VehicleModel.brand_id == brand.id, VehicleModel.is_active.is_(True))
        .order_by(VehicleModel.name, VehicleModel.year_start)
    ).all()
    return {**_row(brand), "models": models}


# ---------------------------------------------------------------- Modèles de véhicules


def _models_query():
    return (
        select(VehicleModel, Brand.name, Brand.slug)
        .join(Brand, Brand.id == VehicleModel.brand_id)
        .where(VehicleModel.is_active.is_(True), Brand.is_active.is_(True))
    )


@router.get("/vehicle-models", response_model=list[VehicleModelOut])
def list_vehicle_models(
    brand: str | None = Query(None, description="Slug de la marque"),
    powertrain: str | None = Query(None, description="HEV, PHEV, BEV…"),
    year: int | None = Query(None, ge=1990, le=2100),
    db: Session = Depends(get_db),
):
    stmt = _models_query()
    if brand:
        stmt = stmt.where(Brand.slug == brand)
    if powertrain:
        stmt = stmt.where(VehicleModel.powertrain == powertrain)
    if year:
        stmt = stmt.where(
            VehicleModel.year_start <= year,
            or_(VehicleModel.year_end.is_(None), VehicleModel.year_end >= year),
        )
    stmt = stmt.order_by(Brand.name, VehicleModel.name, VehicleModel.year_start)
    return [{**_row(vm), "brand_name": bn, "brand_slug": bs} for vm, bn, bs in db.execute(stmt)]


@router.get("/vehicle-models/{slug}", response_model=VehicleModelDetail)
def get_vehicle_model(slug: str, db: Session = Depends(get_db)):
    row = db.execute(_models_query().where(VehicleModel.slug == slug)).first()
    if not row:
        raise HTTPException(404, "Modèle introuvable.")
    vm, bn, bs = row
    products = db.scalars(
        select(Product)
        .join(PC, PC.product_id == Product.id)
        .where(PC.vehicle_model_id == vm.id, *_site_products())
        .order_by(Product.price)
    ).all()
    return {**_row(vm), "brand_name": bn, "brand_slug": bs, "products": products}


# ---------------------------------------------------------------- Produits

PRODUCT_SORTS = {
    "pertinence": (Product.category, Product.price),
    "prix": (Product.price.asc(),),
    "-prix": (Product.price.desc(),),
    "nom": (Product.name.asc(),),
    "recent": (Product.created_at.desc(),),
}


@router.get("/categories", response_model=list[CategoryCount])
def list_categories(db: Session = Depends(get_db)):
    stmt = (
        select(Product.category, func.count())
        .where(*_site_products())
        .group_by(Product.category)
        .order_by(Product.category)
    )
    return [{"category": c, "count": n} for c, n in db.execute(stmt)]


@router.get("/products", response_model=ProductPage)
def list_products(
    category: str | None = None,
    q: str | None = None,
    vehicle: str | None = Query(None, description="Slug du modèle de véhicule"),
    brand: str | None = Query(None, description="Slug de la marque"),
    in_stock: bool = False,
    sort: str = Query("pertinence", description="pertinence, prix, -prix, nom, recent"),
    limit: int = Query(100, ge=1, le=200),
    offset: int = Query(0, ge=0),
    db: Session = Depends(get_db),
):
    if sort not in PRODUCT_SORTS:
        raise HTTPException(400, f"Tri inconnu. Valeurs : {', '.join(PRODUCT_SORTS)}.")
    stmt = select(Product).where(*_site_products())
    if category:
        stmt = stmt.where(Product.category == category)
    if q:
        like = f"%{q.strip()}%"
        stmt = stmt.where(or_(Product.name.ilike(like), Product.short_description.ilike(like), Product.sku.ilike(like)))
    if vehicle:
        stmt = stmt.where(
            exists()
            .where(PC.product_id == Product.id, PC.vehicle_model_id == VehicleModel.id, VehicleModel.slug == vehicle)
        )
    if brand:
        stmt = stmt.where(
            exists().where(
                PC.product_id == Product.id,
                PC.vehicle_model_id == VehicleModel.id,
                VehicleModel.brand_id == Brand.id,
                Brand.slug == brand,
            )
        )
    if in_stock:
        stmt = stmt.where(Product.stock > 0)

    total = db.scalar(select(func.count()).select_from(stmt.subquery()))
    items = db.scalars(stmt.order_by(*PRODUCT_SORTS[sort]).limit(limit).offset(offset)).all()
    return {"total": total, "limit": limit, "offset": offset, "items": items}


@router.get("/products/{slug}", response_model=ProductDetail)
def get_product(slug: str, db: Session = Depends(get_db)):
    product = db.scalar(select(Product).where(Product.slug == slug, *_site_products()))
    if not product:
        raise HTTPException(404, "Produit introuvable.")
    rows = db.execute(
        select(VehicleModel, Brand.name, Brand.slug)
        .join(PC, PC.vehicle_model_id == VehicleModel.id)
        .join(Brand, Brand.id == VehicleModel.brand_id)
        .where(PC.product_id == product.id)
        .order_by(Brand.name, VehicleModel.name)
    )
    vehicles = [{**_row(vm), "brand_name": bn, "brand_slug": bs} for vm, bn, bs in rows]
    return {**_row(product), "compatible_vehicles": vehicles}


# ---------------------------------------------------------------- Diagnostic


@router.get("/symptoms", response_model=list[SymptomRead], tags=["Diagnostic"])
def list_symptoms(category: str | None = None, db: Session = Depends(get_db)):
    stmt = select(Symptom)
    if category:
        stmt = stmt.where(Symptom.category == category)
    return db.scalars(stmt.order_by(Symptom.severity.desc(), Symptom.title)).all()


@router.get("/fault-codes", response_model=list[FaultCodeRead], tags=["Diagnostic"])
def list_fault_codes(q: str | None = None, db: Session = Depends(get_db)):
    stmt = select(FaultCode)
    if q:
        like = f"%{q.strip()}%"
        stmt = stmt.where(or_(FaultCode.code.ilike(like), FaultCode.title.ilike(like)))
    return db.scalars(stmt.order_by(FaultCode.code)).all()


@router.get("/fault-codes/{code}", response_model=FaultCodeRead, tags=["Diagnostic"])
def get_fault_code(code: str, db: Session = Depends(get_db)):
    fc = db.scalar(select(FaultCode).where(func.upper(FaultCode.code) == code.upper()))
    if not fc:
        raise HTTPException(404, "Code défaut introuvable.")
    return fc


# ---------------------------------------------------------------- Guides


@router.get("/guides", response_model=list[GuideSummary], tags=["Guides"])
def list_guides(category: str | None = None, db: Session = Depends(get_db)):
    stmt = select(Guide).where(Guide.published_at <= now())
    if category:
        stmt = stmt.where(Guide.category == category)
    return db.scalars(stmt.order_by(Guide.published_at.desc())).all()


@router.get("/guides/{slug}", response_model=GuideRead, tags=["Guides"])
def get_guide(slug: str, db: Session = Depends(get_db)):
    guide = db.scalar(select(Guide).where(Guide.slug == slug, Guide.published_at <= now()))
    if not guide:
        raise HTTPException(404, "Guide introuvable.")
    return guide
