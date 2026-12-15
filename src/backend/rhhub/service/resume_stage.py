"""Etapas do processo seletivo depois da Triagem. Só admin move, e só quem foi aprovado na triagem avança."""

from __future__ import annotations

import logging

from rhhub.domain import exceptions as ex
from rhhub.domain.models import Resume, ResumeStatus, User

log = logging.getLogger(__name__)


class ResumeStageService:
    def __init__(self, resumes, vacancies, users, email_publisher, composer, policy, notifier):
        self.resumes, self.vacancies, self.users = resumes, vacancies, users
        self.emails, self.composer, self.policy, self.notifier = email_publisher, composer, policy, notifier

    async def move(self, actor: User, resume_id: int, raw_stage: str | None) -> Resume:
        self.policy.require_admin(actor)
        if raw_stage is None or not raw_stage.strip():
            raise ex.Invalid("Informe a etapa.")
        resume = await self.resumes.find_by_id(resume_id)
        if resume is None:
            raise ex.NotFound("Candidatura não encontrada.")
        if resume.status != ResumeStatus.APROVED:
            raise ex.Unprocessable("Só candidaturas aprovadas na triagem podem mudar de etapa.")
        vacancy = await self.vacancies.find_by_id(resume.vacancy_id)
        if vacancy is None:
            raise ex.NotFound("Vaga não encontrada.")
        stages = list(vacancy.stages)
        index = next((i for i, s in enumerate(stages) if s.lower() == raw_stage.strip().lower()), -1)
        if index < 0:
            raise ex.Invalid("Essa etapa não existe nessa vaga.")
        stage = stages[index]
        if stage == resume.stage:
            return resume
        updated = await self.resumes.update_stage(resume.id, stage)
        await self._notify_email(updated, vacancy.name, stage, index + 1, len(stages))
        await self.notifier.user(updated.user_id, "Sua candidatura avançou",
                                 f"{vacancy.name}: agora você está na etapa {stage} ({index + 1} de {len(stages)}).",
                                 "/candidaturas")
        return updated

    async def _notify_email(self, resume: Resume, vacancy_name: str, stage: str, position: int, total: int) -> None:
        """O aviso é um extra: se o e-mail não puder ser enfileirado, a etapa continua mudada e o erro vai ao log."""
        try:
            user = await self.users.find_by_id(resume.user_id)
            if user is not None:
                await self.emails.publish(resume.id, self.composer.stage_changed(
                    user.email, user.name, vacancy_name, stage, position, total))
        except Exception as e:  # noqa: BLE001
            log.warning("Candidatura %s: e-mail da etapa %s não enfileirado: %r", resume.id, stage, e)
