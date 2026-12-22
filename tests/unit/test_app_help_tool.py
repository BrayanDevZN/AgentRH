from repository.database.models import User
from service.tools.help import app_help_tool


async def test_texto_e_cartao_so_das_telas_permitidas():
    cards: list[dict] = []
    tool = app_help_tool(User(id=1, email="a@gmail.com"), None, cards)
    out = await tool.ainvoke({"topics": ["create_company", "manage_users"]})
    assert "Cadastrar empresa" in out and "Gerenciar usuários" in out
    assert [c["path"] for c in cards] == ["/empresas"]
