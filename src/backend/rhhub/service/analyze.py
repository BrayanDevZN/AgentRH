"""Análise de uma candidatura: lê o currículo, pergunta à IA, grava o resultado e pede o e-mail.

- Candidatura que não existe mais ou que já não está pending é ignorada (idempotência).
- Arquivo ilegível não derruba o job: a IA recebe um aviso e recusa, como o prompt manda.
- Resposta da IA fora do formato falha com Unprocessable: a candidatura continua pendente e o job é repetido (e, no
  fim, vai para a DLQ).
- O resultado é gravado antes de pedir o e-mail. Se o pedido do e-mail falhar, o resultado volta a pending.
"""

from __future__ import annotations

import asyncio
from contextlib import nullcontext

import exceptions as ex
from logs import log as _log
from repository.database.models import ExecutionType, ResumeStatus, User, Vacancy
from utils.sender import EmailMessage

from .analysis import AnalysisResult
from .execution import RESUME

log = _log.getChild("service.analyze")

MAX_RESUME_CHARS = 20_000
MAX_FORMAT_ATTEMPTS = 3  # respostas fora do formato: a IA é chamada de novo (com o erro) até acertar ou esgotar
PROMPTS = ("resume_analysis",)


def build_input(vacancy: Vacancy, user: User, resume_text: str) -> str:
    job = f"JOB_DESCRIPTION:\nTitle: {vacancy.name}\n{vacancy.description}"
    if vacancy.requirements is not None:
        job += f"\n\nREQUIREMENTS:\n{vacancy.requirements}"
    if vacancy.responsibilities is not None:
        job += f"\n\nRESPONSIBILITIES:\n{vacancy.responsibilities}"
    if vacancy.preferences is not None:
        job += f"\n\nRECRUITER_PREFERENCES:\n{vacancy.preferences}"
    return f"{job}\n\nCANDIDATE_NAME: {user.name}\n\nCANDIDATE_RESUME:\n{resume_text}"


class AnalyzeResumeService:
    def __init__(self, resume_aside, vacancy_aside, user_aside, extractor, agent, email_publisher, notifier,
                 composer=None, brand=None, prompts: tuple[str, ...] = PROMPTS, guard=None):
        self.resumes, self.vacancies, self.users, self.extractor = resume_aside, vacancy_aside, user_aside, extractor
        self.agent, self.emails, self.notifier, self.prompts = agent, email_publisher, notifier, prompts
        self.composer, self.brand, self.guard = composer, brand, guard

    async def execute(self, resume_id: int) -> None:
        resume = await self.resumes.find_by_id(resume_id)
        if resume is None:
            log.warning("Candidatura %s não existe mais: nada a analisar", resume_id)
            return
        if resume.status != ResumeStatus.PENDING:
            log.info("Candidatura %s já está %s: análise ignorada", resume_id, resume.status.value)
            return
        vacancy = await self.vacancies.find_by_id(resume.vacancy_id)
        user = await self.users.find_by_id(resume.user_id)
        file = await self.resumes.find_file(resume.id)
        if vacancy is None or user is None or file is None:
            log.warning("Candidatura %s perdeu a vaga, o usuário ou o arquivo: análise ignorada", resume.id)
            return
        text = await asyncio.to_thread(self._resume_text, file[0], resume.id)
        result = await self._generate(resume.id, build_input(vacancy, user, text))
        await self._save(resume, user, vacancy, result)

    async def _generate(self, resume_id: int, base_input: str) -> AnalysisResult:
        """Chama a IA e valida o formato (pydantic). Se a resposta for inválida, volta ao começo: pede outra, avisando
        o que estava errado. Depois de MAX_FORMAT_ATTEMPTS erros seguidos, o erro sobe e o job segue o fluxo de
        repetição e DLQ."""
        feedback, error = "", None
        for attempt in range(1, MAX_FORMAT_ATTEMPTS + 1):
            raw = await self.agent.respond(base_input + feedback, prompts=self.prompts)
            try:
                return AnalysisResult.parse(raw)
            except ex.Unprocessable as e:
                error = e
                log.warning("Candidatura %s: resposta da IA fora do formato (tentativa %d de %d): %s", resume_id,
                            attempt, MAX_FORMAT_ATTEMPTS, e.message)
                feedback = (f"\n\nFORMAT_ERROR_IN_YOUR_PREVIOUS_ANSWER: {e.message}\n"
                            "Your previous answer was rejected. Write a completely new answer that follows the "
                            "mandatory output contract exactly: DECISION | SUBJECT | COMPLETE HTML DOCUMENT, with "
                            "a real subject and a fully written HTML email. Do not copy placeholders.")
        raise error

    async def _update_result(self, resume_id: int, status: ResumeStatus, reason: str | None) -> None:
        # só a gravação é marcada: a chamada à IA pode demorar e não deve prender quem lê
        tracking = nullcontext() if self.guard is None else self.guard.track(RESUME, ExecutionType.UPDATE, resume_id)
        async with tracking:
            await self.resumes.update_result(resume_id, status, reason)

    async def _save(self, resume, user: User, vacancy: Vacancy, result: AnalysisResult) -> None:
        log.info("Candidatura %s analisada: %s", resume.id, result.decision.value)
        await self._update_result(resume.id, result.decision, result.reason())
        try:
            await self.emails.publish(resume.id, await self._message(user, vacancy, result))
        except Exception:
            log.exception("Candidatura %s: e-mail não enfileirado, voltando para pending", resume.id)
            try:
                await self._update_result(resume.id, ResumeStatus.PENDING, None)
            except Exception:  # noqa: BLE001
                log.exception("Candidatura %s: não foi possível voltar para pending", resume.id)
            raise
        if result.decision == ResumeStatus.APROVED:
            await self.notifier.user(user.id, "Aprovado na triagem",
                                     f"Seu currículo para {vacancy.name} foi aprovado. Acompanhe as próximas etapas.",
                                     "/candidaturas")
        else:
            await self.notifier.user(user.id, "Resultado da triagem",
                                     f"A análise do seu currículo para {vacancy.name} foi concluída. Veja o resultado.",
                                     "/candidaturas")

    async def _message(self, user: User, vacancy: Vacancy, result: AnalysisResult) -> EmailMessage:
        if self.composer is None or self.brand is None:
            return EmailMessage.html(user.email, result.subject, result.html)
        company, image = await self.brand.of(vacancy)
        return self.composer.analysis_result(user.email, result.subject, result.html, vacancy.name, company, image)

    def _resume_text(self, file: bytes, resume_id: int) -> str:
        """Texto do currículo, ou um aviso quando não dá para ler: a IA recebe o aviso e recusa."""
        type_ = self.extractor.detect(file)
        if type_ is None:
            return "[O arquivo enviado não pôde ser identificado como PDF ou DOCX.]"
        try:
            text = self.extractor.extract(file, type_)
        except ex.AppException as e:
            log.warning("Candidatura %s: arquivo ilegível (%s)", resume_id, e.message)
            return "[O arquivo enviado está corrompido e não pôde ser lido.]"
        if not text or not text.strip():
            return "[O documento não contém texto legível.]"
        return text if len(text) <= MAX_RESUME_CHARS else text[:MAX_RESUME_CHARS] + "\n[texto truncado por tamanho]"


class DeliverEmailService:
    """Junta a fila de e-mails com o envio: o consumer entrega a mensagem e o sender manda."""

    def __init__(self, sender):
        self.sender = sender

    async def execute(self, message: EmailMessage) -> None:
        await self.sender.send(message)
