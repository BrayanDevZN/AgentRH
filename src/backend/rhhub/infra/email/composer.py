"""Templates HTML de resources/templates. {{name}} e {{code}} entram escapados."""

from __future__ import annotations

from pathlib import Path

from rhhub.domain.auth import CodePurpose
from rhhub.domain.models import EmailMessage

RESOURCES = Path(__file__).resolve().parents[3] / "resources"

_TEMPLATES = {CodePurpose.SIGNUP: "create_account", CodePurpose.TWO_FACTOR: "two_factor_authentication",
              CodePurpose.PASSWORD_RESET: "update_password"}
_SUBJECTS = {CodePurpose.SIGNUP: "Seu código para criar a conta",
             CodePurpose.TWO_FACTOR: "Seu código de verificação em duas etapas",
             CodePurpose.PASSWORD_RESET: "Seu código para alterar a senha"}


def escape(value: str | None) -> str:
    if value is None:
        return ""
    return (value.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace('"', "&quot;")
            .replace("'", "&#39;"))


class HtmlEmailComposer:
    def __init__(self, templates_dir: Path | None = None):
        base = templates_dir or RESOURCES / "templates"
        self._templates = {p: (base / f"{name}.html").read_text(encoding="utf-8") for p, name in _TEMPLATES.items()}

    def verification_code(self, purpose: CodePurpose, to: str, name: str, code: str) -> EmailMessage:
        html = self._templates[purpose].replace("{{name}}", escape(name)).replace("{{code}}", escape(code))
        return EmailMessage.html(to, _SUBJECTS[purpose], html)

    def stage_changed(self, to: str, name: str, vacancy: str, stage: str, position: int, total: int) -> EmailMessage:
        html = f"""<div style="font-family:Arial,sans-serif;max-width:480px;margin:0 auto;padding:24px;color:#1a1a2e">
  <h2 style="margin:0 0 12px">Sua candidatura avançou</h2>
  <p>Olá, {escape(name)}!</p>
  <p>Sua candidatura para a vaga <strong>{escape(vacancy)}</strong> está agora na etapa
     <strong>{escape(stage)}</strong> (etapa {position} de {total}).</p>
  <p style="color:#555">Você pode acompanhar o andamento a qualquer momento em
     <em>Minhas candidaturas</em> no RhHub.</p>
</div>"""
        return EmailMessage.html(to, f"Sua candidatura para {vacancy}: etapa {stage}", html)
