from sqlalchemy import ForeignKey, Index
from sqlalchemy.orm import Mapped, mapped_column

from ..base import Base
from ..types import BigId


class ExecResume(Base):
    """Qual registro a execução altera. Sem chave estrangeira para ele: o histórico fica mesmo depois de apagado, e
    num insert o id só é conhecido no fim."""

    __tablename__ = "exec_resume"
    __table_args__ = (Index("idx_exec_resume_execution", "execution_id"),)

    id: Mapped[int] = mapped_column(BigId, primary_key=True, autoincrement=True)
    execution_id: Mapped[int] = mapped_column(BigId, ForeignKey("execution.id", ondelete="CASCADE"))
    resume_id: Mapped[int | None] = mapped_column(BigId)
