"""Configuração da API, lida das variáveis de ambiente (arquivo .env na EC2).

Nenhuma credencial da AWS fica aqui: na EC2 o boto3 usa a instance role (tracemark-api-role).
"""
import os
from dataclasses import dataclass, field


def _required(name: str) -> str:
    value = os.environ.get(name)
    if not value:
        raise RuntimeError(f"variável de ambiente obrigatória ausente: {name}")
    return value


@dataclass(frozen=True)
class Settings:
    database_url: str = field(default_factory=lambda: _required("DATABASE_URL"))
    jwt_secret: str = field(default_factory=lambda: _required("JWT_SECRET"))
    s3_bucket: str = field(default_factory=lambda: _required("S3_BUCKET"))
    aws_region: str = field(default_factory=lambda: os.environ.get("AWS_REGION", "us-east-2"))
    jwt_expires_hours: int = field(default_factory=lambda: int(os.environ.get("JWT_EXPIRES_HOURS", "24")))
    cors_origins: list[str] = field(
        default_factory=lambda: [o.strip() for o in os.environ.get("CORS_ORIGINS", "http://localhost:5173").split(",") if o.strip()]
    )
    # liga o LISTEN photo_status (tempo real); pode ser desligado para depurar sem o listener
    realtime_enabled: bool = field(default_factory=lambda: os.environ.get("REALTIME_ENABLED", "true").lower() == "true")

    def __post_init__(self):
        if len(self.jwt_secret) < 32:
            raise RuntimeError(
                "JWT_SECRET precisa ter ao menos 32 caracteres. Gere um com: "
                'python3 -c "import secrets; print(secrets.token_urlsafe(48))"'
            )


settings = Settings()
