"""Qualquer usuário logado vê as vagas e as fotos; só admin cria, edita e exclui. Só a descrição é obrigatória."""

from __future__ import annotations

import dataclasses
from datetime import datetime, timezone

from rhhub.domain import exceptions as ex
from rhhub.domain import rules, stages as stages_mod
from rhhub.domain.models import ProfilePhoto, User, Vacancy


class VacancyService:
    def __init__(self, vacancies, photos, policy, resumes, clock=lambda: datetime.now(timezone.utc)):
        self.vacancies, self.photos, self.policy, self.resumes, self.clock = vacancies, photos, policy, resumes, clock

    async def list(self) -> list[Vacancy]:
        return await self.vacancies.find_all()

    async def get(self, id_: int) -> Vacancy:
        vacancy = await self.vacancies.find_by_id(id_)
        if vacancy is None:
            raise ex.NotFound("Vaga não encontrada.")
        return vacancy

    async def create(self, actor: User, name, description, requirements, responsibilities, stages=None,
                     expires_at=None) -> Vacancy:
        """stages nulo ou vazio: etapas padrão (a Triagem entra sempre). expires_at: ISO-8601 no futuro, ou vazio."""
        self.policy.require_admin(actor)
        clean_name = rules.vacancy_name(name)
        description = rules.vacancy_description(description)
        requirements = rules.optional_text(requirements, "Os requisitos podem ter")
        responsibilities = rules.optional_text(responsibilities, "As responsabilidades podem ter")
        normalized = stages_mod.normalize(stages)
        expiration = self._parse_expiration(expires_at)
        if await self.vacancies.exists_by_name(clean_name):
            raise _name_taken()
        return await self.vacancies.save(Vacancy(None, clean_name, description, requirements, responsibilities,
                                                 actor.id, None, False, normalized, expiration, 0))

    async def update(self, actor: User, id_: int, name=None, description=None, requirements=None,
                     responsibilities=None, stages=None, expires_at=None) -> Vacancy:
        """Campos nulos ficam como estão. Texto vazio em requisitos/responsabilidades apaga o campo. Etapa com
        candidatos não pode sair da vaga. expires_at nulo mantém o prazo; texto vazio remove."""
        self.policy.require_admin(actor)
        new_name = None if name is None else rules.vacancy_name(name)
        new_description = None if description is None else rules.vacancy_description(description)
        new_stages = None if stages is None else stages_mod.normalize(stages)
        current = await self.get(id_)
        if expires_at is None:
            expiration = current.expires_at
        else:
            expiration = None if not str(expires_at).strip() else self._parse_expiration(expires_at)
        final_name = current.name if new_name is None else new_name
        updated = dataclasses.replace(
            current, name=final_name,
            description=current.description if new_description is None else new_description,
            requirements=current.requirements if requirements is None
            else rules.optional_text(requirements, "Os requisitos podem ter"),
            responsibilities=current.responsibilities if responsibilities is None
            else rules.optional_text(responsibilities, "As responsabilidades podem ter"),
            stages=current.stages if new_stages is None else new_stages, expires_at=expiration)
        if final_name != current.name and await self.vacancies.exists_by_name(final_name):
            raise _name_taken()
        if new_stages is not None:
            await self._stages_in_use(id_, new_stages)
        return await self.vacancies.save(updated)

    def _parse_expiration(self, raw) -> datetime | None:
        if raw is None or not str(raw).strip():
            return None
        try:
            value = datetime.fromisoformat(str(raw).strip().replace("Z", "+00:00"))
        except ValueError:
            raise ex.Invalid("Data de expiração inválida.") from None
        if value.tzinfo is None:
            raise ex.Invalid("Data de expiração inválida.")
        if value <= self.clock():
            raise ex.Invalid("A expiração da vaga precisa ser uma data futura.")
        return value

    async def _stages_in_use(self, vacancy_id: int, new_stages) -> None:
        """Recusa tirar uma etapa em que já há candidatos."""
        for resume in await self.resumes.find_all(None, vacancy_id):
            if not any(s.lower() == resume.stage.lower() for s in new_stages):
                raise ex.Conflict(f'A etapa "{resume.stage}" já tem candidatos. Mova-os antes de removê-la.')

    async def delete(self, actor: User, id_: int) -> None:
        """Apaga também as candidaturas e a foto da vaga (cascata no banco)."""
        self.policy.require_admin(actor)
        await self.get(id_)
        await self.vacancies.delete_by_id(id_)

    # ---- foto ----
    async def upload_photo(self, actor: User, id_: int, content: bytes | None) -> None:
        self.policy.require_admin(actor)
        photo = ProfilePhoto.of(content)
        await self.get(id_)
        await self.photos.save(id_, photo)
        await self._invalidate()

    async def remove_photo(self, actor: User, id_: int) -> None:
        self.policy.require_admin(actor)
        await self.get(id_)
        await self.photos.delete(id_)
        await self._invalidate()

    async def photo(self, id_: int) -> ProfilePhoto:
        photo = await self.photos.find(id_)
        if photo is None:
            raise ex.NotFound("Essa vaga não tem foto.")
        return photo

    async def _invalidate(self) -> None:
        """has_photo mora no cache das vagas: trocar a foto precisa apagá-lo."""
        evict = getattr(self.vacancies, "invalidate", None)
        if evict is not None:
            await evict()


def _name_taken() -> ex.Conflict:
    return ex.Conflict("Já existe uma vaga com esse nome.")
