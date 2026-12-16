import asyncio

from tests.functional.conftest import signup
from tests.integration.test_adapters import pdf_with_text
from tests.support import PDF

CV = pdf_with_text("Python FastAPI Backend developer")


def save(client, title="Python", content=CV):
    r = client.post("/api/saved-resumes", data={"title": title}, files={"file": ("cv.pdf", content, "application/pdf")})
    assert r.status_code == 201, r.text
    return r.json()["id"]


def index(env, saved_id, action="upsert"):
    """O consumer faria isso ao ler o aviso do Kafka."""
    asyncio.run(env.container.resume_indexing_service.execute(action, saved_id))


def test_salvar_e_apagar_avisam_o_kafka_em_segundo_plano(env, ana):
    rid = save(ana)
    ana.delete(f"/api/saved-resumes/{rid}")
    asyncio.run(asyncio.sleep(0))
    sent = [args for args in env.container.producer.resume_vector_publisher.sent]
    assert sent == [("upsert", rid), ("delete", rid)]


def test_indexar_e_remover_do_qdrant(env, ana):
    rid = save(ana)
    index(env, rid)
    assert asyncio.run(env.container.vector.resume_vector_store.ids()) == {rid}
    ana.delete(f"/api/saved-resumes/{rid}")
    index(env, rid, "delete")
    assert asyncio.run(env.container.vector.resume_vector_store.ids()) == set()


def test_curriculo_sem_texto_fica_fora_da_busca(env, ana):
    rid = save(ana, content=PDF)
    index(env, rid)
    assert asyncio.run(env.container.vector.resume_vector_store.ids()) == set()


def test_reconcile_acerta_o_qdrant(env, ana):
    rid = save(ana)
    assert asyncio.run(env.container.resume_indexing_service.reconcile()) == (1, 0)
    ana.delete(f"/api/saved-resumes/{rid}")
    assert asyncio.run(env.container.resume_indexing_service.reconcile()) == (0, 1)


def test_buscar_candidatos_para_a_vaga(env, admin, ana, vacancy):
    rid = save(ana)
    index(env, rid)
    r = admin.get("/api/candidates/search", params={"vacancyId": vacancy["id"]})
    assert r.status_code == 200
    (hit,) = r.json()
    assert hit["saved_resume_id"] == rid and hit["candidate_name"] == "Ana" and 0 < hit["score"] <= 1
    assert "email" not in hit


def test_busca_exige_permissao_na_empresa_da_vaga(env, ana, vacancy):
    assert ana.get("/api/candidates/search", params={"vacancyId": vacancy["id"]}).status_code == 403
    assert ana.get("/api/candidates/search").status_code == 400
    assert ana.get("/api/candidates/search", params={"vacancyId": "999"}).status_code == 404


def test_busca_esconde_quem_ja_se_candidatou(env, admin, ana, vacancy):
    rid = save(ana)
    index(env, rid)
    ana.post("/api/resumes", data={"vacancyId": str(vacancy["id"]), "savedResumeId": str(rid)})
    assert admin.get("/api/candidates/search", params={"vacancyId": vacancy["id"]}).json() == []


def test_ver_curriculo_abre_o_arquivo_e_mostra_o_conteudo(env, admin, ana):
    rid = save(ana)
    detail = admin.get(f"/api/candidates/{rid}").json()
    assert detail["title"] == "Python" and "FastAPI" in detail["content"] and detail["candidate_name"] == "Ana"
    f = admin.get(f"/api/candidates/{rid}/file")
    assert f.content == CV and f.headers["content-disposition"].startswith("inline")
    assert ana.get(f"/api/candidates/{rid}").status_code == 403
    assert admin.get("/api/candidates/999").status_code == 404


def test_convite_aceitar_vira_candidatura(env, admin, ana, vacancy):
    rid = save(ana)
    index(env, rid)
    r = admin.post("/api/vacancy-invitations", json={"vacancyId": vacancy["id"], "savedResumeId": rid})
    assert r.status_code == 201 and r.json()["status"] == "pending"
    invite_id = r.json()["id"]
    assert admin.post("/api/vacancy-invitations", json={"vacancyId": vacancy["id"], "savedResumeId": rid}).status_code == 409
    assert admin.get("/api/candidates/search", params={"vacancyId": vacancy["id"]}).json()[0]["invite_status"] == "pending"
    (mine,) = ana.get("/api/vacancy-invitations/me").json()
    assert mine["vacancy_name"] == "Dev Python" and mine["company_name"] == "Acme" and mine["resume_title"] == "Python"
    assert any(n["link"] == "/convites" for n in ana.get("/api/notifications").json()["items"])
    done = ana.post(f"/api/vacancy-invitations/{invite_id}/accept")
    assert done.status_code == 200 and done.json()["status"] == "accepted"
    (resume,) = ana.get("/api/resumes/me").json()
    assert resume["vacancy_id"] == vacancy["id"] and resume["status"] == "pending"
    assert ana.post(f"/api/vacancy-invitations/{invite_id}/decline").status_code == 422


def test_convite_recusado_e_isolamento(env, admin, ana, vacancy):
    rid = save(ana)
    invite_id = admin.post("/api/vacancy-invitations", json={"vacancyId": vacancy["id"], "savedResumeId": rid}).json()["id"]
    bia = env.client()
    assert signup(bia, "bia@gmail.com", "Bia", "98765432100").status_code == 201
    assert bia.post(f"/api/vacancy-invitations/{invite_id}/accept").status_code == 404
    assert bia.post("/api/vacancy-invitations", json={"vacancyId": vacancy["id"], "savedResumeId": rid}).status_code == 403
    assert ana.post(f"/api/vacancy-invitations/{invite_id}/decline").json()["status"] == "declined"
    assert ana.get("/api/resumes/me").json() == []


def test_aceitar_com_curriculo_apagado(env, admin, ana, vacancy):
    rid = save(ana)
    invite_id = admin.post("/api/vacancy-invitations", json={"vacancyId": vacancy["id"], "savedResumeId": rid}).json()["id"]
    ana.delete(f"/api/saved-resumes/{rid}")
    assert ana.post(f"/api/vacancy-invitations/{invite_id}/accept").status_code == 422
