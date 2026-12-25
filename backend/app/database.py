import logging

from sqlalchemy import create_engine
from sqlalchemy.orm import declarative_base, sessionmaker
from pydantic_settings import BaseSettings, SettingsConfigDict

logger = logging.getLogger(__name__)

DEFAULT_SECRET = "change-me-in-production"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    environment: str = "development"  # set ENVIRONMENT=production in prod
    database_url: str = "sqlite:///./skytraq.db"
    secret_key: str = DEFAULT_SECRET
    algorithm: str = "HS256"
    access_token_expire_minutes: int = 60 * 24  # 24 hours
    # Comma-separated list of allowed CORS origins
    cors_origins: str = "http://localhost:5173,http://localhost:80"
    # Upload limits (protects the server from huge / malicious files)
    max_upload_mb: int = 50

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]


settings = Settings()

_weak_secret = settings.secret_key in (DEFAULT_SECRET, "dev-secret-key-change-in-prod") or len(
    settings.secret_key
) < 16
if _weak_secret:
    if settings.environment.lower() == "production":
        raise RuntimeError("SECRET_KEY is missing or insecure. Set a long random SECRET_KEY in production.")
    logger.warning("Using a weak/default SECRET_KEY – fine for development, never for production.")

engine = create_engine(
    settings.database_url,
    connect_args={"check_same_thread": False}  # SQLite only
    if "sqlite" in settings.database_url
    else {},
)

SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
Base = declarative_base()


def get_db():
    """FastAPI dependency – yields a DB session then closes it."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
