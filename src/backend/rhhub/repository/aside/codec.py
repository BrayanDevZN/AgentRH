"""Converte models do ORM em JSON (para o Redis) e de volta.

`encode` guarda só as colunas já carregadas (as adiadas, como `file`, ficam de fora) e aceita `exclude` para deixar
colunas sensíveis fora. `decode` monta um model novo (sem sessão) com os valores nos tipos certos.
"""

from __future__ import annotations

import base64
import uuid
from datetime import datetime
from enum import Enum
from typing import Any

from sqlalchemy import DateTime, Enum as SAEnum, LargeBinary, Uuid, inspect
from sqlalchemy.types import TypeDecorator

import exceptions as ex
from logs import log as _log

log = _log.getChild("aside.codec")


def _encode_value(value: Any) -> Any:
    if value is None or isinstance(value, (bool, int, float, str)):
        return value
    if isinstance(value, Enum):
        return value.value
    if isinstance(value, datetime):
        return value.isoformat()
    if isinstance(value, uuid.UUID):
        return str(value)
    if isinstance(value, (bytes, bytearray)):
        return base64.b64encode(bytes(value)).decode("ascii")
    raise TypeError(f"tipo não serializável: {type(value).__name__}")


def _unwrap(sql_type):
    """O tipo de verdade da coluna: um TypeDecorator (UtcDateTime...) é aberto até chegar no tipo de baixo."""
    for _ in range(5):
        inner = getattr(sql_type, "impl_instance", None) if isinstance(sql_type, TypeDecorator) else None
        if inner is None:
            return sql_type
        sql_type = inner
    return sql_type


def _decode_value(column, value: Any) -> Any:
    """Devolve o valor no tipo da coluna. Decide pelo tipo do SQLAlchemy (e não por `python_type`, que os
    TypeDecorator e algumas versões não informam)."""
    if value is None:
        return None
    sql_type = _unwrap(column.type)
    if isinstance(sql_type, SAEnum):
        return sql_type.enum_class(value) if sql_type.enum_class is not None else value
    if isinstance(sql_type, DateTime):
        return value if isinstance(value, datetime) else datetime.fromisoformat(value)
    if isinstance(sql_type, Uuid):
        return value if isinstance(value, uuid.UUID) else uuid.UUID(value)
    if isinstance(sql_type, LargeBinary):
        return value if isinstance(value, (bytes, bytearray)) else base64.b64decode(value)
    return value


def encode(instance, exclude: tuple[str, ...] = ()) -> dict[str, Any]:
    """Colunas carregadas do model, em JSON. Levanta Unprocessable se algum valor não for serializável."""
    state = inspect(instance)
    out: dict[str, Any] = {}
    try:
        for attr in state.mapper.column_attrs:
            if attr.key in exclude or attr.key in state.unloaded:
                continue
            out[attr.key] = _encode_value(getattr(instance, attr.key))
    except TypeError as e:
        log.error("Não foi possível serializar %s: %s", type(instance).__name__, e)
        raise ex.Unprocessable(f"Não foi possível guardar {type(instance).__name__} no cache") from e
    return out


def decode(model, data: dict[str, Any]):
    """Model novo, sem sessão, com os valores de `data`. Levanta Unprocessable se o formato não bate."""
    if not isinstance(data, dict):
        raise ex.Unprocessable(f"Valor de cache inválido para {model.__name__}")
    columns = {attr.key: attr.columns[0] for attr in inspect(model).column_attrs}
    try:
        values = {key: _decode_value(columns[key], value) for key, value in data.items()}
        return model(**values)
    except (KeyError, TypeError, ValueError) as e:
        log.warning("Valor de cache incompatível com %s: %r", model.__name__, e)
        raise ex.Unprocessable(f"Valor de cache incompatível com {model.__name__}") from e
