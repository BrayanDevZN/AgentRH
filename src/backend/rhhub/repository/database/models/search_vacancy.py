from sqlalchemy import Float, ForeignKey, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from ..base import Base
from ..types import BigId


class SearchVacancy(Base):
    """Vaga devolvida numa busca de vagas (1 busca para N vagas)."""

    __tablename__ = "search_vacancy"
    __table_args__ = (UniqueConstraint("search_id", "vacancy_id", name="uq_search_vacancy"),)

    id: Mapped[int] = mapped_column(BigId, primary_key=True, autoincrement=True)
    search_id: Mapped[int] = mapped_column(BigId, ForeignKey("search.id", ondelete="CASCADE"))
    vacancy_id: Mapped[int] = mapped_column(BigId, ForeignKey("vacancies.id", ondelete="CASCADE"))
    score: Mapped[float] = mapped_column(Float, default=0, server_default="0")
