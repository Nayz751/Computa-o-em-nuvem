"""Eventos (corridas): as pastas da área do fotógrafo."""
from fastapi import APIRouter
from sqlalchemy import func, select

from app.models import Event, Photo, PhotoStatus
from app.schemas import ErrorResponse, EventSummary
from app.security import DbSession, Photographer

router = APIRouter(prefix="/events", tags=["events"])


def _count(status: PhotoStatus):
    return func.count(Photo.id).filter(Photo.status == status)


@router.get("/mine", responses={401: {"model": ErrorResponse}, 403: {"model": ErrorResponse}})
def my_events(owner: Photographer, session: DbSession) -> list[EventSummary]:
    """Eventos do fotógrafo logado, do mais recente para o mais antigo, com a contagem de fotos por status."""
    query = (
        select(
            Event,
            func.count(Photo.id).label("total"),
            _count(PhotoStatus.PENDENTE).label("pending"),
            _count(PhotoStatus.PUBLICAVEL).label("publishable"),
            _count(PhotoStatus.ERRO).label("error"),
        )
        .outerjoin(Photo, Photo.event_id == Event.id)
        .where(Event.created_by == owner.id)
        .group_by(Event.id)
        .order_by(Event.date.desc(), Event.name)
    )
    return [
        EventSummary(
            id=event.id,
            name=event.name,
            city=event.city,
            date=event.date,
            photo_count=total,
            pending_count=pending,
            publishable_count=publishable,
            error_count=error,
        )
        for event, total, pending, publishable, error in session.execute(query)
    ]
