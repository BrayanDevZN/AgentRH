import pytest

import exceptions as ex
from repository.database.models import ChatType, Conversation
from service import rules
from service.indexing import SaveChatService


def test_nome_da_conversa():
    assert rules.conversation_name("  Meu   currículo \n novo ") == "Meu currículo novo"
    for bad in (None, "", "   ", "x" * (rules.CONVERSATION_NAME_MAX + 1)):
        with pytest.raises(ex.Invalid):
            rules.conversation_name(bad)


def test_mensagem_do_chat():
    assert rules.chat_message("  oi  ") == "oi"
    assert rules.chat_message(None) == ""
    with pytest.raises(ex.Invalid):
        rules.chat_message("x" * (rules.CHAT_MESSAGE_MAX + 1))


class FakeConversations:
    def __init__(self, conversation=None):
        self.conversation = conversation

    async def find_by_id(self, id_):
        return self.conversation


class FakeChats:
    def __init__(self):
        self.created = []

    async def create(self, chat):
        chat.id = len(self.created) + 1
        self.created.append(chat)
        return chat


class FakeFiles:
    def __init__(self):
        self.attached = []

    async def attach(self, file_ids, conversation_id, chat_id):
        self.attached.append((file_ids, conversation_id, chat_id))


class FakeIndexing:
    def __init__(self):
        self.upserts = []

    def upsert(self, id_):
        self.upserts.append(id_)


def service(conversation):
    chats, files, indexing = FakeChats(), FakeFiles(), FakeIndexing()
    return SaveChatService(FakeConversations(conversation), chats, indexing, files), chats, files, indexing


@pytest.mark.asyncio
async def test_grava_a_troca_liga_os_anexos_e_pede_a_indexacao():
    svc, chats, files, indexing = service(Conversation(id=7, user_id=2, name="n"))
    await svc.execute(7, 2, "oi", "olá", ChatType.FILE, [9])
    assert [(c.user_message, c.assistant_message, c.type) for c in chats.created] == [("oi", "olá", ChatType.FILE)]
    assert files.attached == [([9], 7, 1)]
    assert indexing.upserts == [1]


@pytest.mark.asyncio
async def test_descarta_a_troca_de_conversa_apagada_ou_de_outra_pessoa():
    for conversation in (None, Conversation(id=7, user_id=3, name="n")):
        svc, chats, files, indexing = service(conversation)
        await svc.execute(7, 2, "oi", "olá")
        assert chats.created == [] and files.attached == [] and indexing.upserts == []
