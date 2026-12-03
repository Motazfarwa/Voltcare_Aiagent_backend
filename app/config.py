import logging
from functools import cached_property

from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy.engine import URL

log = logging.getLogger("voltcare")


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    # PostgreSQL
    database_url: str | None = None
    pghost: str = "localhost"
    pgport: int = 5432
    pgdatabase: str = "voltcare"
    pguser: str = "postgres"
    pgpassword: str = ""

    # API
    cors_origins: str = "http://localhost:5173,http://localhost:4173"
    jwt_secret: str = ""
    jwt_expires_minutes: int = 720
    environment: str = "development"

    # Multi-site
    site_id: str = "hybride-center"
    site: str = "voltcare"

    # Restauration
    dump_file: str = "C:/Users/oasis/Music/volteo.sql"
    pg_bin: str = "C:/Program Files/PostgreSQL/18/bin"

    @cached_property
    def sqlalchemy_url(self) -> URL | str:
        if self.database_url:
            return self.database_url
        # URL.create échappe correctement les caractères spéciaux du mot de passe.
        return URL.create(
            "postgresql+psycopg",
            username=self.pguser,
            password=self.pgpassword or None,
            host=self.pghost,
            port=self.pgport,
            database=self.pgdatabase,
        )

    @property
    def cors_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]

    @property
    def is_prod(self) -> bool:
        return self.environment == "production"


settings = Settings()

if not settings.jwt_secret:
    if settings.is_prod:
        raise RuntimeError("JWT_SECRET est obligatoire en production.")
    settings.jwt_secret = "dev-only-insecure-secret"
    log.warning("JWT_SECRET absent : secret de développement utilisé (ne pas déployer ainsi).")
