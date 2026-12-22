from service.tools import ask_user_tool
from service.tools.ask import INTRO


async def test_cartao_guarda_as_perguntas():
    form: list[dict] = []
    tool = ask_user_tool(form)
    out = await tool.ainvoke({"questions": [{"question": "Cor?", "type": "single", "options": ["Azul", "Verde"]},
                                            {"question": "Projetos?", "type": "text"}]})
    assert out == INTRO and tool.return_direct
    assert [q["type"] for q in form] == ["single", "text"]


async def test_escolha_sem_opcoes_e_recusada():
    form: list[dict] = []
    out = await ask_user_tool(form).ainvoke({"questions": [{"question": "Cor?", "type": "single", "options": ["Azul"]}]})
    assert out.startswith("Error:") and form == []
