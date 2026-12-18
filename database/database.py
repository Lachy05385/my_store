import os
import platform
from pathlib import Path
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker, declarative_base

# ─────────────────────────────────────────────
# Detección de entorno
# ─────────────────────────────────────────────
IS_WINDOWS = platform.system() == "Windows"
IS_RENDER = os.getenv("IS_RENDER", "false").lower() == "true"

# En Windows siempre forzamos SQLite local, aunque IS_RENDER esté en true
USE_TURSO = IS_RENDER and not IS_WINDOWS

if USE_TURSO:
    # ─────────────────────────────────────────
    # Entorno Render (Linux): conectar a Turso
    # ─────────────────────────────────────────
    TURSO_DATABASE_URL = os.getenv("TURSO_DATABASE_URL")
    TURSO_AUTH_TOKEN = os.getenv("TURSO_AUTH_TOKEN")

    if not TURSO_DATABASE_URL or not TURSO_AUTH_TOKEN:
        raise ValueError(
            "❌ En Render debes configurar TURSO_DATABASE_URL y TURSO_AUTH_TOKEN"
        )

    # Formato oficial de Turso para SQLAlchemy
    # TURSO_DATABASE_URL debe incluir el prefijo libsql://
    engine = create_engine(
        f"sqlite+{TURSO_DATABASE_URL}?secure=true",
        connect_args={
            "auth_token": TURSO_AUTH_TOKEN,
            "check_same_thread": False,
        },
    )
    print("✅ Conectado a Turso (entorno Render/Linux)")

else:
    # ─────────────────────────────────────────
    # Entorno local (Windows): SQLite
    # ─────────────────────────────────────────
    DATA_DIR = Path(__file__).resolve().parent.parent / "data"
    DATA_DIR.mkdir(exist_ok=True)

    SQLITE_DATABASE_URL = f"sqlite:///{DATA_DIR}/bancaria.db"
    engine = create_engine(
        SQLITE_DATABASE_URL,
        connect_args={"check_same_thread": False},
    )
    print(f"✅ Usando SQLite local ({DATA_DIR / 'bancaria.db'})")

# ─────────────────────────────────────────────
# Sesión y Base
# ─────────────────────────────────────────────
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
Base = declarative_base()


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def create_tables():
    from app import models  # ajusta según tu estructura real
    Base.metadata.create_all(bind=engine)
    print("✅ Tablas creadas correctamente")