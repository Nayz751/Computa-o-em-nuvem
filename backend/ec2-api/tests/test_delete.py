import pytest

from app import storage
from app.routers import realtime
from tests.conftest import worker_sets_status


class S3Falso:
    """Substitui o cliente do S3: registra o que seria apagado ou simula recusa."""

    def __init__(self, errors=None):
        self.apagadas = []
        self.errors = errors or []
        self._real = storage._s3

    def __getattr__(self, name):  # gerar URL pré-assinada continua com o cliente real (é local)
        return getattr(self._real, name)

    def delete_objects(self, Bucket, Delete):
        self.apagadas.extend(o["Key"] for o in Delete["Objects"])
        return {"Errors": self.errors} if self.errors else {}


@pytest.fixture
def s3(monkeypatch):
    falso = S3Falso()
    monkeypatch.setattr(storage, "_s3", falso)
    return falso


def _published(api):
    fotografo = api.register("FOTOGRAFO")
    photo_id = api.publish(fotografo)["uploads"][0]["photo"]["id"]
    worker_sets_status(photo_id, "PUBLICAVEL")
    return fotografo, photo_id


def test_dono_apaga_foto_comentarios_e_arquivos(client, api, s3):
    fotografo, photo_id = _published(api)
    corredor = api.register()
    client.post(f"/photos/{photo_id}/comments", json={"body": "linda"}, headers=corredor["headers"])

    res = client.delete(f"/photos/{photo_id}", headers=fotografo["headers"])

    assert res.status_code == 204
    assert res.content == b""
    assert s3.apagadas == [f"originals/{photo_id}.jpg", f"watermarked/{photo_id}.jpg"]
    assert client.get(f"/photos/{photo_id}", headers=fotografo["headers"]).status_code == 404
    assert client.get("/photos").json() == []


def test_foto_pendente_apaga_so_o_original(client, api, s3):
    fotografo = api.register("FOTOGRAFO")
    photo_id = api.publish(fotografo)["uploads"][0]["photo"]["id"]
    assert client.delete(f"/photos/{photo_id}", headers=fotografo["headers"]).status_code == 204
    assert s3.apagadas == [f"originals/{photo_id}.jpg"]


def test_outro_usuario_nao_apaga(client, api, s3):
    _, photo_id = _published(api)
    outro_fotografo = api.register("FOTOGRAFO")
    res = client.delete(f"/photos/{photo_id}", headers=outro_fotografo["headers"])
    assert res.status_code == 403
    assert res.json()["code"] == "FORBIDDEN"
    assert client.delete(f"/photos/{photo_id}").status_code == 401
    assert s3.apagadas == []
    assert len(client.get("/photos").json()) == 1


def test_foto_pendente_de_outro_responde_404(client, api, s3):
    fotografo = api.register("FOTOGRAFO")
    photo_id = api.publish(fotografo)["uploads"][0]["photo"]["id"]
    outro = api.register("FOTOGRAFO")
    assert client.delete(f"/photos/{photo_id}", headers=outro["headers"]).status_code == 404


def test_se_o_s3_recusar_o_banco_volta_atras(client, api, monkeypatch):
    fotografo, photo_id = _published(api)
    monkeypatch.setattr(storage, "_s3", S3Falso(errors=[{"Key": "x", "Code": "AccessDenied"}]))

    res = client.delete(f"/photos/{photo_id}", headers=fotografo["headers"])

    assert res.status_code == 502
    assert res.json()["message"] == "Não foi possível apagar a foto agora. Tente novamente."
    assert client.get(f"/photos/{photo_id}", headers=fotografo["headers"]).status_code == 200


def test_mural_recebe_photo_deleted(client, api, s3):
    assert realtime.listener_ready.wait(timeout=10)
    fotografo, photo_id = _published(api)
    with client.websocket_connect("/ws") as visitante:
        client.delete(f"/photos/{photo_id}", headers=fotografo["headers"])
        assert visitante.receive_json() == {
            "type": "photo.deleted",
            "data": {"photoId": photo_id, "ownerId": fotografo["user"]["id"]},
        }
