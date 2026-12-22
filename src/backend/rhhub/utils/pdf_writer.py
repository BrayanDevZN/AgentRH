"""Monta um PDF A4 a partir das páginas em Markdown simples: títulos (#, ##, ###), tópicos (- ou *) e **negrito**.
Com uma cor, os títulos e os marcadores saem coloridos; o texto continua preto. Cada item é uma folha: se não couber,
margens, espaços e letras diminuem até um limite."""

from __future__ import annotations

import io
import re
from xml.sax.saxutils import escape

import exceptions as ex
from logs import log as _log

log = _log.getChild("pdf_writer")

_CONTROL = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")
_HEADING = re.compile(r"(#{1,3})\s+(.*)")
_BULLET = re.compile(r"[-*•]\s+(.*)")
_BOLD = re.compile(r"\*\*(.+?)\*\*")
_COLOR = re.compile(r"#[0-9a-fA-F]{6}")
_SCALES = (1.0, 0.92, 0.85, 0.78, 0.72)  # abaixo disso fica difícil de ler


def _clean(text: str) -> str:
    """A fonte padrão do PDF só tem os caracteres latinos (cp1252): o resto (emojis, por exemplo) sai."""
    return _CONTROL.sub("", text or "").encode("cp1252", "ignore").decode("cp1252").strip()


def _markup(text: str) -> str:
    return _BOLD.sub(r"<b>\1</b>", escape(text))


def build_pdf(pages: list[str], color: str | None = None) -> bytes:
    """Cada item é uma página. Um item que não couber numa folha continua na seguinte."""
    cleaned = [page for page in map(_clean, pages or []) if page]
    if not cleaned:
        log.warning("PDF pedido sem conteúdo")
        raise ex.Invalid("O currículo está sem conteúdo.")
    color = (color or "").strip()
    if color and not _COLOR.fullmatch(color):
        log.warning("Cor de PDF inválida: %r", color[:20])
        raise ex.Invalid("A cor precisa estar no formato #RRGGBB.")
    try:
        for scale in _SCALES:
            content, sheets = _render(cleaned, color, scale)
            if sheets <= len(cleaned):
                return content
    except Exception as e:  # noqa: BLE001 - qualquer falha da biblioteca
        log.error("Não foi possível montar o PDF: %r", e)
        raise ex.Unprocessable("Não foi possível montar o arquivo do currículo.") from e
    log.warning("Currículo não cabe em %d página(s): saíram %d", len(cleaned), sheets)
    raise ex.Unprocessable(f"The text does not fit in {len(cleaned)} page(s). Shorten it or split it in more pages.")


def fit_pages(pages: list[str], color: str | None = None) -> list[str]:
    """As mesmas páginas, se couberem. Senão, o que sobra de cada uma é empurrado para a página seguinte."""
    try:
        build_pdf(pages, color)
        return pages
    except ex.Unprocessable:
        pass
    fitted = [part for page in map(_clean, pages) if page for part in _split(page.splitlines())]
    build_pdf(fitted, color)
    log.info("Currículo não cabia em %d página(s): ficou com %d", len(pages), len(fitted))
    return fitted


def _split(lines: list[str]) -> list[str]:
    """Enche uma folha, no tamanho normal, e joga o resto para a próxima; de preferência quebra antes de uma seção."""
    def fits(count: int) -> bool:
        try:
            return _render(["\n".join(lines[:count])], "", 1.0)[1] <= 1
        except Exception as e:  # noqa: BLE001 - qualquer falha da biblioteca
            log.error("Não foi possível montar o PDF: %r", e)
            raise ex.Unprocessable("Não foi possível montar o arquivo do currículo.") from e

    if fits(len(lines)):
        return ["\n".join(lines)]
    low, high = 1, len(lines) - 1  # quantas linhas cabem na primeira folha
    while low < high:
        middle = (low + high + 1) // 2
        low, high = (middle, high) if fits(middle) else (low, middle - 1)
    if len(lines) < 2 or not fits(low):  # um parágrafo maior que a folha: não há onde quebrar
        log.warning("Currículo com um parágrafo maior que a página")
        raise ex.Unprocessable("A paragraph is bigger than one page. Break it into shorter lines.")
    # a última seção que começa na parte que cabe, se não deixar a folha quase vazia
    cut = next((i for i in range(low, low // 2, -1) if lines[i].lstrip().startswith("#")), low)
    while cut > 1 and (not lines[cut - 1].strip() or lines[cut - 1].lstrip().startswith("#")):
        cut -= 1  # título não fica sozinho no fim da folha
    return ["\n".join(lines[:cut]).strip(), *_split(lines[cut:])]


def _render(pages: list[str], color: str, scale: float) -> tuple[bytes, int]:
    """O PDF nesse tamanho e quantas folhas ele ocupou."""
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import getSampleStyleSheet
    from reportlab.platypus import PageBreak, Paragraph, SimpleDocTemplate

    styles = getSampleStyleSheet()  # uma cópia nova a cada chamada
    for name in ("Title", "Heading2", "Heading3", "BodyText", "Bullet"):
        style = styles[name]
        for attr in ("fontSize", "leading", "spaceBefore", "spaceAfter"):
            setattr(style, attr, getattr(style, attr) * scale)
    if color:
        from reportlab.lib.colors import HexColor

        for name in ("Title", "Heading2", "Heading3"):
            styles[name].textColor = HexColor(color)
        styles["Bullet"].bulletColor = HexColor(color)
    story: list = []
    for number, page in enumerate(pages):
        if number:
            story.append(PageBreak())
        for raw in page.splitlines():
            line = raw.strip()
            if not line or line == "---":
                continue
            if heading := _HEADING.fullmatch(line):
                style = styles["Title" if len(heading[1]) == 1 else f"Heading{len(heading[1])}"]
                story.append(Paragraph(escape(heading[2].replace("**", "")), style))
            elif bullet := _BULLET.fullmatch(line):
                story.append(Paragraph(_markup(bullet[1]), styles["Bullet"], bulletText="•"))
            else:
                story.append(Paragraph(_markup(line), styles["BodyText"]))
    buffer = io.BytesIO()
    margin = 72 * scale * scale
    document = SimpleDocTemplate(buffer, pagesize=A4, leftMargin=margin, rightMargin=margin, topMargin=margin,
                                 bottomMargin=margin)
    document.build(story)
    return buffer.getvalue(), document.page
