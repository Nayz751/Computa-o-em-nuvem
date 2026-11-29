"""Contrato da API: tudo o que entra e sai em JSON.

Convenções (ver CONTRACT.md):
- campos em camelCase no JSON (snake_case no Python);
- enums com os mesmos valores do banco: FOTOGRAFO/USUARIO e PENDENTE/PUBLICAVEL/ERRO;
- datas-hora em ISO 8601 com fuso; datas de evento em yyyy-mm-dd;
- erros sempre no formato ErrorResponse.
"""
import uuid
from datetime import date, datetime
from decimal import Decimal
from enum import Enum
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, EmailStr, Field, StringConstraints
from pydantic.alias_generators import to_camel

from app.models import PhotoStatus, UserRole


class Schema(BaseModel):
    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True, from_attributes=True)


NonEmpty = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]


# ---------------------------------------------------------------- erros
class ErrorCode(str, Enum):
    VALIDATION = "VALIDATION"
    UNAUTHENTICATED = "UNAUTHENTICATED"
    FORBIDDEN = "FORBIDDEN"
    NOT_FOUND = "NOT_FOUND"
    DUPLICATE = "DUPLICATE"
    UNKNOWN = "UNKNOWN"


class ErrorResponse(Schema):
    code: ErrorCode
    message: str = Field(description="Mensagem pronta para exibir ao usuário, em português.")


# ---------------------------------------------------------------- usuários e auth
Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=2, max_length=100)]
Bio = Annotated[str, StringConstraints(strip_whitespace=True, max_length=240)]
Title = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)]
Price = Annotated[Decimal, Field(ge=0, max_digits=10, decimal_places=2)]


class UserOut(Schema):
    id: uuid.UUID
    name: str
    email: str
    role: UserRole
    bio: str | None
    created_at: datetime


class UpdateProfileRequest(Schema):
    """Atualização parcial: só os campos enviados mudam. `bio` vazia ou null apaga a bio."""

    name: Name | None = None
    bio: Bio | None = None


class UserSummary(Schema):
    """Autor de uma foto ou comentário (sem e-mail)."""

    id: uuid.UUID
    name: str


class RegisterRequest(Schema):
    name: Name
    email: EmailStr
    password: Annotated[str, StringConstraints(min_length=6, max_length=72)]  # bcrypt usa até 72 bytes
    role: UserRole


class LoginRequest(Schema):
    email: EmailStr
    password: Annotated[str, StringConstraints(min_length=1)]


class AuthResponse(Schema):
    token: str = Field(description="JWT. Enviar como `Authorization: Bearer <token>` e em `/ws?token=`.")
    user: UserOut


# ---------------------------------------------------------------- eventos
class EventOut(Schema):
    id: uuid.UUID
    name: str
    city: str
    date: date


class EventSummary(EventOut):
    """Pasta de evento na área do fotógrafo, com a contagem por status."""

    photo_count: int
    pending_count: int
    publishable_count: int
    error_count: int


# ---------------------------------------------------------------- fotos
class PhotoOut(Schema):
    id: uuid.UUID
    title: str | None
    price: float
    status: PhotoStatus
    error_message: str | None = Field(description="Motivo do ERRO; só preenchido para o dono.")
    image_url: str | None = Field(
        description="URL pré-assinada (15 min). Original para o dono, com marca d'água para os demais; "
        "null enquanto não houver imagem disponível para quem pede."
    )
    is_owner: bool
    photographer: UserSummary
    event: EventOut
    created_at: datetime


class UploadFile(Schema):
    filename: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=255)]
    content_type: Literal["image/jpeg", "image/png"]
    size: int = Field(gt=0, description="Tamanho do arquivo em bytes (máximo 10 MB).")


class CreatePhotosRequest(Schema):
    event_name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)]
    city: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=80)]
    date: date
    price: Price
    files: Annotated[list[UploadFile], Field(min_length=1, max_length=30)]


class UpdatePhotoRequest(Schema):
    """Atualização parcial: só os campos enviados mudam."""

    title: Title | None = None
    price: Price | None = None


class PhotoUpload(Schema):
    photo: PhotoOut
    upload_url: str = Field(description="Fazer PUT do arquivo nesta URL em até 5 min.")
    content_type: str = Field(description="Enviar exatamente este valor no header Content-Type do PUT.")


class CreatePhotosResponse(Schema):
    event: EventOut
    uploads: list[PhotoUpload]


# ---------------------------------------------------------------- comentários
class CommentOut(Schema):
    id: uuid.UUID
    body: str
    author: UserSummary
    created_at: datetime


class CreateCommentRequest(Schema):
    body: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=1000)]


class HealthResponse(Schema):
    status: Literal["ok"]
