import asyncio
from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy import update

import exceptions as ex
from agent import load_prompt
from repository.database.models import Vacancy
from tests.integration.test_adapters import docx_with_text, pdf_with_text
from tests.support import PDF

JPEG = b"\xff\xd8\xff\xe0" + b"x" * 40


def apply(client, vacancy_id, content=PDF, name="cv.pdf"):
    return client.post("/api/resumes", data={"vacancyId": str(vacancy_id)}, files={"file": (name, content,
                                                                                         "application/pdf")})


def test_vaga_so_a_descricao_e_obrigatoria_e_nome_unico(admin, company):
    cid = company["id"]
    assert admin.post("/api/vacancies", json={"companyId": cid, "name": "A"}).status_code == 400
    r = admin.post("/api/vacancies", json={"companyId": cid, "name": "A", "description": "d"})
    assert r.status_code == 201 and r.json()["stages"] == ["Triagem", "Entrevista", "Contratado"]
    assert "requirements" not in r.json() and r.json()["applicants"] == 0
    assert admin.post("/api/vacancies", json={"companyId": cid, "name": "A", "description": "outra"}).status_code == 409


def test_candidato_nao_ve_created_by_nem_applicants(admin, ana, vacancy):
    assert "created_by" in admin.get(f"/api/vacancies/{vacancy['id']}").json()
    seen = ana.get(f"/api/vacancies/{vacancy['id']}").json()
    assert "created_by" not in seen and "applicants" not in seen and seen["name"] == "Dev Python"
    assert ana.get("/api/vacancies/999").status_code == 404
    assert ana.get("/api/vacancies/abc").status_code == 400


def test_editar_vaga_limpar_campos_e_conflito_de_nome(admin, vacancy):
    vid = vacancy["id"]
    admin.post("/api/vacancies", json={"companyId": vacancy["company_id"], "name": "Outra", "description": "d"})
    assert admin.patch(f"/api/vacancies/{vid}", json={"name": "Outra"}).status_code == 409
    assert admin.patch(f"/api/vacancies/{vid}", json={"description": " "}).status_code == 400
    r = admin.patch(f"/api/vacancies/{vid}", json={"requirements": "", "responsibilities": "Código"}).json()
    assert "requirements" not in r and r["responsibilities"] == "Código" and r["name"] == "Dev Python"


def test_expiracao_da_vaga(admin, ana, vacancy):
    past = (datetime.now(timezone.utc) - timedelta(days=1)).isoformat()
    assert admin.patch(f"/api/vacancies/{vacancy['id']}", json={"expiresAt": past}).status_code == 400
    assert admin.patch(f"/api/vacancies/{vacancy['id']}", json={"expiresAt": "amanhã"}).status_code == 400
    soon = (datetime.now(timezone.utc) + timedelta(days=1)).isoformat().replace("+00:00", "Z")
    assert admin.patch(f"/api/vacancies/{vacancy['id']}", json={"expiresAt": soon}).json()["expires_at"]
    assert admin.patch(f"/api/vacancies/{vacancy['id']}", json={"expiresAt": ""}).json().get("expires_at") is None


def test_vaga_encerrada_nao_recebe_candidaturas(env, admin, ana, vacancy):
    async def expire():  # força a expiração direto no banco (a API só aceita data futura)
        past = datetime.now(timezone.utc) - timedelta(hours=1)
        async with env.container.database.session() as session:
            await session.execute(update(Vacancy).values(expires_at=past))
        await env.container.cache.cache_evict_prefix("cache:vacancy:")

    asyncio.run(expire())
    assert apply(ana, vacancy["id"]).status_code == 422


def test_etapas_da_vaga(admin, vacancy):
    vid = vacancy["id"]
    r = admin.patch(f"/api/vacancies/{vid}", json={"stages": ["Teste técnico", "RH", "teste técnico"]}).json()
    assert r["stages"] == ["Triagem", "Teste técnico", "RH"]
    assert admin.patch(f"/api/vacancies/{vid}", json={"stages": ["x" * 41]}).status_code == 400


def test_foto_da_vaga(admin, ana, vacancy):
    vid = vacancy["id"]
    assert ana.get(f"/api/vacancies/{vid}/photo").status_code == 404
    assert ana.put(f"/api/vacancies/{vid}/photo", files={"file": ("f.jpg", JPEG, "image/jpeg")}).status_code == 403
    assert admin.put(f"/api/vacancies/{vid}/photo", files={"file": ("f.jpg", JPEG, "image/jpeg")}).status_code == 200
    assert admin.put(f"/api/vacancies/{vid}/photo", files={"file": ("f.svg", b"<svg/>", "image/svg+xml")}).status_code == 400
    r = ana.get(f"/api/vacancies/{vid}/photo")
    assert r.content == JPEG and r.headers["cache-control"] == "private, max-age=300"
    assert ana.get(f"/api/vacancies/{vid}").json()["has_photo"] is True
    assert admin.delete(f"/api/vacancies/{vid}/photo").status_code == 204
    assert ana.get(f"/api/vacancies/{vid}").json()["has_photo"] is False


def test_candidatura_valida_o_conteudo_e_so_uma_por_vaga(env, ana, admin, vacancy):
    vid = vacancy["id"]
    assert apply(ana, vid, b"MZ nao sou documento").json()["message"] == "O currículo precisa ser PDF ou DOCX."
    assert apply(ana, vid, b"").status_code == 400
    assert apply(ana, vid, PDF + b"x" * (5 * 1024 * 1024)).json()["message"] == "O currículo pode ter no máximo 5 MB."
    assert apply(ana, 999).status_code == 404
    assert ana.post("/api/resumes", data={"vacancyId": "abc"}, files={"file": ("a.pdf", PDF)}).status_code == 400
    r = apply(ana, vid, name="../../etc/curriculo.pdf")
    assert r.status_code == 201 and r.json()["status"] == "pending" and r.json()["stage"] == "Triagem"
    assert r.json()["file_name"] == "curriculo.pdf" and r.json()["content_type"] == "application/pdf"
    assert apply(ana, vid).json()["message"] == "Você já se candidatou a essa vaga."
    assert env.analysis.sent == [(r.json()["id"],)]  # a análise foi para a fila
    assert admin.get(f"/api/vacancies/{vid}").json()["applicants"] == 1  # o cache foi invalidado


def test_falha_do_kafka_nao_impede_o_envio(env, ana, vacancy):
    env.analysis.fail = True
    r = apply(ana, vacancy["id"])
    assert r.status_code == 201 and r.json()["status"] == "pending"  # fica pending: o consumer reenfileira


def test_acesso_as_candidaturas(env, ana, admin, vacancy):
    rid = apply(ana, vacancy["id"]).json()["id"]
    other = env.client()
    from tests.functional.conftest import signup
    signup(other, "bia@gmail.com", "Bia", "99999999999")
    assert other.get(f"/api/resumes/{rid}").status_code == 403
    assert other.get(f"/api/resumes/{rid}/file").status_code == 403
    assert other.delete(f"/api/resumes/{rid}").status_code == 403
    assert other.get("/api/resumes/me").json() == []
    assert [r["id"] for r in admin.get("/api/resumes").json()] == [rid]
    assert admin.get("/api/resumes", params={"status": "recuse"}).json() == []
    assert admin.get("/api/resumes", params={"status": "talvez"}).status_code == 400
    f = ana.get(f"/api/resumes/{rid}/file")
    assert f.content == PDF and f.headers["content-type"] == "application/pdf"
    assert "attachment" in f.headers["content-disposition"] and "cv.pdf" in f.headers["content-disposition"]
    assert admin.get(f"/api/resumes/{rid}").status_code == 200
    assert ana.delete(f"/api/resumes/{rid}").status_code == 204
    assert admin.get(f"/api/resumes/{rid}").status_code == 404


def run_analysis(env, resume_id):
    asyncio.run(env.container.analyze.execute(resume_id))


@pytest.mark.llm
def test_fluxo_completo_da_analise_ate_o_aviso(env, ana, admin, vacancy):
    rid = apply(ana, vacancy["id"], pdf_with_text("Engenheira Python")).json()["id"]
    run_analysis(env, rid)
    r = ana.get(f"/api/resumes/{rid}").json()
    assert r["status"] == "aproved" and r["reason"].startswith("Resultado da sua candidatura")
    (resume_id, message), = [(a[0], a[1]) for a in env.emails.sent]
    assert resume_id == rid and message.to == "ana@gmail.com" and message.type == "html"
    inbox = ana.get("/api/notifications").json()
    assert inbox["unread"] == 1 and inbox["items"][0]["title"] == "Aprovado na triagem"
    assert inbox["items"][0]["link"] == "/candidaturas"
    run_analysis(env, rid)  # a mesma mensagem duas vezes: avisa uma só
    assert len(env.emails.sent) == 1
    assert admin.get("/api/notifications").json()["items"][0]["title"] == "Nova candidatura"


@pytest.mark.llm
def test_analise_de_docx_e_de_arquivo_ilegivel(env, ana, vacancy):
    rid = apply(ana, vacancy["id"], docx_with_text("Analista"), "cv.docx").json()
    assert rid["content_type"].endswith("wordprocessingml.document") and rid["file_name"] == "cv.docx"
    run_analysis(env, rid["id"])
    assert ana.get(f"/api/resumes/{rid['id']}").json()["status"] == "aproved"
    broken = env.client()
    from tests.functional.conftest import signup
    signup(broken, "bia@gmail.com", "Bia", "99999999999")
    r2 = apply(broken, vacancy["id"], b"%PDF-1.4 corrompido").json()
    run_analysis(env, r2["id"])  # arquivo ilegível não derruba o job: a IA recebe um aviso
    assert broken.get(f"/api/resumes/{r2['id']}").json()["status"] == "aproved"


@pytest.mark.llm
def test_email_nao_enfileirado_devolve_para_pending(env, ana, vacancy):
    rid = apply(ana, vacancy["id"]).json()["id"]
    env.emails.fail = True
    with pytest.raises(RuntimeError):
        run_analysis(env, rid)
    r = ana.get(f"/api/resumes/{rid}").json()
    assert r["status"] == "pending" and r["reason"] is None  # a repetição do job analisa de novo
    env.emails.fail = False
    run_analysis(env, rid)
    assert ana.get(f"/api/resumes/{rid}").json()["status"] == "aproved"


@pytest.mark.llm
def test_ia_fora_do_formato_mantem_pending(env, ana, vacancy):
    class BadAi:
        async def respond(self, user_input, prompts=()):
            return "resposta sem o formato"

    env.container.analyze.agent = BadAi()
    rid = apply(ana, vacancy["id"]).json()["id"]
    with pytest.raises(ex.Unprocessable):
        run_analysis(env, rid)
    assert ana.get(f"/api/resumes/{rid}").json()["status"] == "pending" and env.emails.sent == []


@pytest.mark.llm
def test_resposta_invalida_volta_ao_comeco_e_gera_outra(env, ana, vacancy):
    inputs = []
    answers = iter([
        "aproved | Professional subject text | <!DOCTYPE html><html><body>...</body></html>",  # copiou o modelo
        "aproved | Assunto | <html><body>Olá mundo</body></html>",                            # sem DOCTYPE
        "aproved | Seu currículo avançou | <!DOCTYPE html><html><body>Parabéns, você avançou</body></html>",
    ])

    class FlakyAi:
        async def respond(self, user_input, prompts=()):
            inputs.append(user_input)
            return next(answers)

    env.container.analyze.agent = FlakyAi()
    rid = apply(ana, vacancy["id"]).json()["id"]
    run_analysis(env, rid)
    assert len(inputs) == 3
    assert "FORMAT_ERROR_IN_YOUR_PREVIOUS_ANSWER" not in inputs[0]
    assert "FORMAT_ERROR_IN_YOUR_PREVIOUS_ANSWER" in inputs[1] and "placeholder" in inputs[1]
    assert "<!DOCTYPE html>" in inputs[2]
    r = ana.get(f"/api/resumes/{rid}").json()
    assert r["status"] == "aproved" and r["reason"].startswith("Seu currículo avançou")
    (_, message), = [(a[0], a[1]) for a in env.emails.sent]
    assert message.subject == "Seu currículo avançou"


@pytest.mark.llm
def test_ia_que_nunca_acerta_o_formato_para_depois_de_tres_tentativas(env, ana, vacancy):
    calls = []

    class BadAi:
        async def respond(self, user_input, prompts=()):
            calls.append(1)
            return "aproved | Professional subject text | <!DOCTYPE html><html><body>...</body></html>"

    env.container.analyze.agent = BadAi()
    rid = apply(ana, vacancy["id"]).json()["id"]
    with pytest.raises(ex.Unprocessable):
        run_analysis(env, rid)
    assert len(calls) == 3 and env.emails.sent == []


@pytest.mark.llm
def test_a_entrada_da_ia_leva_vaga_e_candidato(env, ana, vacancy):
    sent = []

    class SpyAi:
        async def respond(self, user_input, prompts=()):
            sent.append((user_input, prompts))
            return "recuse | Resultado | <!DOCTYPE html><html><body>Não foi desta vez</body></html>"

    env.container.analyze.agent = SpyAi()
    rid = apply(ana, vacancy["id"], pdf_with_text("Sou cozinheira")).json()["id"]
    run_analysis(env, rid)
    user, prompts = sent[0]
    assert "Role and mission" in load_prompt(*prompts)
    assert user.startswith("JOB_DESCRIPTION:\nTitle: Dev Python\nBackend\n\nREQUIREMENTS:\nFastAPI")
    assert "CANDIDATE_NAME: Ana" in user and "Sou cozinheira" in user
    assert ana.get(f"/api/resumes/{rid}").json()["status"] == "recuse"
    assert ana.get("/api/notifications").json()["items"][0]["title"] == "Resultado da triagem"


@pytest.mark.llm
def test_etapas_so_para_aprovados_e_avisa_o_candidato(env, ana, admin, vacancy):
    rid = apply(ana, vacancy["id"]).json()["id"]
    assert admin.patch(f"/api/resumes/{rid}/stage", json={"stage": "Entrevista"}).status_code == 422  # ainda pending
    run_analysis(env, rid)
    assert ana.patch(f"/api/resumes/{rid}/stage", json={"stage": "Entrevista"}).status_code == 403
    assert admin.patch(f"/api/resumes/{rid}/stage", json={"stage": " "}).status_code == 400
    assert admin.patch(f"/api/resumes/{rid}/stage", json={"stage": "Inexistente"}).status_code == 400
    r = admin.patch(f"/api/resumes/{rid}/stage", json={"stage": "entrevista"})
    assert r.json()["stage"] == "Entrevista"
    sent = [m for _, m in env.emails.sent]
    assert sent[-1].subject == "Sua candidatura para Dev Python: etapa Entrevista" and "Etapa 2 de 3" in sent[-1].content
    assert ana.get("/api/notifications").json()["items"][0]["title"] == "Sua candidatura avançou"
    count = len(env.emails.sent)
    assert admin.patch(f"/api/resumes/{rid}/stage", json={"stage": "Entrevista"}).status_code == 200
    assert len(env.emails.sent) == count  # mesma etapa: nada de e-mail repetido
    # uma etapa com candidatos não pode sair da vaga
    r = admin.patch(f"/api/vacancies/{vacancy['id']}", json={"stages": ["Contratado"]})
    assert r.status_code == 409 and "Entrevista" in r.json()["message"]


@pytest.mark.llm
def test_falha_no_email_da_etapa_nao_desfaz_a_mudanca(env, ana, admin, vacancy):
    rid = apply(ana, vacancy["id"]).json()["id"]
    run_analysis(env, rid)
    env.emails.fail = True
    assert admin.patch(f"/api/resumes/{rid}/stage", json={"stage": "Contratado"}).json()["stage"] == "Contratado"


def test_avisos_do_sino(env, ana, admin, vacancy):
    apply(ana, vacancy["id"])
    items = admin.get("/api/notifications").json()["items"]
    nid = items[0]["id"]
    assert ana.post(f"/api/notifications/{nid}/read").status_code == 404  # aviso de outro usuário
    assert admin.post(f"/api/notifications/{nid}/read").json() == {"status": True}
    assert admin.get("/api/notifications").json()["unread"] == 0
    assert admin.post("/api/notifications/read-all").status_code == 204
    assert admin.post("/api/notifications/abc/read").status_code == 400


def test_apagar_a_vaga_leva_as_candidaturas(env, ana, admin, vacancy):
    rid = apply(ana, vacancy["id"]).json()["id"]
    assert ana.delete(f"/api/vacancies/{vacancy['id']}").status_code == 403
    assert admin.delete(f"/api/vacancies/{vacancy['id']}").status_code == 204
    assert admin.get(f"/api/resumes/{rid}").status_code == 404 and admin.get("/api/vacancies").json() == []
