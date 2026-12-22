import httpx
import pytest

import exceptions as ex
from config.settings import Ai, Settings
from repository.database.models import ChatFile, ChatType, Conversation
from service.assistant import AssistantService, Turn
from utils.audio import (DisabledTranscriber, FixedTranscriber, Transcriber, build_transcriber, detect_audio,
                         extension)

WEBM = b"\x1a\x45\xdf\xa3" + b"\x00" * 20


def test_detecta_o_audio_pelo_conteudo():
    assert detect_audio(WEBM) == "audio/webm"
    assert detect_audio(b"OggS" + b"\x00" * 20) == "audio/ogg"
    assert detect_audio(b"RIFF\x00\x00\x00\x00WAVEfmt ") == "audio/wav"
    assert detect_audio(b"ID3" + b"\x00" * 20) == "audio/mpeg"
    assert detect_audio(b"\xff\xfb\x90\x00" + b"\x00" * 20) == "audio/mpeg"
    assert detect_audio(b"\x00\x00\x00\x20ftypM4A " + b"\x00" * 20) == "audio/mp4"
    assert detect_audio(b"fLaC" + b"\x00" * 20) == "audio/flac"
    for bad in (None, b"", b"%PDF-1.4 texto longo", b"\x89PNG\r\n\x1a\n" + b"\x00" * 8, b"curto"):
        assert detect_audio(bad) is None
    assert extension("audio/webm") == "webm" and extension("x") == "bin"


def test_escolhe_o_transcritor():
    assert isinstance(build_transcriber(Settings(environment="test")), FixedTranscriber)
    assert isinstance(build_transcriber(Settings()), DisabledTranscriber)

    def pick(ai):
        return build_transcriber(Settings(ai=ai))

    assert pick(Ai(groq_key="g")).model == "whisper-large-v3-turbo"
    assert pick(Ai(openai_key="k", groq_key="g")).model == "whisper-1"
    assert pick(Ai(base_url="http://x/v1/", transcription_model="small")).url == "http://x/v1/audio/transcriptions"
    # o servidor da IA (LM Studio) só vale se não houver outro: ele costuma não transcrever
    assert pick(Ai(base_url="http://x/v1", openai_key="k")).url == "https://api.openai.com/v1/audio/transcriptions"
    assert pick(Ai(base_url="http://x/v1", openai_key="k", transcription_base_url="http://v/v1")).url == \
        "http://v/v1/audio/transcriptions"
    assert pick(Ai(groq_key="g", transcription_model="outro")).model == "outro"


async def test_transcreve_pela_api():
    def handler(request: httpx.Request):
        assert request.url.path == "/v1/audio/transcriptions"
        assert request.headers["authorization"] == "Bearer k"
        assert b'name="model"' in request.content and b"whisper-1" in request.content
        return httpx.Response(200, json={"text": " Olá, tudo bem? "})

    client = Transcriber("https://api.test/v1", "k", "whisper-1", transport=httpx.MockTransport(handler))
    assert await client.transcribe(WEBM, "voz.webm", "audio/webm") == "Olá, tudo bem?"


async def test_transcricao_com_falha_vira_indisponivel():
    client = Transcriber("https://api.test/v1", "k", "m", transport=httpx.MockTransport(lambda r: httpx.Response(500)))
    with pytest.raises(ex.ServiceUnavailable):
        await client.transcribe(WEBM, "voz.webm", "audio/webm")
    with pytest.raises(ex.ServiceUnavailable):
        await DisabledTranscriber().transcribe(WEBM, "voz.webm", "audio/webm")


def test_troca_do_audio_guarda_a_transcricao_e_o_nome():
    file = ChatFile(id=4, conversation_id=1, type=ChatType.AUDIO, file_name="voz.webm", content_type="audio/webm",
                    content=WEBM, text="quero melhorar meu currículo")
    turn = Turn(Conversation(id=1, user_id=2, name="n"), "", ChatType.AUDIO, file, transcript=file.text)
    assert turn.stored == "quero melhorar meu currículo\n[áudio: voz.webm]"
    current = AssistantService._current(turn)
    assert "quero melhorar meu currículo" in current.content and "VOICE_MESSAGE" in current.content


class FakeFiles:
    def __init__(self):
        self.created = []

    async def create(self, file):
        file.id = len(self.created) + 1
        self.created.append(file)
        return file


class SilentTranscriber:
    async def transcribe(self, content, file_name, content_type):
        return "  "


def service(transcriber):
    svc = AssistantService(None, None, FakeFiles(), None, None, None, None, None, None, transcriber)
    return svc


async def test_audio_vira_arquivo_com_o_texto_falado():
    svc = service(FixedTranscriber())
    file = await svc._save_file(1, WEBM, "C:\\x\\voz.webm")
    assert file.type == ChatType.AUDIO and file.content_type == "audio/webm" and file.file_name == "voz.webm"
    assert file.text and svc.files.created == [file]


async def test_audio_sem_fala_ou_grande_demais_nao_e_gravado():
    svc = service(SilentTranscriber())
    with pytest.raises(ex.Unprocessable):
        await svc._save_file(1, WEBM, "voz.webm")
    with pytest.raises(ex.Invalid):
        await svc._save_file(1, WEBM + b"\x00" * (10 * 1024 * 1024), "voz.webm")
    assert svc.files.created == []
