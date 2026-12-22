from service.results import ResultMemory, remember
from service.tools.results import read_results_tool


class FakeCache:
    def __init__(self):
        self.data = {}

    async def get(self, key):
        return self.data.get(key)

    async def set(self, key, value, ttl):
        self.data[key] = value


async def test_guarda_id_e_resumo_na_ordem_em_que_apareceram():
    seen: list[dict] = []
    for id_, name in ((3, "Dev"), (8, "Dados"), (3, "Dev")):
        remember(seen, "vacancy", id_, name)
    memory = ResultMemory(FakeCache())
    await memory.add(1, seen)
    out = await read_results_tool(memory, 1).ainvoke({})
    assert "1. vacancy id=3: Dev" in out and "2. vacancy id=8: Dados" in out and "3." not in out
