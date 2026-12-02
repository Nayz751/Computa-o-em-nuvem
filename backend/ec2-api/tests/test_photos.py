from urllib.parse import urlparse

from tests.conftest import worker_sets_status


def _key(url: str) -> str:
    """Chave do S3 dentro da URL pré-assinada."""
    return urlparse(url).path.split("/tracemark-teste/")[-1].lstrip("/")


def test_corredor_nao_publica_foto(client, api):
    corredor = api.register("USUARIO")
    res = client.post(
        "/photos",
        json={"eventName": "X", "city": "Y", "date": "2026-11-15", "price": 10,
              "files": [{"filename": "a.jpg", "contentType": "image/jpeg", "size": 1000}]},
        headers=corredor["headers"],
    )
    assert res.status_code == 403
    assert res.json()["code"] == "FORBIDDEN"


def test_visitante_nao_publica_foto(client):
    res = client.post("/photos", json={})
    assert res.status_code == 401


def test_extensao_invalida_e_recusada_antes_do_upload(client, api):
    fotografo = api.register("FOTOGRAFO")
    res = client.post(
        "/photos",
        json={"eventName": "X", "city": "Y", "date": "2026-11-15", "price": 10,
              "files": [{"filename": "virus.exe", "contentType": "image/jpeg", "size": 1000}]},
        headers=fotografo["headers"],
    )
    assert res.status_code == 422
    assert "virus.exe" in res.json()["message"]


def test_arquivo_acima_de_10_mb_e_recusado_antes_do_upload(client, api):
    fotografo = api.register("FOTOGRAFO")
    res = client.post(
        "/photos",
        json={"eventName": "X", "city": "Y", "date": "2026-11-15", "price": 10,
              "files": [{"filename": "enorme.jpg", "contentType": "image/jpeg", "size": 11 * 1024 * 1024}]},
        headers=fotografo["headers"],
    )
    assert res.status_code == 422
    assert res.json()["message"] == "Arquivos acima de 10 MB: enorme.jpg."


def test_publicar_cria_fotos_pendentes_com_url_de_upload(api):
    fotografo = api.register("FOTOGRAFO")
    body = api.publish(fotografo, files=("Largada 01.JPG", "chegada.png"))

    assert body["event"]["name"] == "Corrida da Ponte"
    assert len(body["uploads"]) == 2
    first = body["uploads"][0]
    photo = first["photo"]
    assert photo["status"] == "PENDENTE"
    assert photo["title"] == "Largada 01"
    assert photo["price"] == 19.9
    assert photo["isOwner"] is True
    # a chave segue a convenção que a Lambda e o worker esperam: originals/{photoId}.{ext}
    assert _key(first["uploadUrl"]) == f"originals/{photo['id']}.jpg"
    assert "X-Amz-Signature" in first["uploadUrl"]
    assert first["contentType"] == "image/jpeg"


def test_mesmo_evento_e_reaproveitado(api):
    fotografo = api.register("FOTOGRAFO")
    a = api.publish(fotografo, event_name="Corrida da Ponte")
    b = api.publish(fotografo, event_name="corrida da ponte")
    assert a["event"]["id"] == b["event"]["id"]


def test_regra_da_marca_dagua(client, api):
    """Dono vê o original; os demais, só a versão com marca d'água e só depois de PUBLICAVEL."""
    fotografo = api.register("FOTOGRAFO")
    corredor = api.register("USUARIO")
    photo_id = api.publish(fotografo)["uploads"][0]["photo"]["id"]

    # PENDENTE: só o dono enxerga
    assert client.get("/photos").json() == []
    assert client.get("/photos", headers=corredor["headers"]).json() == []
    assert client.get(f"/photos/{photo_id}", headers=corredor["headers"]).status_code == 404
    dono = client.get(f"/photos/{photo_id}", headers=fotografo["headers"]).json()
    assert _key(dono["imageUrl"]) == f"originals/{photo_id}.jpg"

    worker_sets_status(photo_id, "PUBLICAVEL")

    for headers in ({}, corredor["headers"]):
        mural = client.get("/photos", headers=headers).json()
        assert len(mural) == 1
        assert _key(mural[0]["imageUrl"]) == f"watermarked/{photo_id}.jpg"
        assert mural[0]["isOwner"] is False
    dono = client.get(f"/photos/{photo_id}", headers=fotografo["headers"]).json()
    assert _key(dono["imageUrl"]) == f"originals/{photo_id}.jpg"


def test_motivo_do_erro_so_aparece_para_o_dono(client, api):
    fotografo = api.register("FOTOGRAFO")
    photo_id = api.publish(fotografo)["uploads"][0]["photo"]["id"]
    worker_sets_status(photo_id, "ERRO", error="O arquivo enviado não é uma imagem válida.")

    mine = client.get("/photos", params={"mine": True}, headers=fotografo["headers"]).json()
    assert mine[0]["status"] == "ERRO"
    assert mine[0]["errorMessage"] == "O arquivo enviado não é uma imagem válida."
    assert client.get("/photos").json() == []


def test_busca_e_filtros(client, api):
    ana = api.register("FOTOGRAFO", name="Ana Lima")
    beto = api.register("FOTOGRAFO", name="Beto Souza")
    ids_ana = [u["photo"]["id"] for u in api.publish(ana, event_name="Maratona do Sol")["uploads"]]
    publicado_beto = api.publish(beto, event_name="Corrida Noturna")
    for pid in ids_ana + [publicado_beto["uploads"][0]["photo"]["id"]]:
        worker_sets_status(pid, "PUBLICAVEL")

    assert len(client.get("/photos").json()) == 2
    assert [p["photographer"]["name"] for p in client.get("/photos", params={"q": "maratona"}).json()] == ["Ana Lima"]
    assert [p["event"]["name"] for p in client.get("/photos", params={"q": "beto"}).json()] == ["Corrida Noturna"]
    by_event = client.get("/photos", params={"eventId": publicado_beto["event"]["id"]}).json()
    assert [p["photographer"]["name"] for p in by_event] == ["Beto Souza"]
    assert [p["id"] for p in client.get("/photos", params={"mine": True}, headers=ana["headers"]).json()] == ids_ana
    assert client.get("/photos", params={"mine": True}).json() == []


def test_pastas_de_eventos_do_fotografo(client, api):
    fotografo = api.register("FOTOGRAFO")
    body = api.publish(fotografo, files=("a.jpg", "b.jpg", "c.jpg"))
    ids = [u["photo"]["id"] for u in body["uploads"]]
    worker_sets_status(ids[0], "PUBLICAVEL")
    worker_sets_status(ids[1], "ERRO", error="falha")

    events = client.get("/events/mine", headers=fotografo["headers"]).json()
    assert len(events) == 1
    assert events[0] == {
        "id": body["event"]["id"], "name": "Corrida da Ponte", "city": "Fortaleza", "date": "2026-11-15",
        "photoCount": 3, "pendingCount": 1, "publishableCount": 1, "errorCount": 1,
    }
    corredor = api.register("USUARIO")
    assert client.get("/events/mine", headers=corredor["headers"]).status_code == 403


def test_dono_corrige_titulo_e_preco(client, api):
    fotografo = api.register("FOTOGRAFO")
    photo_id = api.publish(fotografo)["uploads"][0]["photo"]["id"]  # ainda PENDENTE: também pode editar

    res = client.patch(f"/photos/{photo_id}", json={"title": " Largada ", "price": 25.5}, headers=fotografo["headers"])

    assert res.status_code == 200
    assert (res.json()["title"], res.json()["price"]) == ("Largada", 25.5)
    assert res.json()["status"] == "PENDENTE"  # editar não mexe no pipeline


def test_edicao_parcial(client, api):
    fotografo = api.register("FOTOGRAFO")
    photo_id = api.publish(fotografo)["uploads"][0]["photo"]["id"]
    res = client.patch(f"/photos/{photo_id}", json={"price": 0}, headers=fotografo["headers"])
    assert (res.json()["title"], res.json()["price"]) == ("largada", 0)


def test_so_o_dono_edita(client, api):
    fotografo = api.register("FOTOGRAFO")
    photo_id = api.publish(fotografo)["uploads"][0]["photo"]["id"]
    outro = api.register("FOTOGRAFO")

    # pendente de outro fotógrafo: nem aparece
    assert client.patch(f"/photos/{photo_id}", json={"price": 1}, headers=outro["headers"]).status_code == 404
    worker_sets_status(photo_id, "PUBLICAVEL")
    res = client.patch(f"/photos/{photo_id}", json={"price": 1}, headers=outro["headers"])
    assert res.status_code == 403
    assert client.patch(f"/photos/{photo_id}", json={"price": 1}).status_code == 401
    assert client.get(f"/photos/{photo_id}").json()["price"] == 19.9


def test_validacoes_da_edicao(client, api):
    fotografo = api.register("FOTOGRAFO")
    photo_id = api.publish(fotografo)["uploads"][0]["photo"]["id"]
    h = fotografo["headers"]
    url = f"/photos/{photo_id}"
    assert client.patch(url, json={}, headers=h).status_code == 422
    assert client.patch(url, json={"price": -1}, headers=h).status_code == 422
    assert client.patch(url, json={"price": 10.999}, headers=h).status_code == 422
    assert client.patch(url, json={"title": "   "}, headers=h).status_code == 422
    assert client.patch(url, json={"title": None}, headers=h).json()["message"] == "O título não pode ficar vazio."
    assert client.patch(url, json={"price": None}, headers=h).json()["message"] == "Informe o preço."
