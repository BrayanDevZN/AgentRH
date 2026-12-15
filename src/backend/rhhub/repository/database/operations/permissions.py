"""Permissões de membro como texto 'a,b,c' (é assim que ficam nas tabelas)."""

from __future__ import annotations

from collections.abc import Iterable


def join_permissions(permissions: str | Iterable | None) -> str:
    """Texto ordenado e sem repetição. Aceita texto ('a,b') ou qualquer coleção de strings ou enums."""
    if permissions is None:
        return ""
    if isinstance(permissions, str):
        return ",".join(sorted({p.strip() for p in permissions.split(",") if p.strip()}))
    return ",".join(sorted({str(getattr(p, "value", p)).strip() for p in permissions if str(p).strip()}))
