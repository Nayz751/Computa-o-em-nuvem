from tests.conftest import worker_sets_status


def _published_photo(api) -> tuple[dict, str]:
    fotografo = api.register("FOTOGRAFO", name="Bruno")
    photo_id = api.publish(fotografo)["uploads"][0]["photo"]["id"]
    worker_sets_status(photo_id, "PUBLICAVEL")
    return fotografo, photo_id


def test_comentar_e_listar_em_ordem(client, api):
    _, photo_id = _published_photo(api)
    corredor = api.register("USUARIO", name="Ana")
    url = f"/photos/{photo_id}/comments"

    first = client.post(url, json={"body": "  Que foto!  "}, headers=corredor["headers"])
    assert first.status_code == 201
    assert first.json()["body"] == "Que foto!"
    assert first.json()["author"]["name"] == "Ana"
    client.post(url, json={"body": "Quero comprar"}, headers=corredor["headers"])

    listed = client.get(url).json()  # visitante também lê
    assert [c["body"] for c in listed] == ["Que foto!", "Quero comprar"]
    assert set(listed[0]) == {"id", "body", "author", "createdAt"}


def test_comentar_exige_login_e_texto(client, api):
    _, photo_id = _published_photo(api)
    url = f"/photos/{photo_id}/comments"
    assert client.post(url, json={"body": "oi"}).status_code == 401
    corredor = api.register()
    assert client.post(url, json={"body": "   "}, headers=corredor["headers"]).status_code == 422


def test_foto_pendente_de_outro_fotografo_nao_aceita_comentario(client, api):
    fotografo = api.register("FOTOGRAFO")
    photo_id = api.publish(fotografo)["uploads"][0]["photo"]["id"]
    corredor = api.register()
    url = f"/photos/{photo_id}/comments"
    assert client.post(url, json={"body": "oi"}, headers=corredor["headers"]).status_code == 404
    assert client.get(url).status_code == 404
