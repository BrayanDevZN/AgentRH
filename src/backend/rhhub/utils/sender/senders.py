"""Envio de e-mail pelo yagmail (SMTP do Gmail).

ENVIRONMENT=test não envia nada (só registra no log); com email_user e password_user usa o yagmail; sem eles a
aplicação sobe, mas cada envio falha com ServiceUnavailable.
"""

from __future__ import annotations

import asyncio
from email.mime.image import MIMEImage
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText

import exceptions as ex
from config.settings import Settings
from logs import log as _log

from .message import EmailMessage, validate

log = _log.getChild("sender")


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
        validate(message)
        try:
            await asyncio.to_thread(self._send_sync, message)
        except Exception as e:  # noqa: BLE001 - credencial, rede, SMTP
            log.error("Falha ao enviar '%s' para %s pelo yagmail: %r", message.subject, message.to, e)
            raise ex.EmailError(f"Falha ao enviar e-mail pelo yagmail: {e}") from e
        log.info("E-mail '%s' enviado para %s", message.subject, message.to)


class TestEmailSender:
    name = "fixed"

    def __init__(self):
        self.sent: list[EmailMessage] = []

    async def send(self, message: EmailMessage) -> None:
        validate(message)
        self.sent.append(message)
        log.info("E-mail de teste (não enviado): '%s' para %s", message.subject, message.to)


class DisabledEmailSender:
    name = "none"

    async def send(self, message: EmailMessage) -> None:
        log.error("E-mail '%s' para %s não enviado: email_user/password_user não configurados",
                  getattr(message, "subject", "?"), getattr(message, "to", "?"))
        raise ex.ServiceUnavailable("email_user/password_user não configurados: e-mail não enviado")


def build_sender(settings: Settings):
    if settings.is_test:
        log.info("Envio de e-mail: teste (não envia)")
        return TestEmailSender()
    if settings.email.user and settings.email.password:
        log.info("Envio de e-mail: yagmail")
        return YagmailEmailSender(settings.email.user, settings.email.password)
    log.warning("Envio de e-mail: desligado (faltam email_user e password_user)")
    return DisabledEmailSender()
