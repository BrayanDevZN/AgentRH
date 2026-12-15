"""Candidaturas: o candidato envia e acompanha; o dono e os admins leem e excluem."""

from __future__ import annotations

import asyncio
import logging
import re
from datetime import datetime, timezone

from rhhub.domain import exceptions as ex
from rhhub.domain.models import Resume, ResumeFile, ResumeStatus, User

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
    def __init__(self, resumes, vacancies, extractor, analysis_publisher, notifier,
                 clock=lambda: datetime.now(timezone.utc)):
        self.resumes, self.vacancies, self.extractor = resumes, vacancies, extractor
        self.analysis, self.notifier, self.clock = analysis_publisher, notifier, clock
        self._background: set[asyncio.Task] = set()

    async def submit(self, actor: User, vacancy_id: int | None, file_name: str | None, content: bytes | None) -> Resume:
        """Valida o arquivo pelo conteúdo (PDF ou DOCX, até 5 MB), grava como pending e pede a análise em segundo
        plano (sem esperar o Kafka)."""
        if vacancy_id is None:
            raise ex.Invalid("Escolha a vaga.")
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
        await self.notifier.admins("Nova candidatura", f"{actor.name} se candidatou à vaga {vacancy.name}.",
                                   "/admin/candidaturas")
        return saved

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
        if not actor.is_admin:
            raise ex.Forbidden("Apenas administradores podem fazer isso.")
        return await self.resumes.find_all(status, vacancy_id)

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
            raise ex.Forbidden("Essa candidatura não é sua.")
        return resume
