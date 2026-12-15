"""Envio de e-mail: `build_sender(settings).send(EmailMessage.html(...))`."""

from .message import EmailMessage, validate
from .senders import DisabledEmailSender, TestEmailSender, YagmailEmailSender, build_sender

__all__ = ["EmailMessage", "validate", "DisabledEmailSender", "TestEmailSender", "YagmailEmailSender", "build_sender"]
