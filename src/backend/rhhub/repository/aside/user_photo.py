"""Tabela user_photos."""

from ..database.models import UserPhoto
from .base import PhotoAside


class UserPhotoAside(PhotoAside):
    table = "user_photo"
    model = UserPhoto
