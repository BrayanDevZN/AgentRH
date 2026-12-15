"""Tipos e atalhos de coluna compartilhados pelos models (funcionam em PostgreSQL e SQLite)."""

from __future__ import annotations

from datetime import datetime, timezone
from enum import Enum

from sqlalchemy import BigInteger, CheckConstraint, DateTime, Enum as SAEnum, Integer, func
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy.types import TypeDecorator

# BIGINT no PostgreSQL; no SQLite só INTEGER PRIMARY KEY vira autoincremento.
BigId = BigInteger().with_variant(Integer(), "sqlite")

IMAGE_TYPES = ("image/jpeg", "image/png", "image/webp")


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class UtcDateTime(TypeDecorator):
    """Sempre grava em UTC e sempre devolve datetime com fuso (o SQLite perde o fuso)."""

    impl = DateTime(timezone=True)
    cache_ok = True

    def process_bind_param(self, value: datetime | None, dialect):
        if value is None:
            return None
        if value.tzinfo is None:
            value = value.replace(tzinfo=timezone.utc)
        return value.astimezone(timezone.utc)

    def process_result_value(self, value: datetime | None, dialect):
        if value is None:
            return None
        return value.replace(tzinfo=timezone.utc) if value.tzinfo is None else value.astimezone(timezone.utc)


def enum_type(enum: type[Enum], length: int, name: str) -> SAEnum:
    """Enum guardado como texto, com CHECK dos valores (nome da constraint: ck_<tabela>_<name>)."""
    return SAEnum(enum, native_enum=False, length=length, create_constraint=True, name=name,
                  validate_strings=True, values_callable=lambda e: [m.value for m in e])


def image_type_check() -> CheckConstraint:
    values = ", ".join(f"'{t}'" for t in IMAGE_TYPES)
    return CheckConstraint(f"content_type IN ({values})", name="type")


def created_at() -> Mapped[datetime]:
    return mapped_column(UtcDateTime, default=utcnow, server_default=func.now())


def updated_at() -> Mapped[datetime]:
    return mapped_column(UtcDateTime, default=utcnow, onupdate=utcnow, server_default=func.now())
