"""Mensagens de voz do assistente: detecta o áudio (pelo conteúdo) e o transcreve em texto.

A transcrição usa o endpoint `/audio/transcriptions` da API da OpenAI, que a OpenAI, a Groq e vários servidores locais
(faster-whisper-server, LocalAI...) falam. Prioridade: TRANSCRIPTION_BASE_URL > OPENAI_API_KEY > GROQ_API_KEY > LLM_BASE_URL (LM Studio e Ollama não transcrevem).

    transcriber = build_transcriber(settings)
    texto = await transcriber.transcribe(conteudo, "voz.webm", "audio/webm")
"""

from __future__ import annotations

import httpx

import exceptions as ex
from config.settings import Settings
from logs import log as _log

log = _log.getChild("audio")

MAX_AUDIO_BYTES = 10 * 1024 * 1024
OPENAI_MODEL = "whisper-1"
GROQ_MODEL = "whisper-large-v3-turbo"
NO_KEY = "sem-chave"
MAX_ERROR_CHARS = 300
UNAVAILABLE = "Não foi possível transcrever o áudio agora. Tente de novo ou escreva a mensagem."
FIXED_TRANSCRIPT = "Transcrição fixa de teste do áudio."


def detect_audio(content: bytes | None) -> str | None:
    """O tipo do áudio vem da assinatura do arquivo (WebM, Ogg, WAV, MP3, M4A/MP4 ou FLAC), nunca do que o cliente
    declarou. None se não for áudio."""
    if not content or len(content) < 12:
        return None
    if content[:4] == b"\x1a\x45\xdf\xa3":
        return "audio/webm"
    if content[:4] == b"OggS":
        return "audio/ogg"
    if content[:4] == b"RIFF" and content[8:12] == b"WAVE":
        return "audio/wav"
    if content[:4] == b"fLaC":
        return "audio/flac"
    if content[:3] == b"ID3" or (content[0] == 0xFF and content[1] & 0xE0 == 0xE0):
        return "audio/mpeg"
    if content[4:8] == b"ftyp":
        return "audio/mp4"
    return None


def extension(content_type: str) -> str:
    return {"audio/webm": "webm", "audio/ogg": "ogg", "audio/wav": "wav", "audio/flac": "flac", "audio/mpeg": "mp3",
            "audio/mp4": "m4a"}.get(content_type, "bin")


class Transcriber:
    enabled = True

    def __init__(self, base_url: str, api_key: str, model: str, timeout: float = 60.0,
                 transport: httpx.AsyncBaseTransport | None = None):
        self.url = f"{base_url.rstrip('/')}/audio/transcriptions"
        self.api_key, self.model = api_key, model
        self._client = httpx.AsyncClient(timeout=timeout, transport=transport)

    async def transcribe(self, content: bytes, file_name: str, content_type: str) -> str:
        """O texto falado no áudio. Vazio quando não há fala."""
        headers = {"Authorization": f"Bearer {self.api_key or NO_KEY}"}
        files = {"file": (file_name, content, content_type)}
        try:
            response = await self._client.post(self.url, headers=headers, data={"model": self.model,
                                                                                 "response_format": "json"},
                                               files=files)
        except httpx.HTTPError as e:
            log.error("Transcrição: falha de rede em %s: %r", self.url, e)
            raise ex.ServiceUnavailable(UNAVAILABLE) from e
        if response.status_code >= 400:
            hint = (" O servidor não tem o endpoint de transcrição (LM Studio e Ollama não têm): defina "
                    "TRANSCRIPTION_BASE_URL ou uma chave da OpenAI ou da Groq." if response.status_code in (404, 405)
                    else "")
            log.error("Transcrição: %s respondeu %d: %s.%s", self.url, response.status_code,
                      response.text[:MAX_ERROR_CHARS], hint)
            raise ex.ServiceUnavailable(UNAVAILABLE)
        try:
            text = str(response.json().get("text") or "").strip()
        except (ValueError, AttributeError) as e:
            log.error("Transcrição: resposta inválida de %s: %r", self.url, e)
            raise ex.ServiceUnavailable(UNAVAILABLE) from e
        log.info("Áudio transcrito: %d bytes, %d caracteres", len(content), len(text))
        return text

    async def close(self) -> None:
        await self._client.aclose()


class FixedTranscriber:
    """ENVIRONMENT=test: devolve sempre o mesmo texto, sem chamar a rede."""

    enabled = True

    async def transcribe(self, content: bytes, file_name: str, content_type: str) -> str:
        return FIXED_TRANSCRIPT

    async def close(self) -> None:
        return None


class DisabledTranscriber:
    """Nenhuma IA configurada: a aplicação sobe, mas áudio falha com ServiceUnavailable."""

    enabled = False

    async def transcribe(self, content: bytes, file_name: str, content_type: str) -> str:
        log.warning("Áudio recebido, mas a transcrição está desligada")
        raise ex.ServiceUnavailable("O envio de áudio não está disponível agora.")

    async def close(self) -> None:
        return None


def build_transcriber(settings: Settings):
    """test usa o texto fixo. Senão: TRANSCRIPTION_BASE_URL, depois OpenAI, Groq e, por último, LLM_BASE_URL. O
    servidor da IA fica por último porque muitos (LM Studio, Ollama) não transcrevem áudio. Sem nada, falha ao usar.
    TRANSCRIPTION_MODEL troca o modelo de voz."""
    ai = settings.ai
    chosen = ai.transcription_model.strip()
    if settings.is_test:
        return FixedTranscriber()
    if ai.transcription_base_url.strip():
        log.info("Transcrição: servidor em %s", ai.transcription_base_url.strip())
        return Transcriber(ai.transcription_base_url.strip(), ai.transcription_key.strip(), chosen or OPENAI_MODEL,
                           ai.timeout)
    if ai.openai_key.strip():
        log.info("Transcrição: OpenAI")
        return Transcriber(ai.openai_base_url, ai.openai_key.strip(), chosen or OPENAI_MODEL, ai.timeout)
    if ai.groq_key.strip():
        log.info("Transcrição: Groq")
        return Transcriber(ai.groq_base_url, ai.groq_key.strip(), chosen or GROQ_MODEL, ai.timeout)
    if ai.base_url.strip():
        log.info("Transcrição: servidor da IA em %s", ai.base_url.strip())
        return Transcriber(ai.base_url.strip(), ai.api_key.strip(), chosen or OPENAI_MODEL, ai.timeout)
    log.warning("Transcrição de áudio: desligada (faltam TRANSCRIPTION_BASE_URL, OPENAI_API_KEY, GROQ_API_KEY e LLM_BASE_URL)")
    return DisabledTranscriber()
