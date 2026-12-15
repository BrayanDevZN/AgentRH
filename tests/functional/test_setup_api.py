from tests.functional.conftest import Env, signup

BODY = {"name": "Dono", "email": "dono@gmail.com", "cpf": "12345678901", "age": 30, "gender": "male",
        "password": "Senha1234"}


def setup_admin(client, body=BODY):
    code = client.post("/api/sender/signup-code", json={"name": body["name"], "email": body["email"]}).json()["code"]
    return client.post("/api/setup/admin", json={**body, "code": code})


def fresh(tmp_path):
    return Env(tmp_path, admin_email="", admin_password="")


def test_primeiro_acesso_cria_o_admin_e_depois_fecha(tmp_path):
    env = fresh(tmp_path)
    with env.client() as c:
        assert c.get("/api/setup/status").json() == {"setup_required": True}
        r = setup_admin(c)
        assert r.status_code == 201 and r.json()["role"] == "admin" and r.json()["email"] == "dono@gmail.com"
        assert c.get("/api/users/me").json()["role"] == "admin"  # a sessão já abre logada
        assert c.get("/api/admin/users").status_code == 200
        assert c.get("/api/setup/status").json() == {"setup_required": False}


def test_com_admin_existente_a_criacao_nao_funciona(tmp_path):
    env = fresh(tmp_path)
    with env.client() as first:
        assert setup_admin(first).status_code == 201
    other = env.client()
    outro = {**BODY, "name": "Intruso", "email": "intruso@gmail.com", "cpf": "99999999999"}
    r = setup_admin(other, outro)
    assert r.status_code == 409 and "já existe um administrador" in r.json()["message"]
    assert other.get("/api/users/me").status_code == 401  # nada foi criado nem logado
    assert [u["email"] for u in first.get("/api/admin/users").json()] == ["dono@gmail.com"]


def test_o_primeiro_admin_vira_o_raiz(tmp_path):
    env = fresh(tmp_path)
    with env.client() as admin:
        setup_admin(admin)
        user = env.client()
        assert signup(user, cpf="99999999999").status_code == 201
        public_id = next(u["public_id"] for u in admin.get("/api/admin/users").json() if u["role"] == "user")
        assert admin.patch(f"/api/admin/users/{public_id}/role", json={"role": "admin"}).json()["role"] == "admin"
        assert admin.patch(f"/api/admin/users/{public_id}/role", json={"role": "user"}).status_code == 200  # só o raiz
        assert admin.delete(f"/api/admin/users/{public_id}").status_code == 204


def test_conta_comum_continua_sendo_usuario_e_dados_invalidos_nao_criam_admin(tmp_path):
    env = fresh(tmp_path)
    with env.client() as c:
        assert signup(c).json()["role"] == "user"  # o cadastro normal nunca vira admin
        assert c.get("/api/setup/status").json() == {"setup_required": True}
        bad = env.client()
        code = bad.post("/api/sender/signup-code", json={"name": "X", "email": "x@gmail.com"}).json()["code"]
        assert bad.post("/api/setup/admin", json={**BODY, "email": "x@gmail.com", "cpf": "55555555555", "password": "fraca",
                                                  "code": code}).status_code == 400
        assert bad.post("/api/setup/admin", json={**BODY, "email": "x@gmail.com", "cpf": "55555555555", "code": "000000"}).status_code == 401
        assert bad.get("/api/setup/status").json() == {"setup_required": True}


def test_admin_do_env_continua_valendo_e_fecha_a_configuracao(env, admin):
    assert env.client().get("/api/setup/status").json() == {"setup_required": False}
    assert setup_admin(env.client()).status_code == 409


def test_reiniciar_reconhece_o_raiz(tmp_path):
    import asyncio
    env = fresh(tmp_path)
    with env.client() as c:
        setup_admin(c)
    env.container.policy.root_email = ""  # como numa subida nova
    asyncio.run(env.container.start())
    assert env.container.policy.root_email == "dono@gmail.com"
