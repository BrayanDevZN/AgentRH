import pytest

from repository.database.models import ChatFile, ChatType
from service.tools import read_file_tool, search_memory_tool
from service.tools.files import PAGE_CHARS


class FakeFiles:
    def __init__(self, *files):
        self.files = {f.id: f for f in files}

    async def find_by_id(self, id_):
        return self.files.get(id_)


def file(id_, conversation_id, text="x" * 100, type_=ChatType.FILE):
    return ChatFile(id=id_, conversation_id=conversation_id, type=type_, file_name=f"f{id_}.pdf",
                    content_type="application/pdf", text=text)


@pytest.mark.asyncio
async def test_read_file_so_le_arquivo_da_conversa():
    tool = read_file_tool(FakeFiles(file(1, 10), file(2, 99)), conversation_id=10)
    assert "FILE f1.pdf" in await tool.ainvoke({"file_id": 1})
    assert "no such file" in await tool.ainvoke({"file_id": 2})  # de outra conversa
    assert "no such file" in await tool.ainvoke({"file_id": 3})  # não existe


@pytest.mark.asyncio
async def test_read_file_em_partes_e_imagem_sem_texto():
    long = file(1, 10, text="a" * (PAGE_CHARS + 50))
    tool = read_file_tool(FakeFiles(long, file(2, 10, text=None, type_=ChatType.IMAGE)), conversation_id=10)
    first = await tool.ainvoke({"file_id": 1})
    assert f"offset={PAGE_CHARS}" in first
    assert "more text" not in await tool.ainvoke({"file_id": 1, "offset": PAGE_CHARS})
    assert "no readable text" in await tool.ainvoke({"file_id": 2})


class FakeStore:
    def __init__(self, hits):
        self.hits, self.calls = hits, []

    async def query(self, text, user_id, conversation_id, limit=3, **kw):
        self.calls.append((user_id, conversation_id, limit))
        return self.hits


@pytest.mark.asyncio
async def test_memoria_filtra_por_pessoa_e_conversa_e_pula_a_janela():
    hits = [{"user": "oi", "assistant": "olá", "files": []},
            {"user": "meu cv", "assistant": "ok", "files": [{"id": 7, "name": "cv.pdf", "type": "file"}]}]
    store = FakeStore(hits)
    tool = search_memory_tool(store, user_id=5, conversation_id=9, window=[{"user": "oi", "assistant": "olá"}])
    out = await tool.ainvoke({"query": "currículo"})
    assert store.calls[0][:2] == (5, 9)  # a IA não escolhe a pessoa nem a conversa
    assert "meu cv" in out and "id=7" in out and "olá" not in out
