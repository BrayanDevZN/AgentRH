"""Decorator das operações: avisa no log quando a operação começa e quando termina (com o tempo), e quando falha."""

from __future__ import annotations

import functools
import time

import exceptions as ex


def operation(name: str | None = None):
    """Uso: `@operation()` sobre um método `async` de uma classe de operações (precisa de `self.log` e `self.entity`).

    Registra "Início", e depois "Fim" (com o tempo em ms) ou "Falhou" (com o motivo). O erro sempre sobe: os de negócio
    (AppException) como vieram, e os inesperados depois de registrados com o traceback.
    """

    def decorate(fn):
        label = name or fn.__name__

        @functools.wraps(fn)
        async def wrapper(self, *args, **kwargs):
            op = f"{self.entity}.{label}"
            started = time.perf_counter()
            self.log.info("Início: %s", op)
            try:
                result = await fn(self, *args, **kwargs)
            except ex.AppException as e:
                self.log.warning("Falhou: %s (%.0f ms): %s", op, (time.perf_counter() - started) * 1000, e.message)
                raise
            except Exception:
                self.log.exception("Falhou: %s (%.0f ms): erro inesperado", op, (time.perf_counter() - started) * 1000)
                raise
            self.log.info("Fim: %s (%.0f ms)", op, (time.perf_counter() - started) * 1000)
            return result

        return wrapper

    return decorate
