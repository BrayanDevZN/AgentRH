from datetime import datetime

from sqlalchemy import ForeignKey, Index, LargeBinary, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from ..base import Base
from ..types import BigId, created_at, enum_type
from .enums import ChatType


class ChatFile(Base):
    """Arquivo ou imagem que a pessoa anexou numa conversa. `text` é o texto extraído do arquivo (PDF, DOCX): é o que
    a IA lê com a tool `read_file`; a troca (`chat`) guarda só o nome. `chat_id` fica vazio até o consumer gravar a
    troca, mas o arquivo já pertence à conversa desde o envio."""

    __tablename__ = "files"
    __table_args__ = (Index("idx_files_conversation", "conversation_id"), Index("idx_files_chat", "chat_id"))

    id: Mapped[int] = mapped_column(BigId, primary_key=True, autoincrement=True)
    conversation_id: Mapped[int] = mapped_column(BigId, ForeignKey("conversation.id", ondelete="CASCADE"))
    chat_id: Mapped[int | None] = mapped_column(BigId, ForeignKey("chat.id", ondelete="CASCADE"))
    type: Mapped[ChatType] = mapped_column(enum_type(ChatType, 10, "type"))  # file ou image
    file_name: Mapped[str] = mapped_column(String(255))
    content_type: Mapped[str] = mapped_column(String(120))
    content: Mapped[bytes] = mapped_column(LargeBinary)
    text: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = created_at()
