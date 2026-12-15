from tests.functional.conftest import signup
from tests.support import PDF


def save(client, title="Meu CV", content=PDF, name="cv.pdf"):
    return client.post("/api/saved-resumes", data={"title": title}, files={"file": (name, content, "application/pdf")})


def test_salvar_listar_renomear_baixar_e_excluir(ana):
    assert ana.get("/api/saved-resumes").json() == []
    r = save(ana, "  Tecnologia  ")
    assert r.status_code == 201 and r.json()["title"] == "Tecnologia" and "file" not in r.json()
    rid = r.json()["id"]
    assert [x["id"] for x in ana.get("/api/saved-resumes").json()] == [rid]
    assert ana.patch(f"/api/saved-resumes/{rid}", json={"title": "Dev"}).json()["title"] == "Dev"
    assert ana.get(f"/api/saved-resumes/{rid}/file").content == PDF
    assert ana.delete(f"/api/saved-resumes/{rid}").status_code == 204
    assert ana.get("/api/saved-resumes").json() == []


def test_validacoes_do_curriculo_salvo(ana):
    assert save(ana, "   ").status_code == 400
    assert save(ana, "Texto", content=b"nao e pdf").status_code == 400
    assert save(ana, "A").status_code == 201
    assert save(ana, "A").status_code == 409  # nome repetido
    assert save(ana, "x" * 81).status_code == 400


def test_limite_de_curriculos_salvos(ana):
    for i in range(10):
        assert save(ana, f"CV {i}").status_code == 201
    assert save(ana, "CV 11").status_code == 422


def test_curriculo_de_outra_pessoa_nao_existe(env, ana):
    rid = save(ana).json()["id"]
    bia = env.client()
    assert signup(bia, "bia@gmail.com", "Bia", "98765432100").status_code == 201
    assert bia.get("/api/saved-resumes").json() == []
    assert bia.get(f"/api/saved-resumes/{rid}/file").status_code == 404
    assert bia.patch(f"/api/saved-resumes/{rid}", json={"title": "X"}).status_code == 404
    assert bia.delete(f"/api/saved-resumes/{rid}").status_code == 404


def test_candidatar_com_curriculo_salvo(env, ana, vacancy):
    rid = save(ana).json()["id"]
    r = ana.post("/api/resumes", data={"vacancyId": str(vacancy["id"]), "savedResumeId": str(rid)})
    assert r.status_code == 201 and r.json()["file_name"] == "cv.pdf" and r.json()["status"] == "pending"
    # a candidatura guarda a própria cópia: excluir o salvo não a afeta
    assert ana.delete(f"/api/saved-resumes/{rid}").status_code == 204
    assert ana.get(f"/api/resumes/{r.json()['id']}/file").content == PDF
    assert ana.post("/api/resumes", data={"vacancyId": str(vacancy["id"]), "savedResumeId": str(rid)}).status_code == 404


def test_nao_candidata_com_curriculo_salvo_de_outra_pessoa(env, ana, vacancy):
    rid = save(ana).json()["id"]
    bia = env.client()
    assert signup(bia, "bia@gmail.com", "Bia", "98765432100").status_code == 201
    r = bia.post("/api/resumes", data={"vacancyId": str(vacancy["id"]), "savedResumeId": str(rid)})
    assert r.status_code == 404
    assert bia.post("/api/resumes", data={"vacancyId": str(vacancy["id"])}).status_code == 400
