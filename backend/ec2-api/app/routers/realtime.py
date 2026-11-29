"""Mural em tempo real.

O worker (ECS) não conhece a API: ele só faz UPDATE do status no RDS. Um trigger no banco
(backend/rds/schema.sql) chama pg_notify('photo_status', ...), esta API escuta com LISTEN e repassa
o aviso pelos WebSockets abertos:

- photo.published → para todos (atualiza o mural e serve de notificação de publicação ao fotógrafo);
- photo.error     → só para o dono da foto;
- photo.deleted   → para todos (o fotógrafo apagou a foto: tirar do mural).

Mensagem enviada: {"type": "photo.published" | "photo.error", "data": {"photoId", "ownerId", "status"}}
              ou  {"type": "photo.deleted", "data": {"photoId", "ownerId"}}
"""
import asyncio
import json
import logging
import threading
import uuid

import psycopg
from fastapi import APIRouter, WebSocket, WebSocketDisconnect, status

from app.config import settings
from app.errors import Unauthenticated
from app.security import decode_token

log = logging.getLogger("tracemark.realtime")
router = APIRouter(tags=["realtime"])

# conexão aberta -> id do usuário (None = visitante). Fica em memória: por isso o uvicorn roda com 1 worker.
connections: dict[WebSocket, uuid.UUID | None] = {}
# sinaliza que o LISTEN está ativo (usado pelos testes e pelo log)
listener_ready = threading.Event()


@router.websocket("/ws")
async def ws_endpoint(ws: WebSocket, token: str | None = None):
    """`ws://HOST/ws?token=<JWT>`. Sem token, recebe só os eventos públicos (photo.published)."""
    user_id = None
    if token:
        try:
            user_id = decode_token(token)
        except Unauthenticated:
            await ws.close(code=status.WS_1008_POLICY_VIOLATION)
            return
    await ws.accept()
    connections[ws] = user_id
    try:
        while True:
            await ws.receive_text()  # mantém a conexão aberta; o cliente pode mandar "ping"
    except WebSocketDisconnect:
        pass
    finally:
        connections.pop(ws, None)


def build_message(payload: dict) -> tuple[dict, uuid.UUID | None] | None:
    """Converte o aviso do banco na mensagem do WebSocket. Devolve (mensagem, destinatário ou None=todos)."""
    owner_id = uuid.UUID(payload["ownerId"])
    if payload.get("deleted"):
        return {"type": "photo.deleted", "data": {"photoId": payload["id"], "ownerId": payload["ownerId"]}}, None
    data = {"photoId": payload["id"], "ownerId": payload["ownerId"], "status": payload["status"]}
    if payload["status"] == "PUBLICAVEL":
        return {"type": "photo.published", "data": data}, None
    if payload["status"] == "ERRO":
        return {"type": "photo.error", "data": data}, owner_id
    return None


async def broadcast(message: dict, only_user: uuid.UUID | None) -> None:
    for ws, user_id in list(connections.items()):
        if only_user is not None and user_id != only_user:
            continue
        try:
            await ws.send_json(message)
        except Exception:  # conexão caiu sem avisar
            connections.pop(ws, None)


async def listen_photo_status() -> None:
    """Fica escutando o canal photo_status; reconecta sozinho se o banco cair."""
    dsn = settings.database_url.replace("+psycopg", "")
    while True:
        try:
            async with await psycopg.AsyncConnection.connect(dsn, autocommit=True) as conn:
                await conn.execute("LISTEN photo_status")
                listener_ready.set()
                log.info("escutando photo_status")
                async for note in conn.notifies():
                    try:
                        built = build_message(json.loads(note.payload))
                    except (ValueError, KeyError) as err:
                        log.warning("aviso inválido do banco: %s (%s)", note.payload, err)
                        continue
                    if built:
                        await broadcast(*built)
        except asyncio.CancelledError:
            listener_ready.clear()
            raise
        except Exception as err:
            listener_ready.clear()
            log.warning("listener do banco caiu (%s); reconectando em 5 s", err)
            await asyncio.sleep(5)
