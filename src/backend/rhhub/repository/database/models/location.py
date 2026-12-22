from sqlalchemy import ForeignKey, Index, String
from sqlalchemy.orm import Mapped, mapped_column

from ..base import Base
from ..types import BigId


class Location(Base):
    """Onde a vaga é: no máximo uma por vaga. Estado e cidade vêm do IBGE (validados antes de salvar); o resto é
    opcional e de texto livre. Vaga remota não precisa de local."""

    __tablename__ = "locations"
    __table_args__ = (Index("idx_locations_state_city", "state", "city"),)

    id: Mapped[int] = mapped_column(BigId, primary_key=True, autoincrement=True)
    vacancy_id: Mapped[int] = mapped_column(BigId, ForeignKey("vacancies.id", ondelete="CASCADE"), unique=True)
    state: Mapped[str] = mapped_column(String(2))  # sigla: SP, RJ...
    city: Mapped[str] = mapped_column(String(120))
    ibge_id: Mapped[int | None] = mapped_column(BigId)
    neighborhood: Mapped[str | None] = mapped_column(String(120))
    street: Mapped[str | None] = mapped_column(String(160))
    number: Mapped[str | None] = mapped_column(String(20))
    zip_code: Mapped[str | None] = mapped_column(String(9))  # 12345-678
    complement: Mapped[str | None] = mapped_column(String(120))
