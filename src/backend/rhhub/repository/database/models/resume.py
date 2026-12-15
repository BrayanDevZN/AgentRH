from datetime import datetime

from sqlalchemy import ForeignKey, Index, LargeBinary, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from ..base import Base
from ..types import BigId, created_at, enum_type
from .enums import ResumeStatus


class Resume(Base):
    """Candidatura: o currículo enviado para uma vaga. Uma por usuário em cada vaga."""

    __tablename__ = "resumes"
    __table_args__ = (
        UniqueConstraint("user_id", "vacancy_id", name="uq_resumes_user_vacancy"),
        Index("idx_resumes_vacancy", "vacancy_id"),
        Index("idx_resumes_status", "status"),
    )

    id: Mapped[int] = mapped_column(BigId, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(BigId, ForeignKey("users.id", ondelete="CASCADE"))
    vacancy_id: Mapped[int] = mapped_column(BigId, ForeignKey("vacancies.id", ondelete="CASCADE"))
    file: Mapped[bytes] = mapped_column(LargeBinary)
    file_name: Mapped[str] = mapped_column(String(255))
    content_type: Mapped[str] = mapped_column(String(120))
    status: Mapped[ResumeStatus] = mapped_column(enum_type(ResumeStatus, 10, "status"), default=ResumeStatus.PENDING,
                                                 server_default=ResumeStatus.PENDING.value)
    reason: Mapped[str | None] = mapped_column(Text)
    stage: Mapped[str] = mapped_column(String(60), default="Triagem", server_default="Triagem")
    created_at: Mapped[datetime] = created_at()
