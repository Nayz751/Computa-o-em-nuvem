"""Fotos: publicação (URL de upload), mural e detalhe."""
import logging
import uuid

from fastapi import APIRouter, Query, Response, status
from sqlalchemy import false, func, or_, select
from sqlalchemy.exc import IntegrityError

from app import storage
from app.errors import Forbidden, NotFound, StorageUnavailable, ValidationFailed
from app.models import Event, Photo, PhotoStatus, User
from app.presenters import photo_out
from app.schemas import (
    CreatePhotosRequest,
    CreatePhotosResponse,
    ErrorResponse,
    EventOut,
    PhotoOut,
    PhotoUpload,
    UpdatePhotoRequest,
)
from app.security import CurrentUser, DbSession, OptionalUser, Photographer

log = logging.getLogger("tracemark.photos")
router = APIRouter(prefix="/photos", tags=["photos"])


def _split_filename(filename: str) -> tuple[str, str]:
    """'Largada 01.JPG' -> ('Largada 01', 'jpg'), validando a extensão (primeira barreira; a Lambda é a segunda)."""
    stem, dot, extension = filename.rpartition(".")
    extension = extension.lower()
    if not dot or not stem or extension not in storage.ALLOWED_EXTENSIONS:
        raise ValidationFailed(f'"{filename}": formato inválido. Use JPG, JPEG ou PNG.')
    return stem, extension


def _find_or_create_event(session: DbSession, owner: User, body: CreatePhotosRequest) -> Event:
    query = select(Event).where(
        Event.created_by == owner.id, func.lower(Event.name) == body.event_name.lower(), Event.date == body.date
    )
    event = session.scalar(query)
    if event is None:
        event = Event(name=body.event_name, city=body.city, date=body.date, created_by=owner.id)
        session.add(event)
        try:
            session.flush()
        except IntegrityError:  # outro envio criou o mesmo evento ao mesmo tempo
            session.rollback()
            event = session.scalar(query)
    return event


@router.post(
    "",
    status_code=status.HTTP_201_CREATED,
    responses={401: {"model": ErrorResponse}, 403: {"model": ErrorResponse}, 422: {"model": ErrorResponse}},
)
def create_photos(body: CreatePhotosRequest, owner: Photographer, session: DbSession) -> CreatePhotosResponse:
    """Registra as fotos como PENDENTE e devolve uma URL de upload para cada uma.

    O navegador envia cada arquivo direto ao S3 (PUT em `uploadUrl`); a partir daí o pipeline é assíncrono:
    S3 → Lambda → SQS → worker ECS, que muda o status para PUBLICAVEL ou ERRO.
    """
    too_big = [f.filename for f in body.files if f.size > storage.MAX_FILE_BYTES]
    if too_big:
        raise ValidationFailed(f"Arquivos acima de 10 MB: {', '.join(too_big)}.")
    parsed = [(_split_filename(f.filename), f.content_type) for f in body.files]
    event = _find_or_create_event(session, owner, body)

    photos: list[tuple[Photo, str]] = []
    for (stem, extension), content_type in parsed:
        photo_id = uuid.uuid4()
        photo = Photo(
            id=photo_id,
            owner_id=owner.id,
            event_id=event.id,
            title=stem,
            price=body.price,
            original_key=storage.original_key(str(photo_id), extension),
            status=PhotoStatus.PENDENTE,
        )
        session.add(photo)
        photos.append((photo, content_type))
    session.commit()

    uploads = []
    for photo, content_type in photos:
        session.refresh(photo)
        uploads.append(
            PhotoUpload(
                photo=photo_out(photo, owner),
                upload_url=storage.upload_url(photo.original_key, content_type),
                content_type=content_type,
            )
        )
    return CreatePhotosResponse(event=EventOut.model_validate(event), uploads=uploads)


@router.get("")
def list_photos(
    session: DbSession,
    viewer: OptionalUser,
    event_id: uuid.UUID | None = Query(default=None, alias="eventId"),
    q: str | None = Query(default=None, max_length=100, description="Busca no título, evento, cidade ou fotógrafo."),
    mine: bool = Query(default=False, description="Só as fotos do usuário logado (área do fotógrafo)."),
    limit: int = Query(default=60, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
) -> list[PhotoOut]:
    """Mural, do mais recente para o mais antigo.

    Visitantes e outros usuários veem só fotos PUBLICAVEL; o dono vê também as suas PENDENTE e ERRO.
    """
    query = select(Photo).join(Photo.event).join(Photo.owner)
    if viewer is None:
        query = query.where(Photo.status == PhotoStatus.PUBLICAVEL)
    else:
        query = query.where(or_(Photo.status == PhotoStatus.PUBLICAVEL, Photo.owner_id == viewer.id))
    if mine:
        query = query.where(Photo.owner_id == viewer.id) if viewer else query.where(false())
    if event_id:
        query = query.where(Photo.event_id == event_id)
    if q and q.strip():
        term = f"%{q.strip()}%"
        query = query.where(
            or_(Photo.title.ilike(term), Event.name.ilike(term), Event.city.ilike(term), User.name.ilike(term))
        )
    query = query.order_by(Photo.created_at.desc(), Photo.id).limit(limit).offset(offset)
    return [photo_out(p, viewer) for p in session.scalars(query).unique()]


def get_visible_photo(session: DbSession, photo_id: uuid.UUID, viewer: User | None) -> Photo:
    """Foto que `viewer` pode ver; senão 404 (não revela que a foto existe)."""
    photo = session.get(Photo, photo_id)
    is_owner = viewer is not None and photo is not None and photo.owner_id == viewer.id
    if photo is None or (photo.status != PhotoStatus.PUBLICAVEL and not is_owner):
        raise NotFound("Fotografia não encontrada.")
    return photo


@router.get("/{photo_id}", responses={404: {"model": ErrorResponse}})
def get_photo(photo_id: uuid.UUID, session: DbSession, viewer: OptionalUser) -> PhotoOut:
    return photo_out(get_visible_photo(session, photo_id, viewer), viewer)


@router.patch(
    "/{photo_id}",
    responses={
        401: {"model": ErrorResponse}, 403: {"model": ErrorResponse},
        404: {"model": ErrorResponse}, 422: {"model": ErrorResponse},
    },
)
def update_photo(photo_id: uuid.UUID, body: UpdatePhotoRequest, session: DbSession, user: CurrentUser) -> PhotoOut:
    """Corrige título e/ou preço de uma foto do próprio fotógrafo, em qualquer status."""
    photo = get_visible_photo(session, photo_id, user)
    if photo.owner_id != user.id:
        raise Forbidden("Você só pode editar as suas próprias fotos.")
    sent = body.model_fields_set
    if not sent:
        raise ValidationFailed("Informe ao menos um campo para atualizar.")
    if "title" in sent:
        if body.title is None:
            raise ValidationFailed("O título não pode ficar vazio.")
        photo.title = body.title
    if "price" in sent:
        if body.price is None:
            raise ValidationFailed("Informe o preço.")
        photo.price = body.price
    session.commit()
    session.refresh(photo)
    return photo_out(photo, user)


@router.delete(
    "/{photo_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    response_class=Response,
    responses={
        401: {"model": ErrorResponse}, 403: {"model": ErrorResponse},
        404: {"model": ErrorResponse}, 502: {"model": ErrorResponse},
    },
)
def delete_photo(photo_id: uuid.UUID, session: DbSession, user: CurrentUser) -> Response:
    """Apaga uma foto do próprio fotógrafo: registro no RDS, comentários e os dois arquivos no S3.

    O registro é apagado primeiro, sem commit; só depois de o S3 confirmar os arquivos o commit é feito.
    Se o S3 falhar, o banco volta atrás e nada fica pela metade.
    """
    photo = get_visible_photo(session, photo_id, user)
    if photo.owner_id != user.id:
        raise Forbidden("Você só pode apagar as suas próprias fotos.")
    session.delete(photo)
    session.flush()
    try:
        storage.delete_photo_files(photo)
    except Exception as err:
        session.rollback()
        log.warning("falha ao apagar arquivos da foto %s: %s", photo_id, err)
        raise StorageUnavailable("Não foi possível apagar a foto agora. Tente novamente.")
    session.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
