from tests.integration.test_adapters import pdf_with_text
from tests.support import PDF

CV = pdf_with_text("Desenvolvedor Python com experiencia em FastAPI e Postgres")


def recommend(client, content=CV, apply_all=False, name="cv.pdf"):
    return client.post("/api/recommendations", data={"applyToAll": "true" if apply_all else "false"},
                       files={"file": (name, content, "application/pdf")})


def index(env, vacancy):
    env.container.vector.vacancy_vector_store.points[vacancy["id"]] = (vacancy["name"], vacancy["description"])


def make_vacancy(admin, company, name, description):
    r = admin.post("/api/vacancies", json={"companyId": company["id"], "name": name, "description": description})
    assert r.status_code == 201, r.text
    return r.json()


def test_devolve_as_vagas_mais_parecidas_em_ordem(env, admin, ana, company):
    python = make_vacancy(admin, company, "Dev Python", "FastAPI Postgres Python")
    cozinha = make_vacancy(admin, company, "Cozinheiro", "Fogao panela receita")
    index(env, python)
    index(env, cozinha)
    r = recommend(ana)
    assert r.status_code == 200, r.text
    body = r.json()
    assert [v["id"] for v in body["vacancies"]] == [python["id"]]  # a de cozinha nem aparece
    assert body["vacancies"][0]["status"] == "open" and body["vacancies"][0]["score"] > 0
    assert body["vacancies"][0]["company_name"] == company["name"] and body["sent"] == 0
    assert ana.get("/api/resumes/me").json() == []  # sem applyToAll, nada é enviado


def test_enviar_para_todas_cria_as_candidaturas(env, admin, ana, company):
    a = make_vacancy(admin, company, "Dev Python", "FastAPI Postgres Python")
    b = make_vacancy(admin, company, "Dev Backend", "Python Postgres")
    index(env, a)
    index(env, b)
    body = recommend(ana, apply_all=True).json()
    assert body["sent"] == 2 and body["failed"] == 0 and {v["status"] for v in body["vacancies"]} == {"sent"}
    assert {r["vacancy_id"] for r in ana.get("/api/resumes/me").json()} == {a["id"], b["id"]}
    assert len(env.analysis.sent) == 2  # cada candidatura foi para a fila de análise
    # de novo: já candidatado, não duplica
    again = recommend(ana, apply_all=True).json()
    assert again["sent"] == 0 and {v["status"] for v in again["vacancies"]} == {"already"}


def test_vaga_encerrada_e_vaga_apagada_do_banco_nao_aparecem(env, admin, ana, company):
    ok = make_vacancy(admin, company, "Dev Python", "FastAPI Postgres Python")
    index(env, ok)
    env.container.vector.vacancy_vector_store.points[999] = ("Fantasma", "Python Postgres")  # sobrou no Qdrant
    assert [v["id"] for v in recommend(ana).json()["vacancies"]] == [ok["id"]]


def test_curriculo_invalido_e_sem_login(env, ana):
    assert recommend(ana, b"MZ nao sou documento").json()["message"] == "O currículo precisa ser PDF ou DOCX."
    assert recommend(ana, PDF).status_code == 422  # PDF sem texto
    assert recommend(env.client()).status_code == 401


def test_recomenda_a_partir_de_um_curriculo_salvo(env, admin, ana, company):
    python = make_vacancy(admin, company, "Dev Python", "FastAPI Postgres Python")
    index(env, python)
    saved = ana.post("/api/saved-resumes", data={"title": "Python"}, files={"file": ("cv.pdf", CV, "application/pdf")})
    rid = saved.json()["id"]
    r = ana.post("/api/recommendations", data={"savedResumeId": str(rid), "applyToAll": "true"})
    assert r.status_code == 200, r.text
    assert [v["status"] for v in r.json()["vacancies"]] == ["sent"] and r.json()["sent"] == 1
    assert ana.get("/api/resumes/me").json()[0]["file_name"] == "cv.pdf"


def test_curriculo_salvo_de_outra_pessoa_nao_serve_para_recomendar(env, ana):
    from tests.functional.conftest import signup
    rid = ana.post("/api/saved-resumes", data={"title": "A"}, files={"file": ("cv.pdf", CV, "application/pdf")}).json()["id"]
    bia = env.client()
    assert signup(bia, "bia@gmail.com", "Bia", "98765432100").status_code == 201
    assert bia.post("/api/recommendations", data={"savedResumeId": str(rid)}).status_code == 404
    assert bia.post("/api/recommendations", data={}).status_code == 400
