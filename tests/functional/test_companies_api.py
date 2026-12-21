import pytest

from tests.functional.conftest import CNPJ, make_company, signup
from tests.support import PDF

JPEG = b"\xff\xd8\xff\xe0" + b"x" * 40
OTHER_CNPJ = "45.723.174/0001-10"


def invite(owner, company_id, email, permissions=()):
    return owner.post(f"/api/companies/{company_id}/invitations", json={"email": email, "permissions": list(permissions)})


def join(env, owner, company_id, email, name, cpf, permissions=()):
    """Cria a conta, convida e aceita o convite. Devolve o cliente logado da pessoa."""
    person = env.client()
    assert signup(person, email, name, cpf).status_code == 201
    assert invite(owner, company_id, email, permissions).status_code == 201
    invitation = person.get("/api/invitations/me").json()[0]
    assert person.post(f"/api/invitations/{invitation['id']}/accept").status_code == 200
    return person


@pytest.fixture
def dona(env):
    c = env.client()
    assert signup(c, "dona@gmail.com", "Dona", "10000000001").status_code == 201
    return c


# ---------------------------------------------------------------- cadastro e busca
def test_qualquer_pessoa_cadastra_uma_empresa_e_vira_a_dona(dona):
    r = dona.post("/api/companies", json={
        "name": "  Acme   Tech ", "cnpj": CNPJ, "niche": "Tecnologia", "description": "Software", "location": "SP",
        "website": "https://acme.com"})
    assert r.status_code == 201
    c = r.json()
    assert (c["name"], c["cnpj"], c["niche"], c["members"], c["vacancies"]) == ("Acme Tech", "11222333000181",
                                                                                 "Tecnologia", 1, 0)
    assert c["is_owner"] is True and set(c["my_permissions"]) == {"vacancies", "resumes", "members", "company"}
    assert c["has_photo"] is False and c["website"] == "https://acme.com" and c["location"] == "SP"
    assert [m["id"] for m in dona.get("/api/companies/mine").json()] == [c["id"]]


def test_validacoes_da_empresa(dona):
    base = {"name": "Acme", "cnpj": CNPJ, "niche": "Tecnologia"}
    for change in ({"name": ""}, {"cnpj": "123"}, {"cnpj": "11.222.333/0001-82"}, {"niche": " "},
                   {"website": "acme.com"}):
        assert dona.post("/api/companies", json={**base, **change}).status_code == 400, change
    assert dona.post("/api/companies", json={}).status_code == 400
    make_company(dona)
    assert dona.post("/api/companies", json={**base, "cnpj": OTHER_CNPJ}).json()["message"] == \
        "Já existe uma empresa com esse nome."
    assert dona.post("/api/companies", json={**base, "name": "acme"}).status_code == 409  # nome sem caixa
    assert dona.post("/api/companies", json={**base, "name": "Outra"}).json()["message"] == \
        "Já existe uma empresa com esse CNPJ."


def test_pesquisa_por_nome_nicho_cidade_e_cnpj(env, dona):
    make_company(dona, "Acme Tech", CNPJ, "Tecnologia", location="São Paulo")
    outra = env.client()
    signup(outra, "b@gmail.com", "B", "10000000002")
    make_company(outra, "Clínica Vida", OTHER_CNPJ, "Saúde", location="Recife")
    search = lambda **p: sorted(c["name"] for c in outra.get("/api/companies", params=p).json())  # noqa: E731
    assert search() == ["Acme Tech", "Clínica Vida"]
    assert search(q="acme") == ["Acme Tech"] and search(q="SAÚDE") == ["Clínica Vida"]
    assert search(q="recife") == ["Clínica Vida"] and search(q="11.222.333") == ["Acme Tech"]
    assert search(q="45723174000110") == ["Clínica Vida"] and search(niche="saúde") == ["Clínica Vida"]
    assert search(q="%") == [] and search(q="nada") == []
    assert outra.get("/api/companies/niches").json() == ["Saúde", "Tecnologia"]
    other_view = next(c for c in outra.get("/api/companies").json() if c["name"] == "Acme Tech")
    assert "my_permissions" not in other_view  # quem não é da empresa não vê permissões
    assert env.client().get("/api/companies").status_code == 401


def test_editar_excluir_e_logo(env, dona):
    c = make_company(dona)
    r = dona.patch(f"/api/companies/{c['id']}", json={"niche": "Varejo", "description": "", "website": "https://x.com"})
    assert r.json()["niche"] == "Varejo" and "description" not in r.json() and r.json()["website"] == "https://x.com"
    assert dona.patch(f"/api/companies/{c['id']}", json={"cnpj": "1"}).status_code == 400
    assert dona.put(f"/api/companies/{c['id']}/photo", files={"file": ("l.jpg", JPEG, "image/jpeg")}).status_code == 200
    assert dona.get(f"/api/companies/{c['id']}").json()["has_photo"] is True
    assert dona.get(f"/api/companies/{c['id']}/photo").content == JPEG
    assert dona.put(f"/api/companies/{c['id']}/photo",
                    files={"file": ("l.gif", b"GIF89a..", "image/gif")}).status_code == 400
    stranger = env.client()
    signup(stranger, "z@gmail.com", "Z", "10000000009")
    assert stranger.patch(f"/api/companies/{c['id']}", json={"niche": "x"}).status_code == 403
    assert stranger.put(f"/api/companies/{c['id']}/photo",
                        files={"file": ("l.jpg", JPEG, "image/jpeg")}).status_code == 403
    assert stranger.delete(f"/api/companies/{c['id']}").status_code == 403
    assert dona.delete(f"/api/companies/{c['id']}/photo").status_code == 204
    assert dona.get(f"/api/companies/{c['id']}/photo").status_code == 404
    assert dona.delete(f"/api/companies/{c['id']}").status_code == 204 and dona.get("/api/companies/mine").json() == []


# ---------------------------------------------------------------- vagas dependem da empresa
def test_vaga_exige_empresa_e_permissao(env, dona):
    body = {"name": "Dev", "description": "d"}
    assert dona.post("/api/vacancies", json=body).json()["message"].startswith("Escolha a empresa da vaga")
    assert dona.post("/api/vacancies", json={**body, "companyId": 999}).status_code == 404
    c = make_company(dona)
    r = dona.post("/api/vacancies", json={**body, "companyId": c["id"]})
    assert r.status_code == 201 and r.json()["company_id"] == c["id"] and r.json()["company_name"] == "Acme"
    assert dona.get(f"/api/companies/{c['id']}").json()["vacancies"] == 1
    # uma empresa tem n vagas, e o mesmo nome pode existir em empresas diferentes
    assert dona.post("/api/vacancies", json={**body, "name": "Dev 2", "companyId": c["id"]}).status_code == 201
    assert dona.post("/api/vacancies", json={**body, "companyId": c["id"]}).status_code == 409
    other = env.client()
    signup(other, "o@gmail.com", "O", "10000000003")
    c2 = make_company(other, "Outra", OTHER_CNPJ, "Saúde")
    assert other.post("/api/vacancies", json={**body, "companyId": c2["id"]}).status_code == 201
    assert other.post("/api/vacancies", json={**body, "name": "Dev 3", "companyId": c["id"]}).status_code == 403
    assert len(dona.get("/api/vacancies", params={"companyId": c["id"]}).json()) == 2
    assert len(dona.get("/api/vacancies").json()) == 3


def test_so_quem_gerencia_ve_created_by_e_applicants(env, dona):
    c = make_company(dona)
    v = dona.post("/api/vacancies", json={"companyId": c["id"], "name": "Dev", "description": "d"}).json()
    assert "applicants" in v and "created_by" in v
    other = env.client()
    signup(other, "o@gmail.com", "O", "10000000003")
    seen = other.get(f"/api/vacancies/{v['id']}").json()
    assert "applicants" not in seen and "created_by" not in seen and seen["company_name"] == "Acme"


def test_excluir_a_empresa_leva_as_vagas_e_candidaturas(env, dona):
    c = make_company(dona)
    v = dona.post("/api/vacancies", json={"companyId": c["id"], "name": "Dev", "description": "d"}).json()
    candidate = env.client()
    signup(candidate, "c@gmail.com", "C", "10000000004")
    r = candidate.post("/api/resumes", data={"vacancyId": str(v["id"])}, files={"file": ("a.pdf", PDF)})
    assert r.status_code == 201
    assert dona.delete(f"/api/companies/{c['id']}").status_code == 204
    assert dona.get("/api/vacancies").json() == [] and candidate.get("/api/resumes/me").json() == []


# ---------------------------------------------------------------- equipe, convites e permissões
def test_convite_aceitar_e_recusar(env, dona):
    c = make_company(dona)
    func = env.client()
    signup(func, "func@gmail.com", "Func", "10000000005")
    r = invite(dona, c["id"], "func@gmail.com", ["vacancies"])
    assert r.status_code == 201 and r.json()["permissions"] == ["vacancies"] and r.json()["company_name"] == "Acme"
    assert invite(dona, c["id"], "func@gmail.com").status_code == 409  # já convidado
    assert invite(dona, c["id"], "fora@outlook.com").status_code == 400
    assert invite(dona, c["id"], "x@gmail.com", ["root"]).status_code == 400
    assert func.get("/api/notifications").json()["items"][0]["title"] == "Convite para uma empresa"
    assert func.get("/api/companies/mine").json() == []  # ainda não aceitou
    inv = func.get("/api/invitations/me").json()
    assert [i["company_name"] for i in inv] == ["Acme"]
    assert dona.get(f"/api/companies/{c['id']}/invitations").json()[0]["email"] == "func@gmail.com"
    assert func.get(f"/api/companies/{c['id']}/invitations").status_code == 403
    accepted = func.post(f"/api/invitations/{inv[0]['id']}/accept").json()
    assert accepted["my_permissions"] == ["vacancies"] and accepted["is_owner"] is False and accepted["members"] == 2
    assert func.get("/api/invitations/me").json() == []
    assert dona.get("/api/notifications").json()["items"][0]["title"] == "Convite aceito"
    assert invite(dona, c["id"], "func@gmail.com").status_code == 409  # já é da empresa
    # recusar
    other = env.client()
    signup(other, "r@gmail.com", "R", "10000000006")
    invite(dona, c["id"], "r@gmail.com")
    iid = other.get("/api/invitations/me").json()[0]["id"]
    assert other.post(f"/api/invitations/{iid}/decline").status_code == 204
    assert other.get("/api/companies/mine").json() == []


def test_convite_de_quem_ainda_nao_tem_conta_vale_depois_do_cadastro(env, dona):
    c = make_company(dona)
    assert invite(dona, c["id"], "novo@gmail.com", ["resumes"]).status_code == 201
    novo = env.client()
    signup(novo, "novo@gmail.com", "Novo", "10000000007")
    assert novo.get("/api/invitations/me").json()[0]["permissions"] == ["resumes"]


def test_convite_so_vale_para_o_e_mail_convidado(env, dona):
    c = make_company(dona)
    invite(dona, c["id"], "alvo@gmail.com")
    intruder = env.client()
    signup(intruder, "intruso@gmail.com", "I", "10000000008")
    alvo = env.client()
    signup(alvo, "alvo@gmail.com", "Alvo", "10000000010")
    iid = alvo.get("/api/invitations/me").json()[0]["id"]
    assert intruder.post(f"/api/invitations/{iid}/accept").status_code == 404
    assert intruder.post(f"/api/invitations/{iid}/decline").status_code == 404
    assert intruder.get("/api/invitations/me").json() == []
    assert dona.delete(f"/api/companies/{c['id']}/invitations/{iid}").status_code == 204  # cancelar
    assert alvo.post(f"/api/invitations/{iid}/accept").status_code == 404


def test_permissoes_do_membro(env, dona):
    c = make_company(dona)
    cid = c["id"]
    func = join(env, dona, cid, "func@gmail.com", "Func", "10000000005", ["vacancies"])
    body = {"name": "Dev", "description": "d", "companyId": cid}
    assert func.post("/api/vacancies", json=body).status_code == 201  # tem a permissão
    assert func.get("/api/resumes").status_code == 403 and func.patch(f"/api/companies/{cid}", json={}).status_code == 403
    assert invite(func, cid, "x@gmail.com").status_code == 403  # sem `members`
    team = dona.get(f"/api/companies/{cid}/members").json()
    assert [m["owner"] for m in team] == [True, False] and team[1]["permissions"] == ["vacancies"]
    fid = team[1]["user_id"]
    assert func.get(f"/api/companies/{cid}/members").status_code == 200  # membro vê a equipe
    stranger = env.client()
    signup(stranger, "z@gmail.com", "Z", "10000000009")
    assert stranger.get(f"/api/companies/{cid}/members").status_code == 403
    # a dona muda as permissões: tira vagas, dá candidaturas
    r = dona.patch(f"/api/companies/{cid}/members/{fid}/permissions", json={"permissions": ["resumes"]})
    assert r.json()["permissions"] == ["resumes"]
    assert func.post("/api/vacancies", json={**body, "name": "Dev 2"}).status_code == 403
    assert func.get("/api/resumes").status_code == 200
    assert dona.patch(f"/api/companies/{cid}/members/{fid}/permissions", json={"permissions": ["x"]}).status_code == 400


def test_ninguem_concede_o_que_nao_tem_e_a_dona_e_intocavel(env, dona):
    c = make_company(dona)
    cid = c["id"]
    gerente = join(env, dona, cid, "ger@gmail.com", "Ger", "10000000011", ["members", "vacancies"])
    novo = env.client()
    signup(novo, "n@gmail.com", "N", "10000000012")
    assert invite(gerente, cid, "n@gmail.com", ["vacancies"]).status_code == 201
    assert invite(gerente, cid, "n2@gmail.com", ["resumes"]).status_code == 403  # o gerente não tem `resumes`
    assert invite(gerente, cid, "n3@gmail.com", ["company"]).status_code == 403
    team = dona.get(f"/api/companies/{cid}/members").json()
    owner_id, ger_id = team[0]["user_id"], team[1]["user_id"]
    assert gerente.patch(f"/api/companies/{cid}/members/{owner_id}/permissions",
                         json={"permissions": []}).status_code == 403  # a dona não muda
    assert gerente.patch(f"/api/companies/{cid}/members/{ger_id}/permissions",
                         json={"permissions": ["members", "vacancies", "company"]}).status_code == 403  # nem a si
    assert gerente.delete(f"/api/companies/{cid}/members/{owner_id}").status_code == 403
    assert dona.delete(f"/api/companies/{cid}/members/{owner_id}").status_code == 403
    assert gerente.delete(f"/api/companies/{cid}").status_code == 403  # só a dona exclui


def test_remover_membro_e_sair_da_empresa(env, dona):
    c = make_company(dona)
    cid = c["id"]
    a = join(env, dona, cid, "a@gmail.com", "A", "10000000013", ["vacancies"])
    b = join(env, dona, cid, "b@gmail.com", "B", "10000000014")
    team = {m["email"]: m["user_id"] for m in dona.get(f"/api/companies/{cid}/members").json()}
    assert a.delete(f"/api/companies/{cid}/members/{team['b@gmail.com']}").status_code == 403  # sem `members`
    assert dona.delete(f"/api/companies/{cid}/members/{team['b@gmail.com']}").status_code == 204
    assert b.get("/api/companies/mine").json() == []
    assert a.delete(f"/api/companies/{cid}/members/{team['a@gmail.com']}").status_code == 204  # saiu sozinho
    assert a.post("/api/vacancies", json={"name": "Dev", "description": "d", "companyId": cid}).status_code == 403
    assert dona.delete(f"/api/companies/{cid}/members/{team['b@gmail.com']}").status_code == 404
    assert dona.get(f"/api/companies/{cid}").json()["members"] == 1


# ---------------------------------------------------------------- candidaturas da empresa
@pytest.mark.llm
def test_funcionario_com_permissao_analisa_as_candidaturas_da_empresa(env, dona):
    c = make_company(dona)
    cid = c["id"]
    v = dona.post("/api/vacancies", json={"companyId": cid, "name": "Dev", "description": "d"}).json()
    rh = join(env, dona, cid, "rh@gmail.com", "RH", "10000000015", ["resumes"])
    semperm = join(env, dona, cid, "sp@gmail.com", "SP", "10000000016")
    cand = env.client()
    signup(cand, "c@gmail.com", "C", "10000000004")
    rid = cand.post("/api/resumes", data={"vacancyId": str(v["id"])}, files={"file": ("a.pdf", PDF)}).json()["id"]
    # quem tem `resumes` é avisado, quem não tem não
    assert rh.get("/api/notifications").json()["items"][0]["title"] == "Nova candidatura"
    assert dona.get("/api/notifications").json()["unread"] >= 1
    assert [n for n in semperm.get("/api/notifications").json()["items"] if n["title"] == "Nova candidatura"] == []
    assert [r["id"] for r in rh.get("/api/resumes").json()] == [rid]
    assert rh.get(f"/api/resumes/{rid}").status_code == 200 and rh.get(f"/api/resumes/{rid}/file").content == PDF
    assert semperm.get("/api/resumes").status_code == 403 and semperm.get(f"/api/resumes/{rid}").status_code == 403
    assert rh.get("/api/resumes", params={"vacancyId": v["id"]}).status_code == 200
    # mover de etapa: só aprovados
    assert rh.patch(f"/api/resumes/{rid}/stage", json={"stage": "Entrevista"}).status_code == 422
    import asyncio
    asyncio.run(env.container.analyze.execute(rid))
    assert rh.patch(f"/api/resumes/{rid}/stage", json={"stage": "Entrevista"}).json()["stage"] == "Entrevista"
    assert semperm.patch(f"/api/resumes/{rid}/stage", json={"stage": "Contratado"}).status_code == 403


def test_empresa_nao_enxerga_candidaturas_de_outra(env, dona):
    c1 = make_company(dona)
    v1 = dona.post("/api/vacancies", json={"companyId": c1["id"], "name": "Dev", "description": "d"}).json()
    rival = env.client()
    signup(rival, "rival@gmail.com", "Rival", "10000000017")
    make_company(rival, "Rival SA", OTHER_CNPJ, "Varejo")
    cand = env.client()
    signup(cand, "c@gmail.com", "C", "10000000004")
    rid = cand.post("/api/resumes", data={"vacancyId": str(v1["id"])}, files={"file": ("a.pdf", PDF)}).json()["id"]
    assert rival.get("/api/resumes").json() == []
    assert rival.get(f"/api/resumes/{rid}").status_code == 403
    assert rival.get("/api/resumes", params={"vacancyId": v1["id"]}).status_code == 403
    assert rival.patch(f"/api/resumes/{rid}/stage", json={"stage": "Entrevista"}).status_code == 403
    assert rival.put(f"/api/vacancies/{v1['id']}/photo", files={"file": ("f.jpg", JPEG)}).status_code == 403
    assert rival.delete(f"/api/vacancies/{v1['id']}").status_code == 403
    assert rival.patch(f"/api/vacancies/{v1['id']}", json={"name": "X"}).status_code == 403


def test_admin_do_sistema_pode_tudo_em_qualquer_empresa(env, dona, admin):
    c = make_company(dona)
    assert admin.get(f"/api/companies/{c['id']}").json()["my_permissions"]  # admin vê todas as permissões
    assert admin.post("/api/vacancies", json={"companyId": c["id"], "name": "Dev", "description": "d"}).status_code == 201
    assert admin.patch(f"/api/companies/{c['id']}", json={"niche": "Outro"}).status_code == 200
    assert admin.get(f"/api/companies/{c['id']}/members").status_code == 403  # a equipe é só de quem faz parte
    assert admin.delete(f"/api/companies/{c['id']}").status_code == 204
