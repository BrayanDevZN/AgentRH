import pytest

from service.chat_window import ChatWindow


class FakeCache:
    def __init__(self):
        self.data = {}

    async def cache_list_get(self, key):
        return self.data.get(key)

    async def cache_list_set(self, key, items, ttl):
        self.data[key] = list(items)

    async def cache_evict(self, *keys):
        for key in keys:
            self.data.pop(key, None)


class FakeChat:
    def __init__(self, user, assistant):
        self.user_message, self.assistant_message = user, assistant


class FakeChats:
    def __init__(self, rows=()):
        self.rows = list(rows)

    async def find_last(self, conversation_id, limit):
        return self.rows[-limit:]


@pytest.mark.asyncio
async def test_janela_guarda_so_as_5_ultimas():
    window = ChatWindow(FakeCache(), FakeChats())
    for i in range(8):
        last = await window.push(1, f"u{i}", f"a{i}")
    assert [t["user"] for t in last] == ["u3", "u4", "u5", "u6", "u7"]
    assert await window.get(1) == last


@pytest.mark.asyncio
async def test_janela_e_refeita_do_banco_quando_a_chave_some():
    chats = FakeChats(FakeChat(f"u{i}", f"a{i}") for i in range(7))
    window = ChatWindow(FakeCache(), chats)
    assert [t["user"] for t in await window.get(2)] == ["u2", "u3", "u4", "u5", "u6"]
    await window.clear(2)
    assert await window.get(3) == [] and len(await window.get(2)) == 5
