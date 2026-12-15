"""Rotas da API, uma por área."""

from . import (admin, auth, candidates, companies, google, misc, recommendations, resumes, saved_resumes, users,
               vacancies, vacancy_invitations)

ROUTERS = [module.router for module in (misc, auth, users, admin, companies, vacancies, resumes, saved_resumes,
                                        candidates, vacancy_invitations, recommendations, google)]
