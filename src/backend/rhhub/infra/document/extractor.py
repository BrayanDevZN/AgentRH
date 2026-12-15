"""Detecta (pelo conteúdo) e lê PDF e DOCX."""

from __future__ import annotations

import io
import zipfile

from rhhub.domain import exceptions as ex
from rhhub.domain.models import DocumentType

_PDF_MAGIC = b"%PDF-"
_ZIP_MAGIC = b"PK\x03\x04"


class PdfDocxTextExtractor:
    def detect(self, content: bytes | None) -> DocumentType | None:
        if not content:
            return None
        if content.startswith(_PDF_MAGIC):
            return DocumentType.PDF
        if content.startswith(_ZIP_MAGIC) and self._has_word_entry(content):
            return DocumentType.DOCX
        return None

    def extract(self, content: bytes, type_: DocumentType) -> str:
        try:
            return self._pdf(content) if type_ == DocumentType.PDF else self._docx(content)
        except Exception as e:  # noqa: BLE001 - arquivo corrompido, criptografado...
            raise ex.Unprocessable(f"Não foi possível ler o arquivo {type_.name}") from e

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
            return False
