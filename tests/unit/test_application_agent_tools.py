from types import SimpleNamespace

from repository.database.models import User
from service.tools.applications import application_tools

ACTOR = User(id=1, email="a@gmail.com")


class FakeSaved:
    async def list(self, actor):
        return [SimpleNamespace(id=1, title="Dev"), SimpleNamespace(id=2, title="Dados")]


class FakeVacancies:
    async def get(self, id_):
        vacancy = SimpleNamespace(id=id_, name="Dev", is_expired=lambda now: False)
        return SimpleNamespace(vacancy=vacancy, company_name="Acme")

    async def find(self, id_):
        return SimpleNamespace(id=id_, name="Dev")


class FakeApplications:
    def __init__(self):
        self.sent = []

    async def submit(self, actor, vacancy_id, file_name, content, saved_resume_id=None):
        self.sent.append((vacancy_id, saved_resume_id))

    async def list_mine(self, actor):
        return [SimpleNamespace(id=7, vacancy_id=5)]  # já candidatado à vaga 5


class FakePending:
    def __init__(self):
        self.actions = []

    async def put(self, conversation_id, actions):
        self.actions = list(actions)


def tools(applications, pending, said=""):
    built = application_tools(applications, FakeVacancies(), FakeSaved(), pending, ACTOR, 9, [], said)
    return {t.name: t for t in built}


async def test_candidatura_so_pede_permissao_com_o_curriculo_dito():
    applications, pending = FakeApplications(), FakePending()
    for said, resume, asked in (("quero a vaga Dev", 1, 0), ("envia o currículo Dados na vaga Dev", 2, 1)):
        built = tools(applications, pending, said)
        await built["create_applications"].ainvoke({"items": [{"vacancy_id": 6, "resume_id": resume}]})
        assert len(pending.actions) == asked and applications.sent == []


async def test_excluir_so_pede_permissao_e_so_das_proprias():
    pending = FakePending()
    out = await tools(FakeApplications(), pending)["delete_applications"].ainvoke(
        {"items": [{"application_id": 99}, {"application_id": 7}]})
    assert "Error for 99" in out
    assert [a["application_id"] for a in pending.actions] == [7]
