"""Envio de e-mail pelo yagmail (SMTP do Gmail).

ENVIRONMENT=test não envia nada (só registra no log); com email_user e password_user usa o yagmail; sem eles a
aplicação sobe, mas cada envio falha com EmailException.
"""

from __future__ import annotations

import asyncio
import logging
import re
from email.mime.image import MIMEImage
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText

from rhhub.domain import exceptions as ex
from rhhub.domain.models import EmailMessage
from rhhub.infra.config.settings import Settings

log = logging.getLogger(__name__)
_EMAIL = re.compile(r"^[^\s@]+@[^\s@]+\.[^\s@]+$")


class EmailException(Exception):
    pass


def validate(m: EmailMessage | None) -> str | None:
    """type, to (e-mail válido), subject e content são obrigatórios."""
    if m is None:
        return "Mensagem de e-mail ausente"
    if m.type not in ("html", "text"):
        return "type é obrigatório"
    if not m.to or not m.to.strip():
        return "to é obrigatório"
    if not _EMAIL.match(m.to.strip()):
        return "to deve ser um e-mail válido"
    if not m.subject or not m.subject.strip():
        return "subject é obrigatório"
    if not m.content or not m.content.strip():
        return "content é obrigatório"
    return None


def _with_image(sender: str, m: EmailMessage) -> MIMEMultipart:
    """HTML com a imagem embutida: o corpo aponta para `cid:brand-image` e a imagem vai junto, no mesmo e-mail."""
    root = MIMEMultipart("related")
    root["From"], root["To"], root["Subject"] = sender, m.to.strip(), m.subject.strip()
    root.attach(MIMEText(m.content.strip(), "html", "utf-8"))
    subtype = (m.image_type or "image/png").split("/")[-1]
    image = MIMEImage(m.image, _subtype=subtype)
    image.add_header("Content-ID", "<brand-image>")
    image.add_header("Content-Disposition", "inline", filename=f"logo.{subtype}")
    root.attach(image)
    return root


class YagmailEmailSender:
    name = "yagmail"

    def __init__(self, user: str, password: str):
        self.user = user
        self.password = password

    def _send_sync(self, m: EmailMessage) -> None:
        import yagmail

        with yagmail.SMTP(self.user, self.password) as smtp:
            if m.image and m.type == "html":
                smtp.login()
                smtp.smtp.send_message(_with_image(self.user, m))
                return
            smtp.send(to=m.to.strip(), subject=m.subject.strip(), contents=[m.content.strip()])

    async def send(self, message: EmailMessage) -> None:
        problem = validate(message)
        if problem:
            raise ex.Invalid(problem)
        try:
            await asyncio.to_thread(self._send_sync, message)
        except Exception as e:  # noqa: BLE001 - credencial, rede, SMTP
            raise EmailException(f"Falha ao enviar e-mail pelo yagmail: {e}") from e
        log.info("E-mail '%s' enviado para %s", message.subject, message.to)


class TestEmailSender:
    name = "fixed"

    def __init__(self):
        self.sent: list[EmailMessage] = []

    async def send(self, message: EmailMessage) -> None:
        self.sent.append(message)
        log.info("E-mail de teste (não enviado): '%s' para %s", message.subject, message.to)


class DisabledEmailSender:
    name = "none"

    async def send(self, message: EmailMessage) -> None:
        raise EmailException("email_user/password_user não configurados: e-mail não enviado")


def build_sender(settings: Settings):
    if settings.is_test:
        log.info("Envio de e-mail: teste (não envia)")
        return TestEmailSender()
    if settings.email.user and settings.email.password:
        log.info("Envio de e-mail: yagmail")
        return YagmailEmailSender(settings.email.user, settings.email.password)
    log.info("Envio de e-mail: desligado (faltam email_user e password_user)")
    return DisabledEmailSender()
