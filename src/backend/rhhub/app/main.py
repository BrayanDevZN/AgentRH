"""A API: rotas sob /api, filtros, erros padronizados e o ciclo de vida do container.

Subir: `uvicorn app.main:app`
"""

from __future__ import annotations

from contextlib import asynccontextmanager

from fastapi import FastAPI

from config.settings import Settings
from logs import log as _log

from . import handlers, middleware
from .container import Container
from .cookies import Cookies
from .routes import ROUTERS

log = _log.getChild("app.main")


def create_app(settings: Settings | None = None, container: Container | None = None,
               start_container: bool = True) -> FastAPI:
    """`container` e `start_container=False` servem aos testes, que trocam peças e sobem só o que precisam."""
    settings = settings or Settings.from_env()
    c = container or Container(settings)

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        if start_container:
            await c.start(migrate=True)  # só a API: duas cópias ao mesmo tempo colidiriam
        yield
        await c.close()

    app = FastAPI(title="RhHub", docs_url="/api/docs", openapi_url="/api/openapi.json", redoc_url=None,
                  lifespan=lifespan)
    app.state.container = c
    app.state.cookies = Cookies(settings.secure_cookies, settings.cookie_same_site)

    handlers.install(app)
    middleware.install(app, settings, c)
    for router in ROUTERS:
        app.include_router(router)
    log.info("API montada: %d grupo(s) de rotas", len(ROUTERS))
    return app


app = create_app()
