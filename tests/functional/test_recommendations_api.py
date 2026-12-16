import asyncio
import json

import pytest

from tests.functional.conftest import signup
from tests.integration.test_adapters import pdf_with_text
from tests.support import PDF

CV = pdf_with_text("Desenvolvedor Python com experiencia em FastAPI e Postgres")


def save(client, content=CV, title="Python"):
    r = client.post("/api/saved-resumes", data={"title": title},
                    files={"file": ("cv.pdf", content, "application/pdf")})
    assert r.status_code == 201, r.text
    return r.json()["id"]


def recommend(client, saved_id, apply_all=False):
    """Os eventos do stream, na ordem."""
    r = client.post("/api/recommendations",
                    data={"savedResumeId": str(saved_id), "applyToAll": "true" if apply_all else "false"})
    assert r.status_code == 200, r.text
    assert r.headers["content-type"].startswith("application/x-ndjson") and r.headers["x-accel-buffering"] == "no"
    return [json.loads(line) for line in r.text.splitlines()]


def found(events):
    return [v for e in events if e["type"] == "results" for v in e["vacancies"]]


def index(env, vacancy):
    env.container.vector.vacancy_vector_store.points[vacancy["id"]] = (vacancy["name"], vacancy["description"])


def make_vacancy(env, admin, company, name, description="FastAPI Postgres Python"):
    r = admin.post("/api/vacancies", json={"companyId": company["id"], "name": name, "description": description})
    assert r.status_code == 201, r.text
    index(env, r.json())
    return r.json()


class FakeAgent:
    """Responde conforme o nome da vaga, contando as chamadas e quantas rodaram ao mesmo tempo."""

    def __init__(self, answers=None):
        self.answers, self.calls, self.running, self.peak = answers or {}, 0, 0, 0

    async def respond(self, user_input, prompts=()):
        self.calls += 1
        self.running += 1
        self.peak = max(self.peak, self.running)
        await asyncio.sleep(0.01)
        self.running -= 1
        title = user_input.split("Title: ")[1].split("\n")[0]
        return self.answers.get(title, "match")


def use(env, agent):
    env.container.recommendation_service.agent = agent
    return agent


def test_precisa_de_um_curriculo_salvo_do_proprio_candidato(env, ana):
    assert ana.post("/api/recommendations", data={}).status_code == 400
    assert ana.post("/api/recommendations", data={"savedResumeId": "999"}).status_code == 404
    rid = save(ana)
    bia = env.client()
    assert signup(bia, "bia@gmail.com", "Bia", "98765432100").status_code == 201
    assert bia.post("/api/recommendations", data={"savedResumeId": str(rid)}).status_code == 404
    assert env.client().post("/api/recommendations", data={"savedResumeId": str(rid)}).status_code == 401


def test_curriculo_sem_texto(ana):
    r = ana.post("/api/recommendations", data={"savedResumeId": str(save(ana, PDF))})
    assert r.status_code == 422


@pytest.mark.llm
def test_so_saem_as_aprovadas_em_lotes_de_dois(env, admin, ana, company):
    ids = {name: make_vacancy(env, admin, company, name)["id"] for name in ("A", "B", "C", "D", "E")}
    agent = use(env, FakeAgent({"B": "no_match", "D": "no_match"}))
    events = recommend(ana, save(ana))
    assert {v["id"] for v in found(events)} == {ids["A"], ids["C"], ids["E"]}
    assert [e["done"] for e in events if e["type"] == "results"] == [2, 4, 5]
    assert agent.calls == 5 and agent.peak == 2
    assert events[-1] == {"type": "done", "sent": 0, "failed": 0, "unevaluated": 0, "cached": False}
    assert ana.get("/api/resumes/me").json() == []  # sem applyToAll, nada é enviado


@pytest.mark.llm
def test_cache_evita_chamar_a_ia_de_novo(env, admin, ana, company):
    make_vacancy(env, admin, company, "A")
    agent = use(env, FakeAgent())
    rid = save(ana)
    first, again = recommend(ana, rid), recommend(ana, rid)
    assert agent.calls == 1 and again[-1]["cached"] is True
    assert [v["id"] for v in found(again)] == [v["id"] for v in found(first)]


@pytest.mark.llm
def test_nenhuma_aprovada_tambem_fica_no_cache(env, admin, ana, company):
    make_vacancy(env, admin, company, "A")
    agent = use(env, FakeAgent({"A": "no_match"}))
    rid = save(ana)
    assert found(recommend(ana, rid)) == []
    assert recommend(ana, rid)[-1]["cached"] is True and agent.calls == 1


@pytest.mark.llm
def test_erro_da_ia_nao_vai_para_o_cache(env, admin, ana, company):
    make_vacancy(env, admin, company, "A")
    b = make_vacancy(env, admin, company, "B")
    agent = use(env, FakeAgent({"A": "talvez"}))
    rid = save(ana)
    events = recommend(ana, rid)
    assert [v["id"] for v in found(events)] == [b["id"]] and events[-1]["unevaluated"] == 1
    assert agent.calls == 4  # três tentativas na A e uma na B
    assert recommend(ana, rid)[-1]["cached"] is False


@pytest.mark.llm
def test_enviar_para_as_aprovadas(env, admin, ana, company):
    a = make_vacancy(env, admin, company, "A")
    make_vacancy(env, admin, company, "B")
    use(env, FakeAgent({"B": "no_match"}))
    rid = save(ana)
    events = recommend(ana, rid, apply_all=True)
    assert events[-1]["sent"] == 1 and [v["status"] for v in found(events)] == ["sent"]
    assert [r["vacancy_id"] for r in ana.get("/api/resumes/me").json()] == [a["id"]]
    assert len(env.analysis.sent) == 1
    # do cache: o status é conferido na hora, sem duplicar
    again = recommend(ana, rid, apply_all=True)
    assert [v["status"] for v in found(again)] == ["already"] and again[-1]["sent"] == 0


@pytest.mark.llm
@pytest.mark.llm
def test_vaga_apagada_do_banco_nao_aparece(env, admin, ana, company):
    ok = make_vacancy(env, admin, company, "A")
    env.container.vector.vacancy_vector_store.points[999] = ("Fantasma", "Python Postgres")  # sobrou no Qdrant
    assert [v["id"] for v in found(recommend(ana, save(ana)))] == [ok["id"]]
