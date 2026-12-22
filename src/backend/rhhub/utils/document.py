"""Detecta (pelo conteúdo) e lê PDF e DOCX."""

from __future__ import annotations

import io
import zipfile
from enum import Enum

import exceptions as ex
from logs import log as _log

log = _log.getChild("document")

_PDF_MAGIC = b"%PDF-"
_ZIP_MAGIC = b"PK\x03\x04"


class DocumentType(Enum):
    PDF = "application/pdf"
    DOCX = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"

    @property
    def content_type(self) -> str:
        return self.value


class PdfDocxTextExtractor:
    def detect(self, content: bytes | None) -> DocumentType | None:
        """O tipo vem da assinatura do arquivo, nunca do nome ou do tipo declarado. None se não for PDF nem DOCX."""
        if not content:
            return None
        if content.startswith(_PDF_MAGIC):
            return DocumentType.PDF
        if content.startswith(_ZIP_MAGIC) and self._has_word_entry(content):
            return DocumentType.DOCX
        return None

    def extract(self, content: bytes, type_: DocumentType) -> str:
        if not content:
            log.warning("Arquivo %s vazio", type_.name)
            raise ex.Invalid("Arquivo vazio")
        try:
            text = self._pdf(content) if type_ == DocumentType.PDF else self._docx(content)
        except Exception as e:  # noqa: BLE001 - arquivo corrompido, criptografado...
            log.warning("Não foi possível ler o %s (%d bytes): %r", type_.name, len(content), e)
            raise ex.Unprocessable(f"Não foi possível ler o arquivo {type_.name}") from e
        if not text:
            log.warning("O %s não tem texto extraível (%d bytes); pode ser um arquivo escaneado", type_.name,
                        len(content))
        return text

    def extract_pages(self, content: bytes, type_: DocumentType) -> list[str]:
        """O texto separado por página. O DOCX não tem páginas fixas: vem inteiro como uma."""
        if type_ != DocumentType.PDF:
            return [self.extract(content, type_)]
        from pypdf import PdfReader

        try:
            return [(page.extract_text() or "").strip() for page in PdfReader(io.BytesIO(content)).pages]
        except Exception as e:  # noqa: BLE001 - arquivo corrompido, criptografado...
            log.warning("Não foi possível ler as páginas do PDF (%d bytes): %r", len(content), e)
            raise ex.Unprocessable("Não foi possível ler o arquivo PDF") from e

    @staticmethod
    def _pdf(content: bytes) -> str:
        from pypdf import PdfReader

        reader = PdfReader(io.BytesIO(content))
        return "\n".join((page.extract_text() or "") for page in reader.pages).strip()

    @staticmethod
    def _docx(content: bytes) -> str:
        from docx import Document

        doc = Document(io.BytesIO(content))
        parts = [p.text for p in doc.paragraphs]
        for table in doc.tables:
            for row in table.rows:
                parts.append(" ".join(cell.text for cell in row.cells))
        return "\n".join(parts).strip()

    @staticmethod
    def _has_word_entry(content: bytes) -> bool:
        """Um .docx é um zip com word/document.xml; outros zips (xlsx, jar...) não contam."""
        try:
            with zipfile.ZipFile(io.BytesIO(content)) as z:
                return "word/document.xml" in z.namelist()
        except zipfile.BadZipFile:
            log.debug("Zip inválido ao detectar DOCX")
            return False
