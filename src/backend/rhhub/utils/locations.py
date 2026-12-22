"""Cidades brasileiras pela API de localidades do IBGE (oficial, gratuita, sem chave).

`Locations` baixa a lista dos municípios uma vez e guarda em memória (refaz depois de `ttl` segundos). A busca e a
validação rodam sobre essa lista, sem acento e sem diferenciar maiúsculas, então o IBGE só precisa estar no ar na
primeira vez. Se a lista não puder ser baixada e ainda não houver cópia, levanta ServiceUnavailable; havendo uma
cópia antiga, continua com ela.
"""

from __future__ import annotations

import asyncio
import time
import unicodedata
from dataclasses import dataclass

import httpx

import exceptions as ex
from logs import log as _log

log = _log.getChild("locations")

IBGE_URL = "https://servicodados.ibge.gov.br/api/v1/localidades/municipios"
TTL = 7 * 24 * 3600  # os municípios quase não mudam
STATES = frozenset("AC AL AP AM BA CE DF ES GO MA MT MS MG PA PB PR PE PI RJ RN RS RO RR SC SP SE TO".split())


def state(raw: str | None) -> str:
    """A sigla do estado em maiúsculas, ou ex.Invalid."""
    value = (raw or "").strip().upper()
    if value not in STATES:
        raise ex.Invalid("Estado inválido. Use a sigla, por exemplo SP.")
    return value


@dataclass(frozen=True)
class City:
    id: int
    name: str
    state: str  # sigla (SP, RJ...)

    @property
    def label(self) -> str:
        return f"{self.name}, {self.state}"


def normalize(text: str) -> str:
    """Minúsculas, sem acento e com os espaços organizados."""
    plain = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode()
    return " ".join(plain.lower().split())


class Locations:
    def __init__(self, url: str = IBGE_URL, ttl: int = TTL, transport: httpx.AsyncBaseTransport | None = None,
                 clock=time.monotonic):
        self.url, self.ttl, self.clock = url, ttl, clock
        self._client = httpx.AsyncClient(timeout=15, transport=transport)
        self._cities: list[tuple[str, City]] = []  # (nome normalizado, cidade)
        self._loaded_at: float | None = None
        self._lock = asyncio.Lock()

    async def close(self) -> None:
        await self._client.aclose()

    async def _load(self) -> list[tuple[str, City]]:
        async with self._lock:
            fresh = self._loaded_at is not None and self.clock() - self._loaded_at < self.ttl
            if fresh:
                return self._cities
            try:
                response = await self._client.get(self.url)
                response.raise_for_status()
                cities = [City(int(m["id"]), m["nome"], m["microrregiao"]["mesorregiao"]["UF"]["sigla"])
                          for m in response.json() if m.get("microrregiao")]
            except (httpx.HTTPError, ValueError, KeyError, TypeError) as e:
                if self._cities:
                    log.warning("IBGE indisponível (%r): mantida a lista em memória", e)
                    return self._cities
                log.error("Não foi possível baixar os municípios do IBGE: %r", e)
                raise ex.ServiceUnavailable("Não foi possível consultar as cidades agora.") from e
            if not cities:
                log.error("O IBGE devolveu uma lista de municípios vazia")
                raise ex.ServiceUnavailable("Não foi possível consultar as cidades agora.")
            self._cities = sorted(((normalize(c.name), c) for c in cities), key=lambda item: item[0])
            self._loaded_at = self.clock()
            log.info("Municípios do IBGE carregados: %d", len(cities))
            return self._cities

    async def search(self, term: str, limit: int = 10) -> list[City]:
        """Cidades cujo nome começa com o texto (as que só contêm o texto vêm depois). 'São Paulo, SP' também vale:
        o que vem depois da vírgula filtra o estado."""
        name, _, state = term.partition(",")
        name, state = normalize(name), state.strip().upper()
        if not name:
            return []
        starts, contains = [], []
        for key, city in await self._load():
            if state and city.state != state:
                continue
            if key.startswith(name):
                starts.append(city)
            elif name in key:
                contains.append(city)
        return (starts + contains)[:limit]

    async def validate(self, raw: str) -> City:
        """A cidade que o texto indica, ou ex.Invalid. Sem o estado, o nome precisa ser único no país
        (ex.: 'Santa Helena' existe em vários estados: peça 'Santa Helena, SC')."""
        name, _, state = raw.partition(",")
        wanted, state = normalize(name), state.strip().upper()
        if not wanted:
            raise ex.Invalid("Informe a cidade.")
        found = [c for key, c in await self._load() if key == wanted and (not state or c.state == state)]
        if not found:
            log.info("Cidade não encontrada: %r", raw)
            raise ex.Invalid(f"Não encontramos a cidade '{raw.strip()}'. Use o formato Cidade, UF (ex.: São Paulo, SP).")
        if len(found) > 1:
            options = ", ".join(c.label for c in found[:5])
            raise ex.Invalid(f"Há mais de uma cidade com esse nome ({options}). Informe a sigla do estado.")
        return found[0]
