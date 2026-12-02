def test_cadastro_devolve_token_e_usuario_sem_senha(client):
    res = client.post(
        "/auth/register",
        json={"name": "  Bruno Fotógrafo ", "email": "Bruno@Teste.com", "password": "senha123", "role": "FOTOGRAFO"},
    )
    assert res.status_code == 201
    body = res.json()
    assert body["token"]
    assert body["user"]["name"] == "Bruno Fotógrafo"
    assert body["user"]["email"] == "bruno@teste.com"
    assert body["user"]["role"] == "FOTOGRAFO"
    assert set(body["user"]) == {"id", "name", "email", "role", "bio", "createdAt"}
    assert body["user"]["bio"] is None


def test_cadastro_com_email_repetido_ignora_maiusculas(client, api):
    api.register()  # pessoa1@teste.com
    res = client.post(
        "/auth/register", json={"name": "Outra", "email": "PESSOA1@teste.com", "password": "senha123", "role": "USUARIO"}
    )
    assert res.status_code == 409
    assert res.json()["code"] == "DUPLICATE"


def test_erro_de_validacao_tem_formato_padrao(client):
    res = client.post("/auth/register", json={"name": "Ana", "email": "ana@teste.com", "password": "123", "role": "USUARIO"})
    assert res.status_code == 422
    body = res.json()
    assert body["code"] == "VALIDATION"
    assert "password" in body["message"]


def test_cadastro_recusa_perfil_desconhecido(client):
    res = client.post("/auth/register", json={"name": "Ana", "email": "a@teste.com", "password": "senha123", "role": "ADMIN"})
    assert res.status_code == 422


def test_login_e_me(client, api):
    api.register(name="Carla")
    res = client.post("/auth/login", json={"email": "pessoa1@teste.com", "password": "senha123"})
    assert res.status_code == 200
    token = res.json()["token"]
    me = client.get("/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert me.status_code == 200
    assert me.json()["name"] == "Carla"


def test_login_com_senha_errada(client, api):
    api.register()
    res = client.post("/auth/login", json={"email": "pessoa1@teste.com", "password": "errada"})
    assert res.status_code == 401
    assert res.json() == {"code": "UNAUTHENTICATED", "message": "E-mail ou senha incorretos."}


def test_me_sem_token_e_com_token_invalido(client):
    assert client.get("/auth/me").status_code == 401
    res = client.get("/auth/me", headers={"Authorization": "Bearer nao-e-um-jwt"})
    assert res.status_code == 401
    assert res.json()["code"] == "UNAUTHENTICATED"
