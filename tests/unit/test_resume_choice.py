import pytest

from service.resume_choice import ResumeChooser, narrow


class TestNarrow:
    def test_negativo_sai_quando_ha_mistura(self):
        assert narrow([4.2, -3.0, 3.9]) == [0, 2]  # 3,9 está a 0,3 do melhor: empate

    def test_um_so_sobra_depois_dos_negativos(self):
        assert narrow([2.0, -1.0, -5.0]) == [0]

    def test_distancia_media_tira_os_distantes(self):
        assert narrow([5.0, 1.0, 0.5]) == [0]

    def test_so_negativas_desloca_e_mantem_o_melhor(self):
        assert narrow([-2.0, -6.0]) == [0]

    def test_empate_vai_todo_mundo_para_o_agente(self):
        assert narrow([3.1, 3.0]) == [0, 1]
        assert narrow([-1.0, -1.5]) == [0, 1]

    def test_nunca_devolve_vazio(self):
        assert narrow([-3.0, -3.0, -3.0]) == [0, 1, 2]


class FakeReranker:
    def __init__(self, scores):
        self.scores = scores

    async def score(self, pairs):
        return self.scores


class FakeAgent:
    def __init__(self, answers):
        self.answers, self.calls = list(answers), 0

    async def respond(self, user_input, prompts=()):
        self.calls += 1
        return self.answers.pop(0)


@pytest.mark.asyncio
async def test_reranker_decide_sem_chamar_o_agente():
    agent = FakeAgent([])
    chosen = await ResumeChooser(FakeReranker([5.0, 1.0]), agent).choose("vaga", [(10, "a"), (11, "b")])
    assert chosen == 10 and agent.calls == 0


@pytest.mark.asyncio
async def test_empate_chama_o_agente_e_repete_resposta_invalida():
    agent = FakeAgent(["talvez", "RESUME_11"])
    chosen = await ResumeChooser(FakeReranker([3.1, 3.0]), agent).choose("vaga", [(10, "a"), (11, "b")])
    assert chosen == 11 and agent.calls == 2


@pytest.mark.asyncio
async def test_sem_reranker_vai_direto_para_o_agente():
    agent = FakeAgent(["10"])
    assert await ResumeChooser(None, agent).choose("vaga", [(10, "a"), (11, "b")]) == 10
