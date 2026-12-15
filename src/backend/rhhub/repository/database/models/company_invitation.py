from datetime import datetime

from sqlalchemy import ForeignKey, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from ..base import Base
from ..types import BigId, created_at


class CompanyInvitation(Base):
    """Convite de funcionário para uma empresa, feito por e-mail."""

    __tablename__ = "company_invitations"
    __table_args__ = (UniqueConstraint("company_id", "email", name="uq_company_invitations"),)

    id: Mapped[int] = mapped_column(BigId, primary_key=True, autoincrement=True)
    company_id: Mapped[int] = mapped_column(BigId, ForeignKey("companies.id", ondelete="CASCADE"))
    email: Mapped[str] = mapped_column(String(255))
    permissions: Mapped[str] = mapped_column(String(100), default="", server_default="")
    invited_by: Mapped[int | None] = mapped_column(BigId, ForeignKey("users.id", ondelete="SET NULL"))
    created_at: Mapped[datetime] = created_at()
