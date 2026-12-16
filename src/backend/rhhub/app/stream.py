"""Resposta em NDJSON (um JSON por linha), usada pelas buscas com filtro da IA."""

from __future__ import annotations

import json
from collections.abc import AsyncIterator

from fastapi.responses import StreamingResponse

import exceptions as ex
from logs import log as _log

log = _log.getChild("app.stream")


def ndjson(events: AsyncIterator[dict], what: str) -> StreamingResponse:
    """Depois que o stream começa o status HTTP não muda mais: uma falha chega como evento `error`."""

    async def lines():
        try:
            async for event in events:
                yield json.dumps(event, ensure_ascii=False) + "\n"
        except Exception as e:  # noqa: BLE001 - o cliente precisa saber que a busca parou
            log.error("%s interrompida: %r", what, e, exc_info=e)
            message = e.message if isinstance(e, ex.AppException) and e.status < 500 else \
                "Não foi possível concluir a busca. Tente de novo."
            yield json.dumps({"type": "error", "message": message}, ensure_ascii=False) + "\n"

    # X-Accel-Buffering desliga o buffer do nginx, senão o front só receberia tudo no fim
    return StreamingResponse(lines(), media_type="application/x-ndjson",
                             headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})
