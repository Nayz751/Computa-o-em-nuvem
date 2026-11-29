"""TraceMark — API principal (roda na Amazon EC2).

Subir: uvicorn app.main:app --host 0.0.0.0 --port 8000   (um único worker: os WebSockets ficam em memória)
Documentação interativa: http://HOST:8000/docs
"""
import asyncio
import contextlib
import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import text

from app.config import settings
from app.errors import register_error_handlers
from app.routers import auth, comments, events, photos, realtime, users
from app.schemas import HealthResponse
from app.security import DbSession

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")


@asynccontextmanager
async def lifespan(_: FastAPI):
    listener = asyncio.create_task(realtime.listen_photo_status()) if settings.realtime_enabled else None
    yield
    if listener:
        listener.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await listener


app = FastAPI(
    title="TraceMark API",
    version="1.0.0",
    description="API principal do TraceMark: autenticação, publicação de fotos, mural, comentários e tempo real.",
    lifespan=lifespan,
)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_methods=["*"],
    allow_headers=["*"],
)
register_error_handlers(app)

app.include_router(auth.router)
app.include_router(users.router)
app.include_router(photos.router)
app.include_router(comments.router)
app.include_router(events.router)
app.include_router(realtime.router)


@app.get("/health", tags=["health"])
def health(session: DbSession) -> HealthResponse:
    """Verifica se a API está no ar e conectada ao RDS."""
    session.execute(text("SELECT 1"))
    return HealthResponse(status="ok")
