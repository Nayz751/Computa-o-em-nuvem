"""Converte modelos do banco nas respostas da API, aplicando as regras de quem vê o quê."""
from app.models import Photo, User
from app.schemas import EventOut, PhotoOut, UserSummary
from app.storage import photo_image_url


def photo_out(photo: Photo, viewer: User | None) -> PhotoOut:
    is_owner = viewer is not None and viewer.id == photo.owner_id
    return PhotoOut(
        id=photo.id,
        title=photo.title,
        price=float(photo.price),
        status=photo.status,
        error_message=photo.error_message if is_owner else None,
        image_url=photo_image_url(photo, viewer),
        is_owner=is_owner,
        photographer=UserSummary.model_validate(photo.owner),
        event=EventOut.model_validate(photo.event),
        created_at=photo.created_at,
    )
