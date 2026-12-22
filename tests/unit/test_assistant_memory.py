import json

import pytest

import exceptions as ex
from consumers.messages import parse_chat, parse_chat_vector
from repository.database.models import ChatType
from repository.vector.chat import memory_text
from topics import KafkaTopics


def test_troca_vira_json_para_o_vetor():
    text = memory_text("oi", "olá, tudo bem?")
    assert json.loads(text) == {"user": "oi", "assistant": "olá, tudo bem?"}


def test_mensagem_da_troca():
    assert parse_chat('{"conversationId": 1, "userId": 2, "user": "oi", "assistant": "olá"}') == (
        1, 2, "oi", "olá", ChatType.TEXT, [])
    assert parse_chat('{"conversationId": 1, "userId": 2, "type": "image", "user": "x", "assistant": "y"}')[4] == ChatType.IMAGE
    assert parse_chat('{"conversationId": 1, "userId": 2, "user": "x", "assistant": "y", "fileIds": [3, "4"]}')[5] == [3, 4]
    for bad in ('{"conversationId": 1}', '{"conversationId": 1, "userId": 2, "user": 3, "assistant": "x"}', "nada",
                '{"conversationId": 1, "userId": 2, "type": "video", "user": "a", "assistant": "b"}',
                '{"conversationId": 1, "userId": 2, "user": "a", "assistant": "b", "fileIds": 3}'):
        with pytest.raises(ex.Invalid):
            parse_chat(bad)


def test_aviso_de_indexacao_da_troca():
    assert parse_chat_vector('{"action": "upsert", "chatId": 5}') == ("upsert", 5)
    with pytest.raises(ex.Invalid):
        parse_chat_vector('{"action": "outra", "chatId": 5}')


def test_topicos_do_assistente():
    topics = KafkaTopics()
    assert topics.chat == "chat.save" and topics.chat_vector == "chat.vector"
    assert "chat.save.DLT" in topics.all and "chat.vector.DLT" in topics.all
