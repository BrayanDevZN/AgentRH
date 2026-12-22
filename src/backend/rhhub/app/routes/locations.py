"""Cidades do IBGE: a tela usa para sugerir e conferir o local."""

from __future__ import annotations

from fastapi import APIRouter

import exceptions as ex

from ..depends import Actor, Container

router = APIRouter(prefix="/api/locations")


@router.get("/cities")
async def cities(actor: Actor, c: Container, q: str = "", limit: int = 10):
    """As cidades cujo nome começa com `q` ('São Paulo, SP' filtra o estado). No máximo 20."""
    found = await c.cities.search(q, max(1, min(limit, 20)))
    return [{"id": city.id, "name": city.name, "state": city.state, "label": city.label} for city in found]


@router.get("/zip/{zip_code}")
async def zip_code(zip_code: str, actor: Actor, c: Container):
    """Rua, bairro, cidade e estado do CEP (ViaCEP). 404 se o CEP não existe."""
    found = await c.zip_codes.lookup(zip_code)
    if found is None:
        raise ex.NotFound("CEP não encontrado.")
    return {"zip_code": found.zip_code, "street": found.street, "neighborhood": found.neighborhood,
            "city": found.city, "state": found.state, "ibge_id": found.ibge_id}
