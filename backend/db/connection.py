import os
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from dotenv import load_dotenv
from db.models import Base

load_dotenv()


def _get_engine():
    url = os.getenv("DATABASE_URL", "")
    # SQLAlchemy needs postgresql+psycopg2://
    url = url.replace("postgresql://", "postgresql+psycopg2://")
    return create_engine(url, pool_pre_ping=True, pool_size=5)


engine = _get_engine()
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


def init_db():
    """Create all tables. Safe to call multiple times."""
    Base.metadata.create_all(bind=engine)
    print("✓ DB tables ready")


def get_db():
    """FastAPI dependency — yields a session, closes after request."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
