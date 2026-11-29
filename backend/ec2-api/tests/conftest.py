"""Fixtures dos testes.

Precisa de um PostgreSQL (o schema é recriado a partir de backend/rds/schema.sql a cada execução):
    docker run -d --name tracemark-test-db -e POSTGRES_PASSWORD=postgres -p 55432:5432 postgres:16-alpine
    TEST_DATABASE_URL=postgresql+psycopg://postgres:postgres@localhost:55432/tracemark_test pytest
O S3 não é chamado: o boto3 gera a URL pré-assinada localmente, com credenciais falsas.
"""
import os
from pathlib import Path

import psycopg
import pytest

TEST_DB = os.environ.get("TEST_DATABASE_URL", "postgresql+psycopg://postgres:postgres@localhost:55432/tracemark_test")
SCHEMA = Path(__file__).resolve().parents[2] / "rds" / "schema.sql"

os.environ.update(
    DATABASE_URL=TEST_DB,
    JWT_SECRET="segredo-de-teste-com-pelo-menos-32-caracteres",
    S3_BUCKET="tracemark-teste",
    AWS_REGION="us-east-2",
    AWS_ACCESS_KEY_ID="AKIATESTE",
    AWS_SECRET_ACCESS_KEY="segredo-falso",
)


def _prepare_database() -> None:
    dsn = TEST_DB.replace("+psycopg", "")
    base, _, db_name = dsn.rpartition("/")
    with psycopg.connect(f"{base}/postgres", autocommit=True) as admin:
        if not admin.execute("SELECT 1 FROM pg_database WHERE datname = %s", (db_name,)).fetchone():
            admin.execute(f'CREATE DATABASE "{db_name}"')
    with psycopg.connect(dsn, autocommit=True) as conn:
        conn.execute("DROP SCHEMA public CASCADE; CREATE SCHEMA public;")
        conn.execute(SCHEMA.read_text())


_prepare_database()

from fastapi.testclient import TestClient  # noqa: E402  (depois das variáveis de ambiente)
from sqlalchemy import text  # noqa: E402

from app.db import engine  # noqa: E402
from app.main import app  # noqa: E402


@pytest.fixture(autouse=True)
def clean_tables():
    yield
    with engine.begin() as conn:
        conn.execute(text("TRUNCATE comments, photos, events, users CASCADE"))


@pytest.fixture
def client():
    with TestClient(app) as c:  # "with" roda o lifespan (listener do tempo real)
        yield c


class Api:
    """Atalhos para os testes ficarem legíveis."""

    def __init__(self, client: TestClient):
        self.client = client
        self._n = 0

    def register(self, role: str = "USUARIO", name: str = "Ana Corredora") -> dict:
        self._n += 1
        res = self.client.post(
            "/auth/register",
            json={"name": name, "email": f"pessoa{self._n}@teste.com", "password": "senha123", "role": role},
        )
        assert res.status_code == 201, res.text
        body = res.json()
        body["headers"] = {"Authorization": f"Bearer {body['token']}"}
        return body

    def publish(self, photographer: dict, files=("largada.jpg",), event_name="Corrida da Ponte", **extra) -> dict:
        payload = {
            "eventName": event_name,
            "city": "Fortaleza",
            "date": "2026-11-15",
            "price": 19.9,
            "files": [{"filename": f, "contentType": "image/jpeg", "size": 2_000_000} for f in files],
            **extra,
        }
        res = self.client.post("/photos", json=payload, headers=photographer["headers"])
        assert res.status_code == 201, res.text
        return res.json()


@pytest.fixture
def api(client) -> Api:
    return Api(client)


def worker_sets_status(photo_id: str, status: str, error: str | None = None) -> None:
    """Simula o worker do ECS: só faz UPDATE no banco, como o worker real."""
    watermarked = f"watermarked/{photo_id}.jpg" if status == "PUBLICAVEL" else None
    with engine.begin() as conn:
        conn.execute(
            text(
                "UPDATE photos SET status = CAST(:s AS photo_status), "
                "watermarked_key = COALESCE(:w, watermarked_key), error_message = :e WHERE id = CAST(:id AS uuid)"
            ),
            {"s": status, "w": watermarked, "e": error, "id": photo_id},
        )
