"""Conexión SQLAlchemy. Postgres en producción, SQLite para F0 local/tests."""
from sqlalchemy import create_engine, text
from sqlalchemy.orm import sessionmaker, DeclarativeBase

from .config import settings

_connect_args = {}
if settings.database_url.startswith("sqlite"):
    _connect_args = {"check_same_thread": False}

engine = create_engine(
    settings.database_url,
    connect_args=_connect_args,
    pool_pre_ping=True,
)

SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


class Base(DeclarativeBase):
    pass


def init_db() -> None:
    """Crea el esquema si no existe (dev/tests). Migra columnas faltantes en SQLite de forma defensiva."""
    from . import models  # noqa: F401 — registra tablas
    Base.metadata.create_all(engine)

    # Migración defensiva en SQLite local para evitar OperationalError por columnas nuevas
    if settings.database_url.startswith("sqlite"):
        try:
            with engine.connect() as conn:
                res = conn.execute(text("PRAGMA table_info(leads)")).fetchall()
                cols = {r[1] for r in res}
                if cols and "telefono_normalizado" not in cols:
                    conn.execute(text("ALTER TABLE leads ADD COLUMN telefono_normalizado VARCHAR(20) DEFAULT ''"))
                    conn.commit()
                if cols and "actualizado_en" not in cols:
                    conn.execute(text("ALTER TABLE leads ADD COLUMN actualizado_en TIMESTAMP"))
                    conn.commit()
        except Exception:
            pass


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
