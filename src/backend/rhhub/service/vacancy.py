"""Qualquer usuário logado vê as vagas e as fotos. Criar, editar e excluir exige a permissão `vacancies` na empresa da
vaga (ou ser admin do sistema); vaga nova sempre pertence a uma empresa. Só a descrição é obrigatória."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone

import exceptions as ex
from logs import log as _log
from repository.database.models import User, Vacancy

from . import rules
from . import stages as stages_mod
from .company import CompanyAccess
from .permissions import CompanyPermission
from .photo import validate_photo

log = _log.getChild("service.vacancy")


@dataclass(frozen=True)
class VacancyView:
    """A vaga com o que a tela mostra além dos dados dela."""

    vacancy: Vacancy
    stages: tuple[str, ...]
    company_name: str | None
    has_photo: bool
    applicants: int


class VacancyService:
    def __init__(self, vacancy_aside, vacancy_photo_aside, policy, resume_aside, access: CompanyAccess, company_aside,
                 clock=lambda: datetime.now(timezone.utc), indexing=None):
        self.indexing = indexing  # avisa o Qdrant (em segundo plano) quando a vaga muda
        self.vacancies, self.photos, self.policy, self.resumes = vacancy_aside, vacancy_photo_aside, policy, resume_aside
        self.clock, self.access, self.companies = clock, access, company_aside

    async def view(self, vacancy: Vacancy) -> VacancyView:
        company = await self.companies.find_by_id(vacancy.company_id) if vacancy.company_id is not None else None
        return VacancyView(vacancy, stages_mod.parse(vacancy.stages), company.name if company else None,
                           await self.photos.exists(vacancy.id), await self.vacancies.count_applicants(vacancy.id))

    async def list(self, company_id: int | None = None) -> list[VacancyView]:
        found = (await self.vacancies.find_by_company(company_id) if company_id is not None
                 else await self.vacancies.find_all())
        return [await self.view(v) for v in found]

    async def _authorize(self, actor: User, vacancy: Vacancy) -> None:
        """Vaga de empresa: precisa da permissão `vacancies` nela. Vaga antiga, sem empresa: só admin do sistema."""
        if vacancy.company_id is None:
            self.policy.require_admin(actor)
        else:
            await self.access.require(actor, vacancy.company_id, CompanyPermission.VACANCIES,
                                      "Você não pode gerenciar as vagas dessa empresa.")

    async def find(self, id_: int) -> Vacancy:
        vacancy = await self.vacancies.find_by_id(id_)
        if vacancy is None:
            raise ex.NotFound("Vaga não encontrada.")
        return vacancy

    async def get(self, id_: int) -> VacancyView:
        return await self.view(await self.find(id_))

    async def create(self, actor: User, company_id, name, description, requirements, responsibilities, stages=None,
                     expires_at=None) -> Vacancy:
        """stages nulo ou vazio: etapas padrão (a Triagem entra sempre). expires_at: ISO-8601 no futuro, ou vazio.
        A vaga precisa de uma empresa; quem ainda não tem, cadastra uma antes."""
        if company_id is None:
            raise ex.Invalid("Escolha a empresa da vaga. Se você ainda não tem uma, cadastre a empresa antes.")
        if await self.companies.find_by_id(company_id) is None:
            raise ex.NotFound("Empresa não encontrada.")
        await self.access.require(actor, company_id, CompanyPermission.VACANCIES,
                                  "Você não pode criar vagas nessa empresa.")
        clean_name = rules.vacancy_name(name)
        description = rules.vacancy_description(description)
        requirements = rules.optional_text(requirements, "Os requisitos podem ter")
        responsibilities = rules.optional_text(responsibilities, "As responsabilidades podem ter")
        normalized = stages_mod.normalize(stages)
        expiration = self._parse_expiration(expires_at)
        if await self.vacancies.exists_by_name(clean_name, company_id):
            raise _name_taken()
        saved = await self.vacancies.save(Vacancy(
            name=clean_name, description=description, requirements=requirements, responsibilities=responsibilities,
            stages=stages_mod.join(normalized), expires_at=expiration, created_by=actor.id, company_id=company_id))
        log.info("Vaga criada: %s (id=%s) por %s", saved.name, saved.id, actor.email)
        self._index(saved.id)
        return saved

    async def update(self, actor: User, id_: int, name=None, description=None, requirements=None,
                     responsibilities=None, stages=None, expires_at=None) -> Vacancy:
        """Campos nulos ficam como estão. Texto vazio em requisitos/responsabilidades apaga o campo. Etapa com
        candidatos não pode sair da vaga. expires_at nulo mantém o prazo; texto vazio remove."""
        new_name = None if name is None else rules.vacancy_name(name)
        new_description = None if description is None else rules.vacancy_description(description)
        new_stages = None if stages is None else stages_mod.normalize(stages)
        current = await self.find(id_)
        await self._authorize(actor, current)
        if expires_at is not None:
            current.expires_at = None if not str(expires_at).strip() else self._parse_expiration(expires_at)
        if new_name is not None and new_name != current.name:
            if await self.vacancies.exists_by_name(new_name, current.company_id):
                raise _name_taken()
            current.name = new_name
        if new_description is not None:
            current.description = new_description
        if requirements is not None:
            current.requirements = rules.optional_text(requirements, "Os requisitos podem ter")
        if responsibilities is not None:
            current.responsibilities = rules.optional_text(responsibilities, "As responsabilidades podem ter")
        if new_stages is not None:
            await self._stages_in_use(id_, new_stages)
            current.stages = stages_mod.join(new_stages)
        saved = await self.vacancies.save(current)
        log.info("Vaga %s atualizada por %s", saved.id, actor.email)
        self._index(saved.id)
        return saved

    def _index(self, vacancy_id: int) -> None:
        if self.indexing is not None:
            self.indexing.upsert(vacancy_id)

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
        await self._authorize(actor, await self.find(id_))
        await self.vacancies.delete_by_id(id_)
        if self.indexing is not None:
            self.indexing.remove(id_)
        log.info("Vaga %s excluída por %s", id_, actor.email)

    # ---- foto ----
    async def upload_photo(self, actor: User, id_: int, content: bytes | None) -> None:
        data, content_type = validate_photo(content)
        await self._authorize(actor, await self.find(id_))
        await self.photos.save(id_, data, content_type)

    async def remove_photo(self, actor: User, id_: int) -> None:
        await self._authorize(actor, await self.find(id_))
        await self.photos.delete(id_)

    async def photo(self, id_: int):
        photo = await self.photos.find(id_)
        if photo is None:
            raise ex.NotFound("Essa vaga não tem foto.")
        return photo


def _name_taken() -> ex.Conflict:
    return ex.Conflict("Já existe uma vaga com esse nome.")
