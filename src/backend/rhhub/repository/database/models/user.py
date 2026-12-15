import uuid
from datetime import datetime

from sqlalchemy import Boolean, CheckConstraint, Integer, String, Uuid, false
from sqlalchemy.orm import Mapped, mapped_column

from ..base import Base
from ..types import BigId, created_at, enum_type
from .enums import AuthProvider, Gender, Role


class User(Base):
    __tablename__ = "users"
    __table_args__ = (
        CheckConstraint("provider <> 'local' OR password IS NOT NULL", name="local_has_password"),
    )

    id: Mapped[int] = mapped_column(BigId, primary_key=True, autoincrement=True)
    public_id: Mapped[uuid.UUID] = mapped_column(Uuid, default=uuid.uuid4, unique=True)
    name: Mapped[str] = mapped_column(String(120))
    email: Mapped[str] = mapped_column(String(255), unique=True)
    cpf: Mapped[str | None] = mapped_column(String(11), unique=True)
    age: Mapped[int | None] = mapped_column(Integer)
    gender: Mapped[Gender | None] = mapped_column(enum_type(Gender, 10, "gender"))
    password: Mapped[str | None] = mapped_column(String(100))
    two_factor: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false())
    role: Mapped[Role] = mapped_column(enum_type(Role, 10, "role"), default=Role.USER, server_default=Role.USER.value)
    provider: Mapped[AuthProvider] = mapped_column(enum_type(AuthProvider, 10, "provider"), default=AuthProvider.LOCAL,
                                                   server_default=AuthProvider.LOCAL.value)
    google_sub: Mapped[str | None] = mapped_column(String(64), unique=True)
    created_at: Mapped[datetime] = created_at()

    @property
    def is_admin(self) -> bool:
        return self.role == Role.ADMIN

    @property
    def is_google(self) -> bool:
        return self.provider == AuthProvider.GOOGLE
