"""Tabela user_photos."""

from ..models import UserPhoto
from .photo import PhotoOperations


class UserPhotoOperations(PhotoOperations):
    entity = "Foto do usuário"
    fk_message = "Usuário não encontrado"
    model = UserPhoto
    key = "user_id"
