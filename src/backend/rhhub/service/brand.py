"""Nome da empresa e imagem que acompanham os e-mails de uma vaga: a foto da vaga, ou a logo da empresa."""

from __future__ import annotations

from logs import log as _log

log = _log.getChild("service.brand")


class VacancyBrand:
    def __init__(self, company_aside, vacancy_photo_aside, company_photo_aside):
        self.companies, self.vacancy_photos, self.company_photos = company_aside, vacancy_photo_aside, company_photo_aside

    async def of(self, vacancy) -> tuple[str | None, tuple[bytes, str] | None]:
        """(nome da empresa, (imagem, content type)). A imagem é um extra: se não puder ser lida, o e-mail sai sem."""
        company_name, image = None, None
        try:
            if vacancy.company_id is not None:
                company = await self.companies.find_by_id(vacancy.company_id)
                company_name = company.name if company else None
            photo = await self.vacancy_photos.find(vacancy.id) if vacancy.id is not None else None
            if photo is None and vacancy.company_id is not None:
                photo = await self.company_photos.find(vacancy.company_id)
            if photo is not None:
                image = (photo.content, photo.content_type)
        except Exception as e:  # noqa: BLE001 - nunca derruba o envio do e-mail
            log.warning("Vaga %s: marca do e-mail não carregada: %r", vacancy.id, e)
        return company_name, image
