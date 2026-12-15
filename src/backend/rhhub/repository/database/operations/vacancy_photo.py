"""Tabela vacancy_photos."""

from ..models import VacancyPhoto
from .photo import PhotoOperations


class VacancyPhotoOperations(PhotoOperations):
    entity = "Foto da vaga"
    fk_message = "Vaga não encontrada"
    model = VacancyPhoto
    key = "vacancy_id"
