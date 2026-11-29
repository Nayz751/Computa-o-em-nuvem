"""Cadastro, login e sessão (JWT)."""
from fastapi import APIRouter, status
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError

from app.errors import Duplicate, Unauthenticated
from app.models import User
from app.schemas import AuthResponse, ErrorResponse, LoginRequest, RegisterRequest, UserOut
from app.security import CurrentUser, DbSession, create_token, hash_password, verify_password

router = APIRouter(prefix="/auth", tags=["auth"])


def _auth_response(user: User) -> AuthResponse:
    return AuthResponse(token=create_token(user.id), user=UserOut.model_validate(user))


@router.post(
    "/register",
    status_code=status.HTTP_201_CREATED,
    responses={409: {"model": ErrorResponse}, 422: {"model": ErrorResponse}},
)
def register(body: RegisterRequest, session: DbSession) -> AuthResponse:
    email = body.email.lower()
    if session.scalar(select(User.id).where(func.lower(User.email) == email)):
        raise Duplicate("Já existe uma conta com este e-mail.")
    user = User(name=body.name, email=email, password_hash=hash_password(body.password), role=body.role)
    session.add(user)
    try:
        session.commit()
    except IntegrityError:  # dois cadastros simultâneos com o mesmo e-mail
        session.rollback()
        raise Duplicate("Já existe uma conta com este e-mail.")
    session.refresh(user)
    return _auth_response(user)


@router.post("/login", responses={401: {"model": ErrorResponse}, 422: {"model": ErrorResponse}})
def login(body: LoginRequest, session: DbSession) -> AuthResponse:
    user = session.scalar(select(User).where(func.lower(User.email) == body.email.lower()))
    if user is None or not verify_password(body.password, user.password_hash):
        raise Unauthenticated("E-mail ou senha incorretos.")
    return _auth_response(user)


@router.get("/me", responses={401: {"model": ErrorResponse}})
def me(user: CurrentUser) -> UserOut:
    """Usuário dono do token; o front chama ao abrir para restaurar a sessão."""
    return UserOut.model_validate(user)
