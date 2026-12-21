from datetime import datetime

from sqlalchemy import Boolean, Index, false
from sqlalchemy.orm import Mapped, mapped_column

from ..base import Base
from ..types import BigId, created_at, enum_type
from .enums import ExecutionType


class Execution(Base):
    """Uma alteração em andamento (finish=False) ou já terminada no banco."""

    __tablename__ = "execution"
    __table_args__ = (Index("idx_execution_pending", "finish", "created_at"),)

    id: Mapped[int] = mapped_column(BigId, primary_key=True, autoincrement=True)
    created_at: Mapped[datetime] = created_at()
    finish: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false())
    type: Mapped[ExecutionType] = mapped_column(enum_type(ExecutionType, 10, "type"))
