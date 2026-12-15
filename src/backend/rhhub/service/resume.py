"""Candidaturas: o candidato envia e acompanha. Quem tem a permissão `resumes` na empresa da vaga (e os admins do
sistema) lê, baixa e exclui as candidaturas dela."""

from __future__ import annotations

import asyncio
import logging
import re
from datetime import datetime, timezone

from rhhub.domain import exceptions as ex
from rhhub.domain.models import CompanyPermission, Resume, ResumeFile, ResumeStatus, User

log = logging.getLogger(__name__)
MAX_BYTES = 5 * 1024 * 1024


def clean_name(raw: str | None, extension: str) -> str:
    """Só o nome do arquivo (sem pasta), sem caracteres de controle e com no máximo 255 caracteres."""
    name = (raw or "").replace("\\", "/")
    name = re.sub(r"[\x00-\x1f\x7f]", "", name[name.rfind("/") + 1:]).strip()
    if not name:
        name = f"curriculo.{extension}"
    return name[-255:] if len(name) > 255 else name


class ResumeService:
    def __init__(self, resumes, vacancies, extractor, analysis_publisher, notifier, access, members,
                 clock=lambda: datetime.now(timezone.utc), saved=None):
        self.resumes, self.vacancies, self.extractor = resumes, vacancies, extractor
        self.analysis, self.notifier, self.clock = analysis_publisher, notifier, clock
        self.access, self.members, self.saved = access, members, saved
        self._background: set[asyncio.Task] = set()

    async def submit(self, actor: User, vacancy_id: int | None, file_name: str | None, content: bytes | None,
                     saved_resume_id: int | None = None) -> Resume:
        """Valida o arquivo pelo conteúdo (PDF ou DOCX, até 5 MB), grava como pending e pede a análise em segundo
        plano (sem esperar o Kafka). Em vez do arquivo, pode vir o id de um currículo salvo do próprio candidato."""
        if vacancy_id is None:
            raise ex.Invalid("Escolha a vaga.")
        if saved_resume_id is not None and not content:
            found = await self.saved.find_by_id(saved_resume_id) if self.saved else None
            if found is None or found.user_id != actor.id:
                raise ex.NotFound("Currículo salvo não encontrado.")
            file = await self.saved.find_file(saved_resume_id)
            if file is None:
                raise ex.NotFound("Currículo salvo não encontrado.")
            file_name, content = file.file_name, file.content
        if not content:
            raise ex.Invalid("Envie o currículo.")
        if len(content) > MAX_BYTES:
            raise ex.Invalid("O currículo pode ter no máximo 5 MB.")
        type_ = self.extractor.detect(content)
        if type_ is None:
            raise ex.Invalid("O currículo precisa ser PDF ou DOCX.")
        name = clean_name(file_name, type_.name.lower())
        vacancy = await self.vacancies.find_by_id(vacancy_id)
        if vacancy is None:
            raise ex.NotFound("Vaga não encontrada.")
        if vacancy.is_expired(self.clock()):
            raise ex.Unprocessable("Essa vaga já foi encerrada.")
        if await self.resumes.exists_by_user_id_and_vacancy_id(actor.id, vacancy_id):
            raise ex.Conflict("Você já se candidatou a essa vaga.")
        saved = await self.resumes.create(
            Resume(None, actor.id, vacancy_id, name, type_.content_type, ResumeStatus.PENDING, None), content)
        self._enqueue_in_background(saved.id)
        await self._notify_reviewers(vacancy, f"{actor.name} se candidatou à vaga {vacancy.name}.")
        return saved

    async def _notify_reviewers(self, vacancy, message: str) -> None:
        """Avisa quem analisa as candidaturas da empresa; vaga antiga, sem empresa, avisa os admins do sistema."""
        if vacancy.company_id is None:
            await self.notifier.admins("Nova candidatura", message, "/admin/candidaturas")
            return
        try:
            for m in await self.members.find_by_company(vacancy.company_id):
                if m.can(CompanyPermission.RESUMES):
                    await self.notifier.user(m.user_id, "Nova candidatura", message, "/admin/candidaturas")
        except Exception as e:  # noqa: BLE001
            log.warning("Aviso da candidatura não enviado à empresa %s: %r", vacancy.company_id, e)

    def _enqueue_in_background(self, resume_id: int) -> None:
        """A resposta nunca espera o Kafka. Se o aviso falhar, a candidatura continua pending e o consumer a
        reenfileira depois (PendingResumeRepublisher), então nada se perde."""
        async def publish():
            try:
                await self.analysis.publish(resume_id)
            except Exception as e:  # noqa: BLE001
                log.warning("Candidatura %s: não foi possível enfileirar a análise agora; será reenfileirada: %r",
                            resume_id, e)

        task = asyncio.get_running_loop().create_task(publish())
        self._background.add(task)
        task.add_done_callback(self._background.discard)

    async def list_mine(self, actor: User) -> list[Resume]:
        return await self.resumes.find_by_user_id(actor.id)

    async def list_all(self, actor: User, status: ResumeStatus | None, vacancy_id: int | None) -> list[Resume]:
        """Admin do sistema vê tudo. Quem é de uma empresa com a permissão `resumes` vê só as vagas dela."""
        if actor.is_admin:
            return await self.resumes.find_all(status, vacancy_id)
        if vacancy_id is not None:
            vacancy = await self.vacancies.find_by_id(vacancy_id)
            if vacancy is None or not await self.access.can(actor, vacancy.company_id, CompanyPermission.RESUMES):
                raise ex.Forbidden("Você não pode ver as candidaturas dessa vaga.")
            return await self.resumes.find_all(status, vacancy_id)
        allowed = await self.access.company_ids_with(actor, CompanyPermission.RESUMES)
        if not allowed:
            raise ex.Forbidden("Você não tem permissão para ver candidaturas.")
        found: list[Resume] = []
        for company_id in allowed:
            for vacancy in await self.vacancies.find_by_company(company_id):
                found.extend(await self.resumes.find_all(status, vacancy.id))
        return sorted(found, key=lambda r: (r.created_at, r.id), reverse=True)

    async def get(self, actor: User, id_: int) -> Resume:
        return await self._find(actor, id_)

    async def file(self, actor: User, id_: int) -> ResumeFile:
        await self._find(actor, id_)
        file = await self.resumes.find_file(id_)
        if file is None:
            raise ex.NotFound("Candidatura não encontrada.")
        return file

    async def delete(self, actor: User, id_: int) -> None:
        await self._find(actor, id_)
        await self.resumes.delete_by_id(id_)

    async def _find(self, actor: User, id_: int) -> Resume:
        resume = await self.resumes.find_by_id(id_)
        if resume is None:
            raise ex.NotFound("Candidatura não encontrada.")
        if resume.user_id != actor.id and not actor.is_admin:
            vacancy = await self.vacancies.find_by_id(resume.vacancy_id)
            if vacancy is None or not await self.access.can(actor, vacancy.company_id, CompanyPermission.RESUMES):
                raise ex.Forbidden("Essa candidatura não é sua.")
        return resume
