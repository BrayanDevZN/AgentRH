from tests.functional.conftest import signup


def test_admin_raiz_criado_na_subida(env, admin):
    me = admin.get("/api/users/me").json()
    assert me["role"] == "admin" and me["email"] == "root@gmail.com" and "cpf" not in me


def test_candidato_nao_acessa_a_administracao(ana):
    assert ana.get("/api/admin/users").status_code == 403
    assert ana.post("/api/vacancies", json={"name": "X", "description": "d"}).status_code == 400  # sem empresa
    assert ana.get("/api/resumes").status_code == 403


def test_promover_e_rebaixar(env, admin, ana):
    users = admin.get("/api/admin/users").json()
    assert {u["email"] for u in users} == {"root@gmail.com", "ana@gmail.com"}
    public_id = next(u["public_id"] for u in users if u["email"] == "ana@gmail.com")
    assert admin.get(f"/api/admin/users/{public_id}").json()["email"] == "ana@gmail.com"
    assert admin.patch(f"/api/admin/users/{public_id}/role", json={"role": "chefe"}).status_code == 400
    assert admin.patch(f"/api/admin/users/{public_id}/role", json={"role": "admin"}).json()["role"] == "admin"
    assert ana.get("/api/admin/users").status_code == 200  # o papel vale na hora (o cache foi invalidado)
    assert ana.patch(f"/api/admin/users/{public_id}/role", json={"role": "user"}).status_code == 403  # só o raiz
    assert admin.patch(f"/api/admin/users/{public_id}/role", json={"role": "user"}).json()["role"] == "user"
    assert ana.get("/api/admin/users").status_code == 403


def test_so_o_raiz_exclui_terceiros_e_nunca_a_si_mesmo(env, admin, ana):
    users = admin.get("/api/admin/users").json()
    root_id = next(u["public_id"] for u in users if u["role"] == "admin")
    ana_id = next(u["public_id"] for u in users if u["role"] == "user")
    assert admin.delete(f"/api/admin/users/{root_id}").status_code == 403
    assert admin.delete("/api/admin/users/nao-e-uuid").status_code == 400
    assert admin.delete("/api/admin/users/00000000-0000-0000-0000-000000000000").status_code == 404
    assert admin.delete(f"/api/admin/users/{ana_id}").status_code == 204
    assert ana.get("/api/users/me").status_code == 401  # a conta (e a sessão) sumiu
    assert signup(env.client(), email="ana2@gmail.com").status_code == 201
