"""Nome da empresa e imagem que acompanham os e-mails de uma vaga: a foto da vaga, ou a logo da empresa."""

from __future__ import annotations

import logging

from rhhub.domain.models import ProfilePhoto, Vacancy

log = logging.getLogger(__name__)


class VacancyBrand:
    def __init__(self, vacancy_photos, company_photos):
        self.vacancy_photos, self.company_photos = vacancy_photos, company_photos

    async def of(self, vacancy: Vacancy) -> tuple[str | None, ProfilePhoto | None]:
        """A imagem é um extra: se não puder ser lida, o e-mail sai sem ela."""
        image = None
        try:
            if vacancy.has_photo and vacancy.id is not None:
                image = await self.vacancy_photos.find(vacancy.id)
            if image is None and vacancy.company_id is not None:
                image = await self.company_photos.find(vacancy.company_id)
        except Exception as e:  # noqa: BLE001
            log.warning("Vaga %s: imagem do e-mail não carregada: %r", vacancy.id, e)
        return vacancy.company_name, image
