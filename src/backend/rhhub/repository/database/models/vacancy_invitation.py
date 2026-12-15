from datetime import datetime

from sqlalchemy import ForeignKey, Index, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from ..base import Base
from ..types import BigId, UtcDateTime, created_at, enum_type
from .enums import InviteStatus


class VacancyInvitation(Base):
    """Convite de uma empresa para um candidato se candidatar a uma vaga."""

    __tablename__ = "vacancy_invitations"
    __table_args__ = (
        UniqueConstraint("vacancy_id", "user_id", name="uq_vacancy_invitations"),
        Index("idx_vacancy_invitations_user", "user_id"),
    )

    id: Mapped[int] = mapped_column(BigId, primary_key=True, autoincrement=True)
    vacancy_id: Mapped[int] = mapped_column(BigId, ForeignKey("vacancies.id", ondelete="CASCADE"))
    user_id: Mapped[int] = mapped_column(BigId, ForeignKey("users.id", ondelete="CASCADE"))
    saved_resume_id: Mapped[int | None] = mapped_column(BigId, ForeignKey("saved_resumes.id", ondelete="SET NULL"))
    invited_by: Mapped[int | None] = mapped_column(BigId, ForeignKey("users.id", ondelete="SET NULL"))
    status: Mapped[InviteStatus] = mapped_column(enum_type(InviteStatus, 10, "status"), default=InviteStatus.PENDING,
                                                 server_default=InviteStatus.PENDING.value)
    created_at: Mapped[datetime] = created_at()
    responded_at: Mapped[datetime | None] = mapped_column(UtcDateTime)
