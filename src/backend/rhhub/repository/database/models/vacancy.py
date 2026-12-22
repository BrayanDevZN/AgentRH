from datetime import datetime

from sqlalchemy import ForeignKey, Index, String, Text, text
from sqlalchemy.orm import Mapped, mapped_column

from ..base import Base
from ..types import BigId, UtcDateTime, created_at, enum_type
from .enums import WorkModel


class Vacancy(Base):
    """`stages` guarda as etapas do processo separadas por vírgula; o nome é único dentro da empresa."""

    __tablename__ = "vacancies"
    __table_args__ = (Index("uq_vacancies_company_name", text("COALESCE(company_id, 0)"), "name", unique=True),)

    id: Mapped[int] = mapped_column(BigId, primary_key=True, autoincrement=True)
    created_by: Mapped[int | None] = mapped_column(BigId, ForeignKey("users.id", ondelete="SET NULL"))
    company_id: Mapped[int | None] = mapped_column(BigId, ForeignKey("companies.id", ondelete="CASCADE"))
    name: Mapped[str] = mapped_column(String(160))
    description: Mapped[str] = mapped_column(Text)
    requirements: Mapped[str | None] = mapped_column(Text)
    responsibilities: Mapped[str | None] = mapped_column(Text)
    preferences: Mapped[str | None] = mapped_column(Text)  # interna: só quem gerencia a vaga vê; a IA da triagem lê
    niche: Mapped[str | None] = mapped_column(String(80))  # vazio nas vagas antigas: vale o nicho da empresa
    work_model: Mapped[WorkModel | None] = mapped_column(enum_type(WorkModel, 10, "work_model"))
    stages: Mapped[str | None] = mapped_column(Text)
    expires_at: Mapped[datetime | None] = mapped_column(UtcDateTime)
    created_at: Mapped[datetime] = created_at()

    def is_expired(self, now: datetime) -> bool:
        return self.expires_at is not None and self.expires_at <= now
