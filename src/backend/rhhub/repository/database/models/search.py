from datetime import datetime

from sqlalchemy import ForeignKey, Index, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from ..base import Base
from ..types import BigId, UtcDateTime, created_at, enum_type, utcnow
from .enums import SearchType


class Search(Base):
    """Uma busca feita por alguém. `type` diz o que foi buscado: vagas (vacancy) ou currículos (resume)."""

    __tablename__ = "search"
    # uma busca por currículo (vagas) ou por vaga (currículos) de cada usuário: refazer atualiza a mesma
    __table_args__ = (Index("idx_search_user", "user_id", "created_at"),
                      UniqueConstraint("user_id", "saved_resume_id", name="uq_search_resume_source"),
                      UniqueConstraint("user_id", "vacancy_id", name="uq_search_vacancy_source"))

    id: Mapped[int] = mapped_column(BigId, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(BigId, ForeignKey("users.id", ondelete="CASCADE"))
    type: Mapped[SearchType] = mapped_column(enum_type(SearchType, 10, "type"))
    created_at: Mapped[datetime] = created_at()
    # o que foi usado na busca: o currículo (type=vacancy) ou a vaga (type=resume)
    saved_resume_id: Mapped[int | None] = mapped_column(BigId, ForeignKey("saved_resumes.id", ondelete="CASCADE"))
    vacancy_id: Mapped[int | None] = mapped_column(BigId, ForeignKey("vacancies.id", ondelete="CASCADE"))
    updated_at: Mapped[datetime | None] = mapped_column(UtcDateTime, default=utcnow)

    @property
    def source_id(self) -> int | None:
        return self.saved_resume_id if self.type == SearchType.VACANCY else self.vacancy_id
