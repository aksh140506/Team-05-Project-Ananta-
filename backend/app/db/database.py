from sqlalchemy import create_engine
from sqlalchemy.orm import DeclarativeBase, sessionmaker

from app.core.config import get_settings

_SSL_REQUIRED_HOSTS = ("supabase.", ".render.com", "neon.tech")


class Base(DeclarativeBase):
    pass


def normalize_database_url(database_url: str) -> str:
    url = (database_url or "").strip()
    if url.startswith("postgres://"):
        url = "postgresql+psycopg2://" + url[len("postgres://"):]
    elif url.startswith("postgresql://"):
        url = "postgresql+psycopg2://" + url[len("postgresql://"):]
    return url


def build_engine(database_url: str, is_production: bool = False):
    normalized_url = normalize_database_url(database_url)
    lower = normalized_url.lower()
    is_sqlite = lower.startswith("sqlite")

    if is_production and (not normalized_url or is_sqlite):
        raise RuntimeError(
            "Production requires a PostgreSQL DATABASE_URL; refusing to fall back to SQLite."
        )

    if is_sqlite:
        return create_engine(
            normalized_url,
            connect_args={"check_same_thread": False},
            pool_pre_ping=False,
        )

    connect_args: dict = {"connect_timeout": 10}
    if "sslmode=" not in lower and any(host in lower for host in _SSL_REQUIRED_HOSTS):
        connect_args["sslmode"] = "require"

    return create_engine(
        normalized_url,
        connect_args=connect_args,
        pool_pre_ping=True,
        pool_size=5,
        max_overflow=5,
        pool_recycle=300,
        pool_timeout=30,
    )


_settings = get_settings()
engine = build_engine(_settings.database_url, is_production=_settings.is_production)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


def get_db():
    db = SessionLocal()
    try:
        yield db
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()
