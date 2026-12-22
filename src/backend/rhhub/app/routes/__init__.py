"""Rotas da API, uma por área."""

from . import (admin, assistant, auth, candidates, companies, google, locations, misc, recommendations, resumes, saved_resumes, users,
               vacancies, vacancy_invitations)

ROUTERS = [module.router for module in (misc, auth, users, admin, companies, vacancies, resumes, saved_resumes,
                                        candidates, vacancy_invitations, recommendations, google, locations, assistant)]
