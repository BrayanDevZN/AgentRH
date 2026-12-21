"""Histórico das buscas, gravado em segundo plano: a API publica uma mensagem com a busca inteira quando ela termina,
e o consumer grava tudo de uma vez."""

from __future__ import annotations

import exceptions as ex
from logs import log as _log
from repository.database.models import Search, SearchType

log = _log.getChild("service.search_history")


class SearchHistory:
    """Lado da API: lê o histórico e publica as buscas terminadas. Publicar é "melhor esforço": se o Kafka falhar, o
    erro vai para o log e a busca segue."""

    def __init__(self, publisher, search_aside, search_vacancy_aside, search_resume_aside):
        self.publisher, self.searches = publisher, search_aside
        self.items_of = {SearchType.VACANCY: search_vacancy_aside, SearchType.RESUME: search_resume_aside}

    async def find(self, user_id: int, type_: SearchType, source_id: int) -> Search | None:
        """A busca que já existe para esse currículo ou vaga."""
        return await self.searches.find_by_source(user_id, type_, source_id)

    async def list(self, user_id: int, type_: SearchType) -> list[Search]:
        return [s for s in await self.searches.find_by_user(user_id)
                if s.type == type_ and s.source_id is not None]

    async def get(self, user_id: int, type_: SearchType, search_id: int) -> Search:
        search = await self.searches.find_by_id(search_id)
        if search is None or search.user_id != user_id or search.type != type_ or search.source_id is None:
            log.warning("Usuário %s pediu a busca %s, que não é dele ou não existe", user_id, search_id)
            raise ex.NotFound("Busca não encontrada.")
        return search

    async def delete(self, user_id: int, type_: SearchType, search_id: int) -> None:
        """Apaga a busca (e os itens dela). Só a própria pessoa: busca de outro usuário é "não encontrada"."""
        search = await self.get(user_id, type_, search_id)
        await self.searches.delete_by_id(search.id)
        log.info("Busca %s apagada pelo usuário %s", search_id, user_id)

    async def items(self, search: Search) -> list:
        return await self.items_of[search.type].find_by_search(search.id)

    async def publish(self, user_id: int, type_: SearchType, source_id: int, items: list[dict]) -> None:
        try:
            await self.publisher.publish(user_id, type_.value, source_id, items)
        except ex.AppException as e:
            log.warning("Busca do usuário %s não enviada para gravação: %s", user_id, e.message)


class SaveSearchService:
    """Lado do consumer: cria a busca, ou atualiza a que já existe para o mesmo currículo ou vaga."""

    def __init__(self, search_aside, search_vacancy_aside, search_resume_aside):
        self.searches = search_aside
        self.items = {SearchType.VACANCY: search_vacancy_aside, SearchType.RESUME: search_resume_aside}

    async def execute(self, user_id: int, type_: SearchType, source_id: int, items: list[dict]) -> None:
        search = await self.searches.find_by_source(user_id, type_, source_id)
        if search is None:
            column = "saved_resume_id" if type_ == SearchType.VACANCY else "vacancy_id"
            search = await self.searches.create(Search(user_id=user_id, type=type_, **{column: source_id}))
        else:
            await self.searches.touch(search.id)
        await self.items[type_].replace(search.id, items)
