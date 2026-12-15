import re

from tests.functional.conftest import signup


def test_saude_e_cabecalhos_de_seguranca(env):
    r = env.client().get("/api/health")
    assert r.json() == {"status": "ok"}
    assert r.headers["x-content-type-options"] == "nosniff" and r.headers["x-frame-options"] == "DENY"
    assert r.headers["referrer-policy"] == "no-referrer"


def test_rota_protegida_sem_sessao_e_erro_padronizado(env):
    r = env.client().get("/api/users/me")
    assert r.status_code == 401
    assert r.json() == {"status": 401, "error": "Unauthorized", "message": "Token inválido.", "path": "/api/users/me"}
    assert env.client().get("/nada").json()["message"] == "Rota não encontrada."
    assert env.client().post("/api/health").json()["status"] == 401


def test_cadastro_abre_sessao_com_cookies_httponly(env):
    c = env.client()
    r = signup(c)
    assert r.status_code == 201 and r.json()["email"] == "ana@gmail.com" and r.json()["role"] == "user"
    cookies = r.headers.get_list("set-cookie")
    access = next(x for x in cookies if x.startswith("X-user_token="))
    refresh = next(x for x in cookies if x.startswith("X-user_refresh_token="))
    assert "HttpOnly" in access and "Path=/;" in access and "samesite=strict" in access.lower()
    assert "Path=/api/auth" in refresh and "Max-Age=604800" in refresh
    me = c.get("/api/users/me").json()
    assert me["name"] == "Ana" and me["has_photo"] is False and "password" not in me and "google_sub" not in me


def test_cadastro_valida_e_recusa_duplicados(env, ana):
    other = env.client()
    assert other.post("/api/sender/signup-code", json={"name": "X", "email": "ana@gmail.com"}).status_code == 409
    assert other.post("/api/sender/signup-code", json={"name": "X", "email": "x@outlook.com"}).status_code == 400
    code = other.post("/api/sender/signup-code", json={"name": "Bia", "email": "bia@gmail.com"}).json()["code"]
    body = {"name": "Bia", "email": "bia@gmail.com", "cpf": "12345678901", "age": 20, "gender": "female",
            "password": "Senha1234", "code": code}
    assert other.post("/api/users", json=body).json()["message"] == "Esse CPF já está cadastrado."
    assert other.post("/api/users", json={**body, "cpf": "99999999999", "age": 17}).status_code == 400
    assert other.post("/api/users", json={**body, "cpf": "99999999999", "password": "fraca"}).status_code == 400
    assert other.post("/api/users", json={**body, "cpf": "99999999999", "code": "000000"}).status_code == 401
    assert other.post("/api/users", content="isto não é json",
                      headers={"content-type": "application/json"}).status_code == 400


def test_login_senha_errada_e_conta_inexistente(env, ana):
    c = env.client()
    assert c.post("/api/auth/login", json={"email": "ana@gmail.com", "password": "Errada123"}).json()["message"] == \
        "E-mail ou senha incorretos."
    r = c.post("/api/auth/login", json={"email": "ninguem@gmail.com", "password": "Senha1234"})
    assert r.status_code == 404 and "Crie uma conta" in r.json()["message"]
    assert c.post("/api/auth/login", json={"email": "ana@gmail.com", "password": "Senha1234"}).json() == {"auth": False}


def test_dois_fatores(env, ana):
    assert ana.patch("/api/users/me", json={"set": "two_factor", "value": True}).json()["two_factor"] is True
    c = env.client()
    assert c.post("/api/auth/login", json={"email": "ana@gmail.com", "password": "Senha1234"}).json() == \
        {"auth": "required"}
    assert c.get("/api/users/me").status_code == 401  # só o cookie temporário: ainda sem sessão
    code = c.post("/api/auth/2fa/send").json()["code"]
    wrong = "000000" if code != "000000" else "111111"
    assert c.post("/api/auth/2fa/verify", json={"code": wrong}).status_code == 401
    assert c.post("/api/auth/2fa/verify", json={"code": code}).json()["email"] == "ana@gmail.com"
    assert c.get("/api/users/me").status_code == 200
    assert env.client().post("/api/auth/2fa/send").status_code == 401  # sem o cookie do passo da senha


def test_refresh_logout_e_revogacao(env, ana):
    assert ana.post("/api/auth/refresh").json() == {"status": True}
    assert ana.get("/api/users/me").status_code == 200
    r = ana.post("/api/auth/logout")
    assert r.status_code == 200 and any("Max-Age=0" in x for x in r.headers.get_list("set-cookie"))
    assert ana.get("/api/users/me").status_code == 401
    assert ana.post("/api/auth/refresh").status_code == 401  # o refresh foi revogado e o cookie apagado


def test_troca_de_senha_encerra_as_sessoes(env, ana):
    assert ana.patch("/api/auth/password", json={"password": "errada", "newPassword": "Nova12345"}).status_code == 401
    assert ana.patch("/api/auth/password", json={"password": "Senha1234", "newPassword": "Nova12345"}).status_code == 200
    assert ana.get("/api/users/me").status_code == 401
    c = env.client()
    assert c.post("/api/auth/login", json={"email": "ana@gmail.com", "password": "Nova12345"}).status_code == 200


def test_recuperar_senha_nao_revela_quem_tem_conta(env, ana):
    c = env.client()
    unknown = c.post("/api/auth/password/reset-code", json={"email": "nao@gmail.com"})
    assert unknown.status_code == 200 and "code" not in unknown.json()
    code = c.post("/api/auth/password/reset-code", json={"email": "ana@gmail.com"}).json()["code"]
    assert re.fullmatch(r"\d{6}", code)
    body = {"email": "ana@gmail.com", "code": code, "newPassword": "Outra12345"}
    assert c.post("/api/auth/password/reset", json={**body, "code": "000000"}).status_code == 401
    assert c.post("/api/auth/password/reset", json=body).status_code == 200
    assert c.post("/api/auth/login", json={"email": "ana@gmail.com", "password": "Outra12345"}).status_code == 200


def test_conta_propria_perfil_e_exclusao(env, ana):
    assert ana.patch("/api/users/me", json={"set": "age", "value": 30}).json()["age"] == 30
    assert ana.patch("/api/users/me", json={"set": "age", "value": "30"}).status_code == 400
    assert ana.patch("/api/users/me", json={"set": "age", "value": 10}).status_code == 400
    assert ana.patch("/api/users/me", json={"set": "cpf", "value": "11111111111"}).status_code == 422
    assert ana.patch("/api/users/me", json={"set": "nome", "value": "x"}).status_code == 400
    assert ana.patch("/api/users/me", json={"set": "two_factor"}).status_code == 400
    assert ana.request("DELETE", "/api/users/me", json={"password": "errada"}).status_code == 401
    r = ana.request("DELETE", "/api/users/me", json={"password": "Senha1234"})
    assert r.status_code == 204 and ana.get("/api/users/me").status_code == 401
    assert signup(env.client(), email="ana2@gmail.com").status_code == 201  # o CPF ficou livre


def test_foto_de_perfil(env, ana, admin):
    jpeg = b"\xff\xd8\xff\xe0" + b"x" * 50
    assert ana.put("/api/users/me/photo", files={"file": ("a.jpg", jpeg, "image/jpeg")}).json() == {"status": True}
    assert ana.get("/api/users/me").json()["has_photo"] is True
    r = ana.get("/api/users/me/photo")
    assert r.headers["content-type"] == "image/jpeg" and r.headers["cache-control"] == "private, no-cache"
    public_id = ana.get("/api/users/me").json()["public_id"]
    assert admin.get(f"/api/admin/users/{public_id}/photo").content == jpeg
    assert ana.put("/api/users/me/photo", files={"file": ("a.gif", b"GIF89a....", "image/gif")}).status_code == 400
    big = b"\xff\xd8\xff" + b"x" * (2 * 1024 * 1024)
    assert ana.put("/api/users/me/photo", files={"file": ("a.jpg", big, "image/jpeg")}).status_code == 400
    assert ana.delete("/api/users/me/photo").status_code == 204
    assert ana.get("/api/users/me/photo").status_code == 404


def test_limite_de_requisicoes(tmp_path):
    from tests.functional.conftest import Env
    env = Env(tmp_path, rate_limit=5)
    with env.client() as c:
        statuses = [c.post("/api/auth/login", json={"email": "a@gmail.com", "password": "x"}).status_code
                    for _ in range(12)]
    assert statuses[:3] == [404] * 3 or 429 in statuses  # rotas públicas sensíveis: teto de 5 por minuto
    assert statuses.count(429) >= 7
    assert env.client().get("/api/health").status_code == 200  # o health não conta


def test_cors_so_libera_a_origem_configurada(tmp_path):
    from tests.functional.conftest import Env
    env = Env(tmp_path, frontend_origin="http://localhost:9000")
    with env.client() as c:
        ok = c.options("/api/users/me", headers={"Origin": "http://localhost:9000",
                                                 "Access-Control-Request-Method": "GET"})
        assert ok.status_code == 200 and ok.headers["access-control-allow-origin"] == "http://localhost:9000"
        assert ok.headers["access-control-allow-credentials"] == "true"
        bad = c.options("/api/users/me", headers={"Origin": "http://evil.com", "Access-Control-Request-Method": "GET"})
        assert "access-control-allow-origin" not in bad.headers
