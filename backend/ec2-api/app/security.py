"""Senhas (bcrypt), tokens JWT e as dependências de autenticação das rotas."""
import uuid
from datetime import datetime, timedelta, timezone
from typing import Annotated

import bcrypt
import jwt
from fastapi import Depends
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.config import settings
from app.db import get_session
from app.errors import Forbidden, Unauthenticated
from app.models import User, UserRole

ALGORITHM = "HS256"


def _bytes(password: str) -> bytes:
    # o bcrypt só considera os primeiros 72 bytes (e o bcrypt 5 recusa senhas maiores)
    return password.encode()[:72]


def hash_password(password: str) -> str:
    return bcrypt.hashpw(_bytes(password), bcrypt.gensalt()).decode()


def verify_password(password: str, password_hash: str) -> bool:
    return bcrypt.checkpw(_bytes(password), password_hash.encode())


def create_token(user_id: uuid.UUID) -> str:
    now = datetime.now(timezone.utc)
    payload = {"sub": str(user_id), "iat": now, "exp": now + timedelta(hours=settings.jwt_expires_hours)}
    return jwt.encode(payload, settings.jwt_secret, algorithm=ALGORITHM)


def decode_token(token: str) -> uuid.UUID:
    """Devolve o id do usuário do token ou levanta Unauthenticated."""
    try:
        payload = jwt.decode(token, settings.jwt_secret, algorithms=[ALGORITHM])
        return uuid.UUID(payload["sub"])
    except (jwt.PyJWTError, KeyError, ValueError):
        raise Unauthenticated("Sessão inválida ou expirada. Entre novamente.")


# auto_error=False: a ausência do header é tratada por nós (rotas públicas aceitam visitante)
_bearer = HTTPBearer(auto_error=False)
Credentials = Annotated[HTTPAuthorizationCredentials | None, Depends(_bearer)]
DbSession = Annotated[Session, Depends(get_session)]


def optional_user(credentials: Credentials, session: DbSession) -> User | None:
    """Usuário logado, ou None para visitante. Token presente mas inválido → 401."""
    if credentials is None:
        return None
    user = session.get(User, decode_token(credentials.credentials))
    if user is None:
        raise Unauthenticated("Sessão inválida. Entre novamente.")
    return user


def current_user(user: Annotated[User | None, Depends(optional_user)]) -> User:
    if user is None:
        raise Unauthenticated("Entre na sua conta para continuar.")
    return user


def photographer(user: Annotated[User, Depends(current_user)]) -> User:
    if user.role != UserRole.FOTOGRAFO:
        raise Forbidden("Apenas fotógrafos podem fazer isso.")
    return user


OptionalUser = Annotated[User | None, Depends(optional_user)]
CurrentUser = Annotated[User, Depends(current_user)]
Photographer = Annotated[User, Depends(photographer)]
