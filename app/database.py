from typing import Generator
from sqlalchemy import create_engine
from sqlalchemy.orm import declarative_base, sessionmaker, Session
from app.config import USE_SQLITE, DATABASE_URL

# Adjust connection pool settings depending on SQLite vs PostgreSQL
if USE_SQLITE:
    # SQLite needs check_same_thread=False for async/multithreaded FastAPI requests
    connect_args = {"check_same_thread": False}
    engine = create_engine(DATABASE_URL, connect_args=connect_args)
else:
    engine = create_engine(
        DATABASE_URL,
        pool_size=10,
        max_overflow=20,
        pool_recycle=1800,
        pool_pre_ping=True
    )

SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
Base = declarative_base()

def get_db() -> Generator[Session, None, None]:
    """FastAPI dependency to provide database session per request."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
