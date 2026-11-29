"""Comentários de uma foto."""
import uuid

from fastapi import APIRouter, status
from sqlalchemy import select

from app.models import Comment
from app.routers.photos import get_visible_photo
from app.schemas import CommentOut, CreateCommentRequest, ErrorResponse
from app.security import CurrentUser, DbSession, OptionalUser

router = APIRouter(prefix="/photos/{photo_id}/comments", tags=["comments"])


@router.get("", responses={404: {"model": ErrorResponse}})
def list_comments(photo_id: uuid.UUID, session: DbSession, viewer: OptionalUser) -> list[CommentOut]:
    """Comentários da foto, do mais antigo para o mais recente."""
    get_visible_photo(session, photo_id, viewer)
    query = select(Comment).where(Comment.photo_id == photo_id).order_by(Comment.created_at, Comment.id)
    return [CommentOut.model_validate(c) for c in session.scalars(query)]


@router.post(
    "",
    status_code=status.HTTP_201_CREATED,
    responses={401: {"model": ErrorResponse}, 404: {"model": ErrorResponse}, 422: {"model": ErrorResponse}},
)
def create_comment(photo_id: uuid.UUID, body: CreateCommentRequest, session: DbSession, user: CurrentUser) -> CommentOut:
    get_visible_photo(session, photo_id, user)
    comment = Comment(photo_id=photo_id, user_id=user.id, body=body.body)
    session.add(comment)
    session.commit()
    session.refresh(comment)
    return CommentOut.model_validate(comment)
