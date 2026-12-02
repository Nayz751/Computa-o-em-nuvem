from app.export_openapi import CONTRACT, render


def test_openapi_json_esta_atualizado():
    """Se falhar: rode `python -m app.export_openapi` e faça commit do openapi.json junto com a mudança."""
    assert CONTRACT.read_text(encoding="utf-8") == render()
