def test_atualiza_nome_e_bio(client, api):
    user = api.register(name="Ana")
    res = client.patch("/users/me", json={"name": "  Ana Lima ", "bio": " Corro aos domingos. "}, headers=user["headers"])
    assert res.status_code == 200
    assert res.json()["name"] == "Ana Lima"
    assert res.json()["bio"] == "Corro aos domingos."
    me = client.get("/auth/me", headers=user["headers"]).json()
    assert (me["name"], me["bio"]) == ("Ana Lima", "Corro aos domingos.")


def test_atualizacao_parcial_nao_mexe_no_que_nao_foi_enviado(client, api):
    user = api.register(name="Ana")
    client.patch("/users/me", json={"bio": "Maratonista"}, headers=user["headers"])
    res = client.patch("/users/me", json={"name": "Ana Lima"}, headers=user["headers"])
    assert res.json()["bio"] == "Maratonista"


def test_bio_vazia_ou_null_apaga(client, api):
    user = api.register()
    client.patch("/users/me", json={"bio": "algo"}, headers=user["headers"])
    assert client.patch("/users/me", json={"bio": "   "}, headers=user["headers"]).json()["bio"] is None
    client.patch("/users/me", json={"bio": "algo"}, headers=user["headers"])
    assert client.patch("/users/me", json={"bio": None}, headers=user["headers"]).json()["bio"] is None


def test_nome_novo_aparece_nas_fotos_e_comentarios(client, api):
    fotografo = api.register("FOTOGRAFO", name="Bruno")
    photo_id = api.publish(fotografo)["uploads"][0]["photo"]["id"]
    client.patch("/users/me", json={"name": "Bruno Costa"}, headers=fotografo["headers"])
    photo = client.get(f"/photos/{photo_id}", headers=fotografo["headers"]).json()
    assert photo["photographer"]["name"] == "Bruno Costa"


def test_validacoes(client, api):
    user = api.register()
    h = user["headers"]
    assert client.patch("/users/me", json={}, headers=h).status_code == 422
    assert client.patch("/users/me", json={"name": None}, headers=h).json()["message"] == "O nome não pode ficar vazio."
    assert client.patch("/users/me", json={"name": "A"}, headers=h).status_code == 422
    assert client.patch("/users/me", json={"bio": "x" * 241}, headers=h).status_code == 422


def test_email_e_perfil_nao_mudam(client, api):
    user = api.register("USUARIO")
    res = client.patch("/users/me", json={"name": "Ana", "email": "outro@x.com", "role": "FOTOGRAFO"},
                       headers=user["headers"])
    assert res.status_code == 200
    assert res.json()["email"] == user["user"]["email"]
    assert res.json()["role"] == "USUARIO"


def test_exige_login(client):
    assert client.patch("/users/me", json={"name": "Ana"}).status_code == 401
