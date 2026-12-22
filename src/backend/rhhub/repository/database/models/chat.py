from datetime import datetime

from sqlalchemy import ForeignKey, Index, Text
from sqlalchemy.orm import Mapped, mapped_column

from ..base import Base
from ..types import BigId, created_at, enum_type
from .enums import ChatType


class Chat(Base):
    """Uma troca da conversa: a mensagem da pessoa e a resposta do assistente."""

    __tablename__ = "chat"
    __table_args__ = (Index("idx_chat_conversation", "conversation_id", "created_at"),)

    id: Mapped[int] = mapped_column(BigId, primary_key=True, autoincrement=True)
    conversation_id: Mapped[int] = mapped_column(BigId, ForeignKey("conversation.id", ondelete="CASCADE"))
    type: Mapped[ChatType] = mapped_column(enum_type(ChatType, 10, "type"), default=ChatType.TEXT,
                                           server_default=ChatType.TEXT.value)  # o que a pessoa mandou
    user_message: Mapped[str] = mapped_column(Text)
    assistant_message: Mapped[str] = mapped_column(Text)
    resumes: Mapped[str | None] = mapped_column(Text)  # JSON dos currículos criados ou atualizados nesta troca
    created_at: Mapped[datetime] = created_at()
