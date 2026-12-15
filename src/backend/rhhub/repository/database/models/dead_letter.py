from datetime import datetime

from sqlalchemy import BigInteger, Index, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from ..base import Base
from ..types import BigId, UtcDateTime, created_at, enum_type
from .enums import DeadLetterStatus


class DeadLetter(Base):
    """Mensagem do Kafka que falhou todas as tentativas e foi para a DLQ."""

    __tablename__ = "dead_letters"
    __table_args__ = (
        UniqueConstraint("topic", "kafka_partition", "kafka_offset", name="uq_dead_letters_origin"),
        Index("idx_dead_letters_key", "topic", "message_key"),
        Index("idx_dead_letters_status", "status"),
    )

    id: Mapped[int] = mapped_column(BigId, primary_key=True, autoincrement=True)
    topic: Mapped[str] = mapped_column(String(120))
    message_key: Mapped[str | None] = mapped_column(String(255))
    kafka_partition: Mapped[int | None] = mapped_column(Integer)
    kafka_offset: Mapped[int | None] = mapped_column(BigInteger)
    payload: Mapped[str] = mapped_column(Text)
    error_type: Mapped[str] = mapped_column(String(255))
    error_message: Mapped[str | None] = mapped_column(Text)
    attempts: Mapped[int] = mapped_column(Integer, default=1, server_default="1")
    status: Mapped[DeadLetterStatus] = mapped_column(enum_type(DeadLetterStatus, 10, "status"),
                                                     default=DeadLetterStatus.FAILED,
                                                     server_default=DeadLetterStatus.FAILED.value)
    created_at: Mapped[datetime] = created_at()
    resolved_at: Mapped[datetime | None] = mapped_column(UtcDateTime)
