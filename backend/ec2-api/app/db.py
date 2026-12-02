"""Conexão com o PostgreSQL (Amazon RDS) via SQLAlchemy 2 + psycopg 3.

O schema do banco é definido em backend/rds/schema.sql; os modelos em models.py apenas o espelham.
"""
from collections.abc import Iterator

from sqlalchemy import create_engine
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from app.config import settings

# pool_pre_ping: descarta conexões que o RDS fechou (ex.: após a instância ficar parada)
engine = create_engine(settings.database_url, pool_pre_ping=True, pool_size=5, max_overflow=5)
SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


class Base(DeclarativeBase):
    pass


def get_session() -> Iterator[Session]:
    """Dependência do FastAPI: uma sessão por requisição."""
    with SessionLocal() as session:
        yield session
