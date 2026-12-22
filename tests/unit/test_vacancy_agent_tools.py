from types import SimpleNamespace

import exceptions as ex
from repository.database.models import User
from service.tools.vacancies import vacancy_tools

ACTOR = User(id=1, email="a@gmail.com")


class FakeVacancies:
    async def manageable(self, actor, id_):
        if id_ != 1:
            raise ex.Forbidden("Você não pode gerenciar as vagas dessa empresa.")
        return SimpleNamespace(id=id_, name="Dev")

    def __init__(self, *companies):
        self.companies = [SimpleNamespace(id=i, name=n) for i, n in enumerate(companies or ["Acme"], 1)]

    async def my_companies(self, actor):
        return self.companies

    async def view(self, vacancy):
        return SimpleNamespace(applicants=3, company_name="Acme")


class FakePending:
    def __init__(self):
        self.actions = []

    async def put(self, conversation_id, actions):
        self.actions = list(actions)


async def test_so_pede_permissao_para_vaga_que_a_pessoa_gerencia():
    pending = FakePending()
    tools = {t.name: t for t in vacancy_tools(FakeVacancies(), None, pending, ACTOR, 9, [])}
    out = await tools["delete_vacancies"].ainvoke({"items": [{"vacancy_id": 2}, {"vacancy_id": 1}]})
    assert "Error for 2" in out and "3 candidatura" in out
    assert [(a["action"], a["vacancy_id"]) for a in pending.actions] == [("delete", 1)]


async def test_com_varias_empresas_precisa_dizer_qual():
    pending = FakePending()
    for said, asked in (("apaga a vaga Dev", 0), ("apaga a vaga Dev da acme", 1)):
        built = vacancy_tools(FakeVacancies("Acme", "Beta"), None, pending, ACTOR, 9, [], said)
        out = await {t.name: t for t in built}["delete_vacancies"].ainvoke({"items": [{"vacancy_id": 1}]})
        assert ("Qual empresa?" in out) == (not asked) and len(pending.actions) == asked
