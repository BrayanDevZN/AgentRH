"""Tabela company_photos."""

from ..database.models import CompanyPhoto
from .base import PhotoAside


class CompanyPhotoAside(PhotoAside):
    table = "company_photo"
    model = CompanyPhoto
