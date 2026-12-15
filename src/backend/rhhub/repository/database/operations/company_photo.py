"""Tabela company_photos."""

from ..models import CompanyPhoto
from .photo import PhotoOperations


class CompanyPhotoOperations(PhotoOperations):
    entity = "Foto da empresa"
    fk_message = "Empresa não encontrada"
    model = CompanyPhoto
    key = "company_id"
