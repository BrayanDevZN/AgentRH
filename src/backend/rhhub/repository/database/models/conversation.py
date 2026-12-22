from datetime import datetime

from sqlalchemy import ForeignKey, Index, String
from sqlalchemy.orm import Mapped, mapped_column

from ..base import Base
from ..types import BigId, created_at


class Conversation(Base):
    """Um chat do assistente: cada pessoa tem vários, cada um com o seu nome."""

    __tablename__ = "conversation"
    __table_args__ = (Index("idx_conversation_user", "user_id", "created_at"),)

    id: Mapped[int] = mapped_column(BigId, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(BigId, ForeignKey("users.id", ondelete="CASCADE"))
    name: Mapped[str] = mapped_column(String(120))
    created_at: Mapped[datetime] = created_at()
