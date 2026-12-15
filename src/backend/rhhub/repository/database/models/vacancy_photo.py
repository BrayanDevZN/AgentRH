from datetime import datetime

from sqlalchemy import ForeignKey, LargeBinary, String
from sqlalchemy.orm import Mapped, mapped_column

from ..base import Base
from ..types import BigId, image_type_check, updated_at


class VacancyPhoto(Base):
    __tablename__ = "vacancy_photos"
    __table_args__ = (image_type_check(),)

    vacancy_id: Mapped[int] = mapped_column(BigId, ForeignKey("vacancies.id", ondelete="CASCADE"), primary_key=True)
    content: Mapped[bytes] = mapped_column(LargeBinary)
    content_type: Mapped[str] = mapped_column(String(20))
    updated_at: Mapped[datetime] = updated_at()
