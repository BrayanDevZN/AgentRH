"""Tabela vacancy_photos."""

from ..database.models import VacancyPhoto
from .base import PhotoAside


class VacancyPhotoAside(PhotoAside):
    table = "vacancy_photo"
    model = VacancyPhoto
