"""Servidor de transcrição do RhHub: faster-whisper atrás do endpoint da OpenAI (`POST /v1/audio/transcriptions`).

A API do RhHub chama este endpoint com o áudio (multipart: file, model) e lê o `text` da resposta. O modelo é um só,
carregado ao subir (WHISPER_MODEL); o campo `model` do pedido é aceito e ignorado.

Variáveis: WHISPER_MODEL (padrão small) · WHISPER_DEVICE (cpu) · WHISPER_COMPUTE_TYPE (int8) · WHISPER_LANGUAGE (pt;
vazio detecta sozinho) · WHISPER_CACHE (onde o modelo é baixado) · MAX_AUDIO_BYTES.
"""

from __future__ import annotations

import io
import logging
import os
from contextlib import asynccontextmanager

from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from faster_whisper import WhisperModel

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s transcription: %(message)s")
log = logging.getLogger("transcription")

MODEL_NAME = os.getenv("WHISPER_MODEL", "small")
DEVICE = os.getenv("WHISPER_DEVICE", "cpu")
COMPUTE_TYPE = os.getenv("WHISPER_COMPUTE_TYPE", "int8")
LANGUAGE = os.getenv("WHISPER_LANGUAGE", "pt").strip() or None
CACHE = os.getenv("WHISPER_CACHE", "/models")
MAX_BYTES = int(os.getenv("MAX_AUDIO_BYTES", str(25 * 1024 * 1024)))

state: dict[str, WhisperModel] = {}


@asynccontextmanager
async def lifespan(_: FastAPI):
    log.info("Carregando o modelo %s (%s, %s); na primeira vez ele é baixado", MODEL_NAME, DEVICE, COMPUTE_TYPE)
    state["model"] = WhisperModel(MODEL_NAME, device=DEVICE, compute_type=COMPUTE_TYPE, download_root=CACHE)
    log.info("Modelo pronto")
    yield
    state.clear()


app = FastAPI(title="RhHub transcription", lifespan=lifespan)


@app.get("/health")
def health():
    return {"status": "ok" if "model" in state else "loading"}


@app.post("/v1/audio/transcriptions")
def transcribe(file: UploadFile = File(...), model: str = Form(""), language: str = Form(""),
               response_format: str = Form("json")):
    if "model" not in state:
        raise HTTPException(503, "O modelo ainda está carregando.")
    content = file.file.read(MAX_BYTES + 1)
    if not content:
        raise HTTPException(400, "Áudio vazio.")
    if len(content) > MAX_BYTES:
        raise HTTPException(413, "Áudio grande demais.")
    try:
        segments, info = state["model"].transcribe(io.BytesIO(content), language=language.strip() or LANGUAGE,
                                                   vad_filter=True, beam_size=5)
        text = " ".join(segment.text.strip() for segment in segments).strip()
    except Exception as e:  # noqa: BLE001 - áudio corrompido ou formato que o decodificador não lê
        log.warning("Não foi possível transcrever (%d bytes): %r", len(content), e)
        raise HTTPException(422, "Não foi possível ler o áudio.") from e
    log.info("Transcrito: %d bytes, %.1fs, idioma %s, %d caracteres", len(content), info.duration, info.language,
             len(text))
    return {"text": text}
