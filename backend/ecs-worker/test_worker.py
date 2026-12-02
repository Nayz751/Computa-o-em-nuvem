# Testes do worker sem AWS e sem banco: fila, S3 e banco são trocados por versões falsas.
# rodar: pip install -r requirements.txt pytest  e depois  pytest -v
import io
import json
import os

import pytest
from PIL import Image

os.environ.setdefault("QUEUE_URL", "https://sqs.us-east-2.amazonaws.com/123456789012/tracemark-watermark")
os.environ.setdefault("DATABASE_URL", "postgres://teste@localhost/teste")
os.environ.setdefault("AWS_DEFAULT_REGION", "us-east-2")

import worker  # noqa: E402

PHOTO_ID = "6f1c2a4e-8b1d-4c5e-9f00-123456789abc"


class FilaFalsa:
    def __init__(self):
        self.apagadas = []

    def delete_message(self, QueueUrl, ReceiptHandle):
        self.apagadas.append(ReceiptHandle)


class S3Falso:
    def __init__(self, conteudo=b""):
        self.conteudo = conteudo
        self.gravados = {}

    def get_object(self, Bucket, Key):
        return {"Body": io.BytesIO(self.conteudo)}

    def put_object(self, Bucket, Key, Body, ContentType):
        self.gravados[Key] = Body


@pytest.fixture
def ambiente(monkeypatch):
    fila, s3, status = FilaFalsa(), S3Falso(), []
    monkeypatch.setattr(worker, "sqs", fila)
    monkeypatch.setattr(worker, "s3", s3)
    monkeypatch.setattr(worker, "atualizar_status", lambda pid, st, watermarked_key=None, erro=None: status.append((pid, st, erro)))
    return fila, s3, status


def mensagem(**extra):
    corpo = {"photo_id": PHOTO_ID, "bucket": "b", "key": f"originals/{PHOTO_ID}.jpg", **extra}
    return {"Body": json.dumps(corpo), "ReceiptHandle": "rh-1"}


def jpeg():
    saida = io.BytesIO()
    Image.new("RGB", (64, 48), "orange").save(saida, "JPEG")
    return saida.getvalue()


def test_foto_valida_vira_publicavel(ambiente):
    fila, s3, status = ambiente
    s3.conteudo = jpeg()
    worker.processar(mensagem())
    assert status == [(PHOTO_ID, "PUBLICAVEL", None)]
    assert f"watermarked/{PHOTO_ID}.jpg" in s3.gravados
    assert fila.apagadas == ["rh-1"]


def test_rejeitada_pela_lambda_vira_erro_com_motivo(ambiente):
    fila, s3, status = ambiente
    worker.processar(mensagem(reject_reason="Arquivo acima de 10 MB."))
    assert status == [(PHOTO_ID, "ERRO", "Arquivo acima de 10 MB.")]
    assert s3.gravados == {}  # nem tenta baixar o arquivo
    assert fila.apagadas == ["rh-1"]  # não adianta tentar de novo


def test_arquivo_que_nao_e_imagem_vira_erro_e_sai_da_fila(ambiente):
    fila, s3, status = ambiente
    s3.conteudo = b"isto e um txt renomeado"
    worker.processar(mensagem())
    assert status == [(PHOTO_ID, "ERRO", "O arquivo enviado não é uma imagem válida.")]
    assert fila.apagadas == ["rh-1"]


def test_falha_passageira_marca_erro_e_deixa_a_mensagem_voltar(ambiente, monkeypatch):
    fila, s3, status = ambiente

    def s3_fora(**_):
        raise ConnectionError("S3 fora do ar")

    monkeypatch.setattr(s3, "get_object", s3_fora)
    worker.processar(mensagem())
    assert status == [(PHOTO_ID, "ERRO", "S3 fora do ar")]
    assert fila.apagadas == []  # volta após o visibility timeout; na 3ª falha vai para a DLQ


@pytest.mark.parametrize("photo_id", ["foto-teste-001", 123])
def test_photo_id_que_nao_e_uuid_sai_da_fila_sem_tocar_no_banco(ambiente, photo_id):
    fila, _, status = ambiente
    worker.processar({"Body": json.dumps({"photo_id": photo_id, "bucket": "b", "key": "originals/x.jpg"}),
                      "ReceiptHandle": "rh-1"})
    assert status == []
    assert fila.apagadas == ["rh-1"]


def test_mensagem_malformada_fica_na_fila_ate_a_dlq(ambiente):
    fila, _, status = ambiente
    worker.processar({"Body": "nao e json", "ReceiptHandle": "rh-1"})
    assert status == []
    assert fila.apagadas == []
