from datetime import datetime

from sqlalchemy import ForeignKey, Index, LargeBinary, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from ..base import Base
from ..types import BigId, created_at


class SavedResume(Base):
    """Currículo guardado no perfil do candidato, para ser encontrado por empresas."""

    __tablename__ = "saved_resumes"
    __table_args__ = (
        UniqueConstraint("user_id", "title", name="uq_saved_resumes_user_title"),
        Index("idx_saved_resumes_user", "user_id"),
    )

    id: Mapped[int] = mapped_column(BigId, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(BigId, ForeignKey("users.id", ondelete="CASCADE"))
    title: Mapped[str] = mapped_column(String(80))
    file: Mapped[bytes] = mapped_column(LargeBinary)
    file_name: Mapped[str] = mapped_column(String(255))
    content_type: Mapped[str] = mapped_column(String(120))
    pages: Mapped[str | None] = mapped_column(Text)  # JSON {"1": "texto da página 1", "2": ...}
    color: Mapped[str | None] = mapped_column(String(7))  # cor dos títulos (#RRGGBB) do PDF gerado pelo assistente
    created_at: Mapped[datetime] = created_at()
