"""Perfil do usuário logado."""
from fastapi import APIRouter

from app.errors import ValidationFailed
from app.schemas import ErrorResponse, UpdateProfileRequest, UserOut
from app.security import CurrentUser, DbSession

router = APIRouter(prefix="/users", tags=["users"])


@router.patch("/me", responses={401: {"model": ErrorResponse}, 422: {"model": ErrorResponse}})
def update_me(body: UpdateProfileRequest, user: CurrentUser, session: DbSession) -> UserOut:
    """Atualiza nome e/ou bio. E-mail e perfil (FOTOGRAFO/USUARIO) não mudam por aqui."""
    sent = body.model_fields_set
    if not sent:
        raise ValidationFailed("Informe ao menos um campo para atualizar.")
    if "name" in sent:
        if body.name is None:
            raise ValidationFailed("O nome não pode ficar vazio.")
        user.name = body.name
    if "bio" in sent:
        user.bio = body.bio or None  # "" ou null apagam a bio
    session.add(user)
    session.commit()
    session.refresh(user)
    return UserOut.model_validate(user)
