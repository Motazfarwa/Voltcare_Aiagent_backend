import logging
from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.orm import Session
from starlette.exceptions import HTTPException as StarletteHTTPException

from .config import settings
from .database import engine, get_db
from .routers import admin, auth, catalog, forms

logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
log = logging.getLogger("voltcare")


@asynccontextmanager
async def lifespan(_app: FastAPI):
    try:
        with engine.connect() as conn:
            db = conn.scalar(text("SELECT current_database()"))
        log.info("Base connectée : « %s » (site_id=%s)", db, settings.site_id)
    except Exception as exc:  # l'API démarre quand même ; /api/health signalera l'erreur
        log.error("Connexion PostgreSQL impossible : %s", exc)
    yield
    engine.dispose()


app = FastAPI(
    title="API Voltcare",
    version="0.1.0",
    description="Backend FastAPI branché sur la base PostgreSQL « voltcare » (batteries hybrides, CRM, appels).",
    lifespan=lifespan,
    docs_url="/api/docs",
    redoc_url="/api/redoc",
    openapi_url="/api/openapi.json",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_list,
    allow_methods=["*"],
    allow_headers=["*"],
)


# ---------------------------------------------------------------- Erreurs
# Format commun : { "error": "message", "details": {...} } (attendu par le frontend).


@app.exception_handler(StarletteHTTPException)
async def http_error(_req: Request, exc: StarletteHTTPException):
    msg = exc.detail if isinstance(exc.detail, str) else "Erreur."
    if exc.status_code == 404 and msg == "Not Found":
        msg = "Route inconnue."
    return JSONResponse({"error": msg}, status_code=exc.status_code, headers=getattr(exc, "headers", None))


@app.exception_handler(RequestValidationError)
async def validation_error(_req: Request, exc: RequestValidationError):
    details = {}
    for e in exc.errors():
        loc = [str(x) for x in e["loc"] if x not in ("body", "query", "path")]
        details[".".join(loc) or "body"] = e["msg"]
    return JSONResponse({"error": "Données invalides.", "details": details}, status_code=422)


PG_ERRORS = {
    "23505": (409, "Cette valeur existe déjà (contrainte d’unicité)."),
    "23503": (409, "Référence invalide ou élément encore utilisé."),
    "23502": (400, "Champ obligatoire manquant."),
    "22P02": (400, "Format de valeur invalide."),
    "22001": (400, "Valeur trop longue."),
    "22007": (400, "Date invalide."),
    "22008": (400, "Date invalide."),
}


@app.exception_handler(DBAPIError)
async def db_error(_req: Request, exc: DBAPIError):
    code = getattr(exc.orig, "sqlstate", None)
    if code in PG_ERRORS:
        status, msg = PG_ERRORS[code]
        body = {"error": msg}
        diag = getattr(exc.orig, "diag", None)
        if not settings.is_prod and diag is not None and diag.message_detail:
            body["details"] = diag.message_detail
        return JSONResponse(body, status_code=status)
    log.exception("Erreur base de données", exc_info=exc)
    return JSONResponse({"error": "Erreur interne (base de données)."}, status_code=500)


# ---------------------------------------------------------------- Routes


@app.get("/api/health", tags=["Système"])
def health(db: Session = Depends(get_db)):
    row = db.execute(text("SELECT current_database() AS db, now() AS time")).one()
    return {"ok": True, "site_id": settings.site_id, "db": row.db, "time": row.time}


app.include_router(catalog.router)
app.include_router(forms.router)
app.include_router(auth.router)
app.include_router(admin.router)
