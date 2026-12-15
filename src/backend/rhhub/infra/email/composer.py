"""Templates HTML de resources/templates. {{name}} e {{code}} entram escapados."""

from __future__ import annotations

import re
from pathlib import Path

from rhhub.domain.auth import CodePurpose
from rhhub.domain.models import EmailMessage, ProfilePhoto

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
        self._stage = (base / "stage_changed.html").read_text(encoding="utf-8")

    def verification_code(self, purpose: CodePurpose, to: str, name: str, code: str) -> EmailMessage:
        html = self._templates[purpose].replace("{{name}}", escape(name)).replace("{{code}}", escape(code))
        return EmailMessage.html(to, _SUBJECTS[purpose], html)

    def stage_changed(self, to: str, name: str, vacancy: str, stage: str, position: int, total: int,
                      company: str | None = None, image: ProfilePhoto | None = None) -> EmailMessage:
        percent = max(5, min(100, round(position / total * 100))) if total else 100
        html = (self._stage.replace("{{brand}}", brand_header(company, vacancy, image is not None))
                .replace("{{company_phrase}}", f" na <strong>{escape(company)}</strong>" if company else "")
                .replace("{{name}}", escape(name)).replace("{{vacancy}}", escape(vacancy))
                .replace("{{stage}}", escape(stage)).replace("{{position}}", str(position))
                .replace("{{total}}", str(total)).replace("{{percent}}", str(percent)))
        return EmailMessage.html(to, f"Sua candidatura para {vacancy}: etapa {stage}", html, image)

    def analysis_result(self, to: str, subject: str, html: str, vacancy: str, company: str | None = None,
                        image: ProfilePhoto | None = None) -> EmailMessage:
        """E-mail do resultado da triagem (escrito pela IA) com a logo e o nome da empresa no topo."""
        return EmailMessage.html(to, subject, add_brand(html, company, vacancy, image is not None), image)


def brand_header(company: str | None, vacancy: str, has_image: bool) -> str:
    """Logo (se houver) + nome da empresa + vaga. A imagem vai junto no e-mail (cid:brand-image)."""
    logo = ""
    if has_image:
        logo = ('<td style="width:52px; padding-right:14px;"><img src="cid:brand-image" width="52" height="52" '
                f'alt="{escape(company or vacancy)}" style="display:block; width:52px; height:52px; border-radius:13px; '
                'object-fit:cover; background-color:#ffffff; border:0;"></td>')
    title = escape(company) if company else "Portal de Recrutamento"
    return ('<table role="presentation" cellspacing="0" cellpadding="0" border="0"><tr>' + logo +
            f'<td style="color:#ffffff; font-size:16px; line-height:21px; font-weight:700; letter-spacing:0.2px;">{title}'
            '<div style="margin-top:3px; color:#a5b4fc; font-size:11px; line-height:15px; font-weight:400; '
            f'letter-spacing:0.8px; text-transform:uppercase;">{escape(vacancy)}</div></td></tr></table>')


_BODY_OPEN = re.compile(r"<body\b[^>]*>", re.I)


def add_brand(html: str, company: str | None, vacancy: str, has_image: bool) -> str:
    """Põe a faixa da empresa logo depois de <body>, sem mexer no texto que a IA escreveu."""
    if not company and not has_image:
        return html
    band = ('<table role="presentation" width="100%" cellspacing="0" cellpadding="0" border="0" '
            'style="width:100%;"><tr><td align="center" style="padding:24px 16px 0;">'
            '<table role="presentation" width="100%" cellspacing="0" cellpadding="0" border="0" '
            'style="width:100%; max-width:620px; background-color:#172554; border-radius:16px;">'
            f'<tr><td style="padding:18px 26px;">{brand_header(company, vacancy, has_image)}</td></tr>'
            '</table></td></tr></table>')
    match = _BODY_OPEN.search(html)
    return html if match is None else html[:match.end()] + band + html[match.end():]
