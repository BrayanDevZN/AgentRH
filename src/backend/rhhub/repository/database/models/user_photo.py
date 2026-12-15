from datetime import datetime

from sqlalchemy import ForeignKey, LargeBinary, String
from sqlalchemy.orm import Mapped, mapped_column

from ..base import Base
from ..types import BigId, image_type_check, updated_at


class UserPhoto(Base):
    __tablename__ = "user_photos"
    __table_args__ = (image_type_check(),)

    user_id: Mapped[int] = mapped_column(BigId, ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    content: Mapped[bytes] = mapped_column(LargeBinary)
    content_type: Mapped[str] = mapped_column(String(20))
    updated_at: Mapped[datetime] = updated_at()
