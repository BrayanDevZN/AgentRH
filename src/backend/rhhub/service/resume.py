"""Candidaturas: o candidato envia e acompanha. Quem tem a permissão `resumes` na empresa da vaga (e os admins do
sistema) lê, baixa e exclui as candidaturas dela."""

from __future__ import annotations

import asyncio
import re
from datetime import datetime, timezone

import exceptions as ex
from logs import log as _log
from repository.database.models import Resume, ResumeStatus, User

from . import permissions as perms
from .company import CompanyAccess
from .permissions import CompanyPermission
from . import stages as stages_mod
from .stages import SCREENING

log = _log.getChild("service.resume")
MAX_BYTES = 5 * 1024 * 1024


def clean_name(raw: str | None, extension: str) -> str:
    """Só o nome do arquivo (sem pasta), sem caracteres de controle e com no máximo 255 caracteres."""
    name = (raw or "").replace("\\", "/")
    name = re.sub(r"[\x00-\x1f\x7f]", "", name[name.rfind("/") + 1:]).strip()
    if not name:
        name = f"curriculo.{extension}"
    return name[-255:] if len(name) > 255 else name


class ResumeService:
    def __init__(self, resume_aside, vacancy_aside, extractor, analysis_publisher, notifier, access: CompanyAccess,
                 company_member_aside, clock=lambda: datetime.now(timezone.utc), saved_resume_aside=None):
        self.resumes, self.vacancies, self.extractor = resume_aside, vacancy_aside, extractor
        self.analysis, self.notifier, self.clock = analysis_publisher, notifier, clock
        self.access, self.members, self.saved = access, company_member_aside, saved_resume_aside
        self._background: set[asyncio.Task] = set()

    async def submit(self, actor: User, vacancy_id: int | None, file_name: str | None, content: bytes | None,
                     saved_resume_id: int | None = None, invited: bool = False) -> Resume:
        """Valida o arquivo pelo conteúdo (PDF ou DOCX, até 5 MB), grava como pending e pede a análise em segundo
        plano (sem esperar o Kafka). Em vez do arquivo, pode vir o id de um currículo salvo do próprio candidato.

        invited (convite aceito): a empresa já escolheu a pessoa, então não há triagem pela IA nem e-mail dela; a
        candidatura já nasce aprovada na etapa seguinte."""
        if vacancy_id is None:
            raise ex.Invalid("Escolha a vaga.")
        if saved_resume_id is not None and not content:
            found = await self.saved.find_by_id(saved_resume_id) if self.saved else None
            file = await self.saved.find_file(saved_resume_id) if found else None
            if found is None or found.user_id != actor.id or file is None:
                raise ex.NotFound("Currículo salvo não encontrado.")
            content, file_name = file[0], file[1]
        if not content:
            raise ex.Invalid("Envie o currículo.")
        if len(content) > MAX_BYTES:
            raise ex.Invalid("O currículo pode ter no máximo 5 MB.")
        type_ = self.extractor.detect(content)
        if type_ is None:
            log.warning("Currículo recusado: não é PDF nem DOCX (%s)", actor.email)
            raise ex.Invalid("O currículo precisa ser PDF ou DOCX.")
        name = clean_name(file_name, type_.name.lower())
        vacancy = await self.vacancies.find_by_id(vacancy_id)
        if vacancy is None:
            raise ex.NotFound("Vaga não encontrada.")
        if vacancy.is_expired(self.clock()):
            raise ex.Unprocessable("Essa vaga já foi encerrada.")
        if await self.resumes.exists_by_user_id_and_vacancy_id(actor.id, vacancy_id):
            raise ex.Conflict("Você já se candidatou a essa vaga.")
        status, stage, reason = ResumeStatus.PENDING, SCREENING, None
        if invited:
            stages = stages_mod.parse(vacancy.stages)
            status, reason = ResumeStatus.APROVED, "Aprovado por convite da empresa."
            stage = stages[1] if len(stages) > 1 else SCREENING
        saved = await self.resumes.create(Resume(
            user_id=actor.id, vacancy_id=vacancy_id, file=content, file_name=name, content_type=type_.content_type,
            status=status, stage=stage, reason=reason))
        log.info("Candidatura %s criada: %s na vaga %s%s", saved.id, actor.email, vacancy_id,
                 " (por convite, sem triagem)" if invited else "")
        if invited:
            message = f"{actor.name} aceitou o convite para a vaga {vacancy.name}."
        else:
            self._enqueue_in_background(saved.id)
            message = f"{actor.name} se candidatou à vaga {vacancy.name}."
        await self._notify_reviewers(vacancy, message)
        return saved

    async def _notify_reviewers(self, vacancy, message: str) -> None:
        """Avisa quem analisa as candidaturas da empresa; vaga antiga, sem empresa, avisa os admins do sistema."""
        if vacancy.company_id is None:
            await self.notifier.admins("Nova candidatura", message, "/admin/candidaturas")
            return
        try:
            for m in await self.members.find_by_company(vacancy.company_id):
                if perms.member_can(m, CompanyPermission.RESUMES):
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
                log.warning("%s tentou ver as candidaturas da vaga %s", actor.email, vacancy_id)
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

    async def file(self, actor: User, id_: int) -> tuple[bytes, str, str]:
        """(conteúdo, nome do arquivo, content type)."""
        await self._find(actor, id_)
        file = await self.resumes.find_file(id_)
        if file is None:
            raise ex.NotFound("Candidatura não encontrada.")
        return file

    async def delete(self, actor: User, id_: int) -> None:
        await self._find(actor, id_)
        await self.resumes.delete_by_id(id_)
        log.info("Candidatura %s excluída por %s", id_, actor.email)

    async def _find(self, actor: User, id_: int) -> Resume:
        resume = await self.resumes.find_by_id(id_)
        if resume is None:
            raise ex.NotFound("Candidatura não encontrada.")
        if resume.user_id != actor.id and not actor.is_admin:
            vacancy = await self.vacancies.find_by_id(resume.vacancy_id)
            if vacancy is None or not await self.access.can(actor, vacancy.company_id, CompanyPermission.RESUMES):
                log.warning("%s tentou acessar a candidatura %s de outra pessoa", actor.email, id_)
                raise ex.Forbidden("Essa candidatura não é sua.")
        return resume
