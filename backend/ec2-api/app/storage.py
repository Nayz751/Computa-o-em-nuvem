"""Amazon S3: URLs pré-assinadas para upload e visualização.

O bucket é privado. O navegador nunca acessa o S3 sem uma URL assinada aqui, e a API só tem permissão de
gravar em originals/ e ler originals/ e watermarked/ (backend/iam/tracemark-api-role.json).
"""
import boto3
from botocore.config import Config

from app.config import settings
from app.models import Photo, PhotoStatus, User

UPLOAD_EXPIRES = 300  # 5 min para o navegador concluir o PUT
VIEW_EXPIRES = 900  # 15 min para exibir a imagem

ALLOWED_EXTENSIONS = {"jpg", "jpeg", "png"}  # mesma lista da Lambda (segunda barreira)
MAX_FILE_BYTES = 10 * 1024 * 1024  # mesmo limite da Lambda

_s3 = boto3.client("s3", region_name=settings.aws_region, config=Config(signature_version="s3v4"))


def original_key(photo_id: str, extension: str) -> str:
    return f"originals/{photo_id}.{extension}"


def upload_url(key: str, content_type: str) -> str:
    return _s3.generate_presigned_url(
        "put_object",
        Params={"Bucket": settings.s3_bucket, "Key": key, "ContentType": content_type},
        ExpiresIn=UPLOAD_EXPIRES,
    )


def delete_photo_files(photo: Photo) -> None:
    """Apaga o original e a versão com marca d'água. Levanta StorageError se o S3 recusar algum.

    delete_objects não levanta exceção para AccessDenied por chave: os erros vêm em "Errors".
    Chave inexistente não é erro (a foto pode nunca ter sido enviada ou processada).
    """
    keys = [k for k in (photo.original_key, photo.watermarked_key) if k]
    response = _s3.delete_objects(
        Bucket=settings.s3_bucket, Delete={"Objects": [{"Key": k} for k in keys], "Quiet": True}
    )
    if response.get("Errors"):
        raise StorageError(f"S3 recusou apagar: {response['Errors']}")


class StorageError(Exception):
    pass


def _view_url(key: str) -> str:
    return _s3.generate_presigned_url(
        "get_object", Params={"Bucket": settings.s3_bucket, "Key": key}, ExpiresIn=VIEW_EXPIRES
    )


def photo_image_url(photo: Photo, viewer: User | None) -> str | None:
    """Regra da marca d'água — o coração da segurança das fotos.

    - o dono vê o original, em qualquer status;
    - os demais só veem a versão com marca d'água, e só depois que o worker a publicou;
    - o original nunca é assinado para quem não é o dono.
    """
    if viewer is not None and viewer.id == photo.owner_id:
        return _view_url(photo.original_key)
    if photo.status == PhotoStatus.PUBLICAVEL and photo.watermarked_key:
        return _view_url(photo.watermarked_key)
    return None
