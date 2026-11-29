import uuid

import pytest
from starlette.websockets import WebSocketDisconnect

from app.routers import realtime
from tests.conftest import worker_sets_status


def _wait_listener():
    assert realtime.listener_ready.wait(timeout=10), "listener do banco não subiu"


def test_publicacao_chega_a_todos_pelo_websocket(client, api):
    """Fluxo real: UPDATE no banco (como o worker faz) → trigger pg_notify → LISTEN da API → WebSocket."""
    _wait_listener()
    fotografo = api.register("FOTOGRAFO")
    photo_id = api.publish(fotografo)["uploads"][0]["photo"]["id"]

    with client.websocket_connect("/ws") as visitante, \
         client.websocket_connect(f"/ws?token={fotografo['token']}") as dono:
        worker_sets_status(photo_id, "PUBLICAVEL")
        expected = {
            "type": "photo.published",
            "data": {"photoId": photo_id, "ownerId": fotografo["user"]["id"], "status": "PUBLICAVEL"},
        }
        assert visitante.receive_json() == expected
        assert dono.receive_json() == expected


def test_erro_chega_ao_dono(client, api):
    _wait_listener()
    fotografo = api.register("FOTOGRAFO")
    photo_id = api.publish(fotografo)["uploads"][0]["photo"]["id"]

    with client.websocket_connect(f"/ws?token={fotografo['token']}") as dono:
        worker_sets_status(photo_id, "ERRO", error="falha")
        msg = dono.receive_json()
        assert msg["type"] == "photo.error"
        assert msg["data"]["photoId"] == photo_id


def test_erro_e_enviado_so_ao_dono():
    owner = uuid.uuid4()
    message, target = realtime.build_message({"id": "p1", "ownerId": str(owner), "status": "ERRO"})
    assert message["type"] == "photo.error"
    assert target == owner
    _, target = realtime.build_message({"id": "p1", "ownerId": str(owner), "status": "PUBLICAVEL"})
    assert target is None  # todos
    assert realtime.build_message({"id": "p1", "ownerId": str(owner), "status": "PENDENTE"}) is None


def test_token_invalido_e_recusado(client):
    with pytest.raises(WebSocketDisconnect):
        with client.websocket_connect("/ws?token=invalido") as ws:
            ws.receive_json()
