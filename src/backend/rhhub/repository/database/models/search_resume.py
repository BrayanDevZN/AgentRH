from sqlalchemy import Float, ForeignKey, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from ..base import Base
from ..types import BigId


class SearchResume(Base):
    """Currículo salvo devolvido numa busca de candidatos (1 busca para N currículos)."""

    __tablename__ = "search_resume"
    __table_args__ = (UniqueConstraint("search_id", "saved_resume_id", name="uq_search_resume"),)

    id: Mapped[int] = mapped_column(BigId, primary_key=True, autoincrement=True)
    search_id: Mapped[int] = mapped_column(BigId, ForeignKey("search.id", ondelete="CASCADE"))
    saved_resume_id: Mapped[int] = mapped_column(BigId, ForeignKey("saved_resumes.id", ondelete="CASCADE"))
    score: Mapped[float] = mapped_column(Float, default=0, server_default="0")
