"""Gera openapi.json — o contrato entre backend e frontend.

    python -m app.export_openapi

Rode sempre que mudar uma rota ou schema; o teste tests/test_contract.py falha se o arquivo estiver desatualizado.
O front gera os tipos TypeScript a partir dele (openapi-typescript).
"""
import json
import os
from pathlib import Path

CONTRACT = Path(__file__).resolve().parents[1] / "openapi.json"


def render() -> str:
    # gerar o contrato não precisa de banco nem de AWS: valores fictícios bastam (nada é conectado no import)
    os.environ.setdefault("DATABASE_URL", "postgresql+psycopg://contrato@localhost/contrato")
    os.environ.setdefault("JWT_SECRET", "x" * 32)
    os.environ.setdefault("S3_BUCKET", "contrato")
    from app.main import app

    return json.dumps(app.openapi(), indent=2, ensure_ascii=False) + "\n"


if __name__ == "__main__":
    CONTRACT.write_text(render(), encoding="utf-8")
    print(f"contrato atualizado: {CONTRACT}")
