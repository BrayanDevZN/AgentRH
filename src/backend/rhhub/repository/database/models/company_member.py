from datetime import datetime

from sqlalchemy import Boolean, ForeignKey, String, UniqueConstraint, false
from sqlalchemy.orm import Mapped, mapped_column

from ..base import Base
from ..types import BigId, created_at


class CompanyMember(Base):
    """Quem participa da empresa. `permissions` guarda os valores separados por vírgula (vacancies,resumes,...)."""

    __tablename__ = "company_members"
    __table_args__ = (UniqueConstraint("company_id", "user_id", name="uq_company_members"),)

    id: Mapped[int] = mapped_column(BigId, primary_key=True, autoincrement=True)
    company_id: Mapped[int] = mapped_column(BigId, ForeignKey("companies.id", ondelete="CASCADE"))
    user_id: Mapped[int] = mapped_column(BigId, ForeignKey("users.id", ondelete="CASCADE"))
    owner: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false())
    permissions: Mapped[str] = mapped_column(String(100), default="", server_default="")
    created_at: Mapped[datetime] = created_at()
