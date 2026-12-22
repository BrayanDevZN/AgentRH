"""Consulta de CEP no ViaCEP (gratuito, sem chave): devolve rua, bairro, cidade e estado do CEP.

`ZipCodes.lookup` devolve `None` quando o CEP não existe e levanta ServiceUnavailable se o ViaCEP não responde (a vaga
não deve passar sem a conferência). Os resultados ficam em memória, porque um CEP quase nunca muda.
"""

from __future__ import annotations

from dataclasses import dataclass

import httpx

import exceptions as ex
from logs import log as _log

log = _log.getChild("zipcodes")

VIACEP_URL = "https://viacep.com.br/ws"
MAX_CACHED = 2000


@dataclass(frozen=True)
class Address:
    zip_code: str  # 12345-678
    street: str | None
    neighborhood: str | None
    city: str
    state: str
    ibge_id: int | None


def digits(raw: str | None) -> str:
    value = "".join(ch for ch in str(raw or "") if ch.isdigit())
    if len(value) != 8:
        raise ex.Invalid("O CEP precisa ter 8 dígitos.")
    return value


class ZipCodes:
    def __init__(self, url: str = VIACEP_URL, transport: httpx.AsyncBaseTransport | None = None):
        self.url = url.rstrip("/")
        self._client = httpx.AsyncClient(timeout=10, transport=transport)
        self._found: dict[str, Address | None] = {}

    async def close(self) -> None:
        await self._client.aclose()

    async def lookup(self, raw: str) -> Address | None:
        code = digits(raw)
        if code in self._found:
            return self._found[code]
        try:
            response = await self._client.get(f"{self.url}/{code}/json/")
            if response.status_code == 400:  # CEP em formato que o ViaCEP não aceita
                address = None
            else:
                response.raise_for_status()
                data = response.json()
                address = None if data.get("erro") else Address(
                    f"{code[:5]}-{code[5:]}", data.get("logradouro") or None, data.get("bairro") or None,
                    data["localidade"], data["uf"], int(data["ibge"]) if str(data.get("ibge") or "").isdigit() else None)
        except (httpx.HTTPError, ValueError, KeyError, TypeError) as e:
            log.error("Não foi possível consultar o CEP %s no ViaCEP: %r", code, e)
            raise ex.ServiceUnavailable("Não foi possível consultar o CEP agora.") from e
        if len(self._found) >= MAX_CACHED:
            self._found.clear()
        self._found[code] = address
        log.info("CEP %s: %s", code, "encontrado" if address else "não existe")
        return address
