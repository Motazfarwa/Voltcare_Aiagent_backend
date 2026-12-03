"""
Fabrique de routeurs CRUD génériques pour le back-office.

Les noms de colonnes viennent uniquement de la définition (liste blanche) ;
les valeurs passent toujours par SQLAlchemy (requêtes paramétrées).
"""
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response
from sqlalchemy import String, cast, func, or_, select
from sqlalchemy.orm import Session

from .config import settings
from .database import get_db
from .schemas import page_schema, read_schema, write_schema

RESERVED = {"q", "limit", "offset", "sort", "from", "to"}


@dataclass
class Resource:
    model: Any
    label: str = "Élément"
    columns: list[str] = field(default_factory=list)  # colonnes modifiables
    required: list[str] = field(default_factory=list)  # obligatoires à la création
    update_columns: list[str] | None = None  # par défaut = columns
    scoped: bool = False  # table avec site_id
    site_col: bool = False  # table avec colonne site
    filters: list[str] = field(default_factory=list)
    search: list[str] = field(default_factory=list)
    order_by: list[tuple[str, str]] = field(default_factory=lambda: [("id", "desc")])
    sortable: list[str] = field(default_factory=list)
    date_col: str | None = None
    defaults: Callable[[], dict] = dict
    on_update: Callable[[], dict] = dict
    read_only: bool = False
    creatable: bool = True
    deletable: bool = True
    after_create: Callable[[Session, Any], None] | None = None
    after_update: Callable[[Session, dict, Any], None] | None = None


def scoped_get(db: Session, res: Resource, obj_id: int):
    stmt = select(res.model).where(res.model.id == obj_id)
    if res.scoped:
        stmt = stmt.where(res.model.site_id == settings.site_id)
    obj = db.scalar(stmt)
    if obj is None:
        raise HTTPException(404, f"{res.label} introuvable.")
    return obj


def crud_router(res: Resource, prefix: str, tag: str) -> APIRouter:
    M = res.model
    Read = read_schema(M)
    Page = page_schema(Read)
    router = APIRouter(prefix=prefix, tags=[tag])

    filter_doc = f"Filtres : {', '.join(res.filters)}. " if res.filters else ""
    search_doc = f"Recherche `q` sur : {', '.join(res.search)}. " if res.search else ""
    sort_doc = f"Tri `sort` (préfixe `-` = décroissant) : {', '.join(res.sortable)}." if res.sortable else ""

    @router.get("", response_model=Page, summary=f"Lister ({tag})", description=filter_doc + search_doc + sort_doc)
    def list_items(
        request: Request,
        q: str | None = None,
        sort: str | None = None,
        date_from: datetime | None = Query(None, alias="from"),
        date_to: datetime | None = Query(None, alias="to"),
        limit: int = Query(50, ge=1, le=200),
        offset: int = Query(0, ge=0),
        db: Session = Depends(get_db),
    ):
        stmt = select(M)
        if res.scoped:
            stmt = stmt.where(M.site_id == settings.site_id)
        for f in res.filters:
            val = request.query_params.get(f)
            if val in (None, ""):
                continue
            col = getattr(M, f)
            stmt = stmt.where(col.is_(None) if val == "null" else cast(col, String) == val)
        if q and res.search:
            like = f"%{q.strip()}%"
            stmt = stmt.where(or_(*[cast(getattr(M, c), String).ilike(like) for c in res.search]))
        if res.date_col and date_from:
            stmt = stmt.where(getattr(M, res.date_col) >= date_from)
        if res.date_col and date_to:
            stmt = stmt.where(getattr(M, res.date_col) < date_to)

        total = db.scalar(select(func.count()).select_from(stmt.subquery()))

        if sort:
            name = sort.lstrip("-")
            if name not in res.sortable:
                raise HTTPException(400, f"Tri impossible sur « {name} ».")
            col = getattr(M, name)
            order = [col.desc() if sort.startswith("-") else col.asc(), M.id.desc()]
        else:
            order = [getattr(getattr(M, c), d)() for c, d in res.order_by]
        items = db.scalars(stmt.order_by(*order).limit(limit).offset(offset)).all()
        return {"total": total, "limit": limit, "offset": offset, "items": items}

    @router.get("/{obj_id}", response_model=Read, summary=f"Détail ({tag})")
    def get_item(obj_id: int, db: Session = Depends(get_db)):
        return scoped_get(db, res, obj_id)

    if res.read_only:
        return router

    upd_cols = res.update_columns if res.update_columns is not None else res.columns

    if res.creatable and res.columns:
        Create = write_schema(M, res.columns, res.required, "Create")

        @router.post("", response_model=Read, status_code=201, summary=f"Créer ({tag})")
        def create_item(body: Create, db: Session = Depends(get_db)):  # type: ignore[valid-type]
            data = {**res.defaults(), **body.model_dump(exclude_unset=True)}
            if res.scoped:
                data["site_id"] = settings.site_id
            if res.site_col:
                data.setdefault("site", settings.site)
            obj = M(**data)
            db.add(obj)
            db.flush()
            if res.after_create:
                res.after_create(db, obj)
            db.commit()
            db.refresh(obj)
            return obj

    if upd_cols:
        Update = write_schema(M, upd_cols, (), "Update")

        @router.patch("/{obj_id}", response_model=Read, summary=f"Modifier ({tag})")
        def update_item(obj_id: int, body: Update, db: Session = Depends(get_db)):  # type: ignore[valid-type]
            data = body.model_dump(exclude_unset=True)
            if not data:
                raise HTTPException(400, "Aucun champ modifiable fourni.")
            obj = scoped_get(db, res, obj_id)
            before = {c.key: getattr(obj, c.key) for c in M.__table__.columns}
            for k, v in {**data, **res.on_update()}.items():
                setattr(obj, k, v)
            db.flush()
            if res.after_update:
                res.after_update(db, before, obj)
            db.commit()
            db.refresh(obj)
            return obj

    if res.deletable:

        @router.delete("/{obj_id}", status_code=204, summary=f"Supprimer ({tag})")
        def delete_item(obj_id: int, db: Session = Depends(get_db)):
            obj = scoped_get(db, res, obj_id)
            db.delete(obj)
            db.commit()
            return Response(status_code=204)

    return router
