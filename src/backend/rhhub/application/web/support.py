"""Cookies de sessão, usuário logado, leitura de upload, erros padronizados e as visões (JSON) da API."""

from __future__ import annotations

import uuid
from datetime import datetime, timezone

from fastapi import Request, UploadFile
from fastapi.responses import JSONResponse

from rhhub.domain import exceptions as ex
from rhhub.domain.auth import TokenType
from rhhub.domain.models import Invitation, Membership, Notification, Resume, User, Vacancy

USER_ATTRIBUTE = "rhhub_public_id"
_REASONS = {400: "Bad Request", 401: "Unauthorized", 403: "Forbidden", 404: "Not Found", 405: "Method Not Allowed",
            409: "Conflict", 413: "Payload Too Large", 415: "Unsupported Media Type", 422: "Unprocessable Entity",
            429: "Too Many Requests", 500: "Internal Server Error", 502: "Bad Gateway"}
_FRIENDLY = {404: "Rota não encontrada.", 405: "Método não permitido.", 415: "Tipo de conteúdo não suportado.",
             413: "Arquivo grande demais."}


def error_response(request: Request, status: int, message: str) -> JSONResponse:
    """Todo erro vira {status, error, message, path} (sem detalhe interno nos 500)."""
    return JSONResponse({"status": status, "error": _REASONS.get(status, "Error"), "message": message,
                         "path": request.url.path}, status_code=status)


def friendly(status: int) -> str:
    return _FRIENDLY.get(status, "Requisição inválida.")


# ---- cookies ----
class Cookies:
    def __init__(self, secure: bool, same_site: str):
        self.secure = secure
        self.same_site = same_site.lower()

    def _set(self, response, name, value, path, same_site, max_age):
        response.set_cookie(name, value, max_age=max_age, path=path, secure=self.secure, httponly=True,
                            samesite=same_site)

    @staticmethod
    def _path(type_: TokenType) -> str:
        return "/" if type_ == TokenType.ACCESS else "/api/auth"

    def set(self, response, type_: TokenType, token: str) -> None:
        self._set(response, type_.cookie, token, self._path(type_), self.same_site,
                  int(type_.lifetime.total_seconds()))

    def set_landing(self, response, type_: TokenType, token: str) -> None:
        """Cookie aberto na volta do Google: o navegador descarta SameSite=Strict numa cadeia vinda de outro site."""
        self._set(response, type_.cookie, token, self._path(type_), "lax", int(type_.lifetime.total_seconds()))

    def expire(self, response, type_: TokenType) -> None:
        self._set(response, type_.cookie, "", self._path(type_), self.same_site, 0)

    def clear_session(self, response) -> None:
        for type_ in TokenType:
            self.expire(response, type_)

    def state(self, response, value: str, clear: bool = False) -> None:
        """O state do OAuth volta numa navegação vinda do Google, então é Lax, e só vale 10 minutos."""
        self._set(response, "X-oauth_state", value, "/login/oauth2", "lax", 0 if clear else 600)

    def open_session(self, response, session) -> None:
        self.set(response, TokenType.ACCESS, session.access_token)
        self.set(response, TokenType.REFRESH, session.refresh_token)

    def open_google_session(self, response, session) -> None:
        self.set_landing(response, TokenType.ACCESS, session.access_token)
        self.set_landing(response, TokenType.REFRESH, session.refresh_token)


# ---- entrada ----
def parse_id(raw: str | None, what: str) -> int:
    try:
        return int(str(raw).strip())
    except (ValueError, TypeError):
        raise ex.Invalid(f"{what} inválido.") from None


def parse_uuid(raw: str) -> uuid.UUID:
    try:
        return uuid.UUID(raw)
    except ValueError:
        raise ex.Invalid("Identificador inválido.") from None


async def read_upload(file: UploadFile | None, max_bytes: int, too_big: str) -> bytes:
    """Lê o arquivo na memória, recusando o que passar de max_bytes sem carregar o resto."""
    if file is None:
        return b""
    data = await file.read(max_bytes + 1)
    if len(data) > max_bytes:
        raise ex.Invalid(too_big)
    return data


# ---- saída (snake_case, como a DOCUMENTACAO.md) ----
def iso(value: datetime | None) -> str | None:
    if value is None:
        return None
    utc = value.astimezone(timezone.utc)
    return utc.strftime("%Y-%m-%dT%H:%M:%S.") + f"{utc.microsecond // 1000:03d}Z"


def user_view(u: User, has_photo: bool | None = None) -> dict:
    view = {"id": u.id, "public_id": str(u.public_id), "name": u.name, "email": u.email, "cpf": u.cpf, "age": u.age,
            "gender": u.gender.value if u.gender else None, "two_factor": u.two_factor, "role": u.role.value,
            "provider": u.provider.value, "has_photo": has_photo, "created_at": iso(u.created_at)}
    return {k: v for k, v in view.items() if v is not None}  # NON_NULL, como no Jackson


def vacancy_view(v: Vacancy, admin: bool) -> dict:
    view = {"id": v.id, "name": v.name, "description": v.description, "requirements": v.requirements,
            "responsibilities": v.responsibilities, "has_photo": v.has_photo, "company_id": v.company_id, "company_name": v.company_name, "stages": list(v.stages),
            "expires_at": iso(v.expires_at), "applicants": v.applicants if admin else None,
            "created_by": v.created_by if admin else None, "created_at": iso(v.created_at)}
    return {k: val for k, val in view.items() if val is not None}


def resume_view(r: Resume) -> dict:
    return {"id": r.id, "user_id": r.user_id, "vacancy_id": r.vacancy_id, "file_name": r.file_name,
            "content_type": r.content_type, "status": r.status.value, "reason": r.reason, "stage": r.stage,
            "created_at": iso(r.created_at)}


def saved_resume_view(r) -> dict:
    return {"id": r.id, "title": r.title, "file_name": r.file_name, "content_type": r.content_type,
            "created_at": iso(r.created_at)}


def candidate_view(hit) -> dict:
    view = {"saved_resume_id": hit.saved.id, "title": hit.saved.title, "candidate_name": hit.candidate_name,
            "content_type": hit.saved.content_type, "score": round(hit.score, 4)}
    if hit.invite_status:
        view["invite_status"] = hit.invite_status
    return view


def vacancy_invite_view(i) -> dict:
    return {"id": i.id, "vacancy_id": i.vacancy_id, "vacancy_name": i.vacancy_name, "company_id": i.company_id,
            "company_name": i.company_name, "resume_title": i.resume_title, "status": i.status.value,
            "created_at": iso(i.created_at), "responded_at": iso(i.responded_at)}


def notification_view(n: Notification) -> dict:
    return {"id": n.id, "title": n.title, "message": n.message, "link": n.link, "read": n.read,
            "created_at": iso(n.created_at)}


def code_body(sent) -> dict:
    """Em ENVIRONMENT=test o código vem na resposta; em produção só chega por e-mail."""
    body: dict = {"status": True}
    if sent.code is not None:
        body["code"] = sent.code
    return body


def company_view(view) -> dict:
    """`view` é um CompanyView. my_permissions só vem para membros e admins (a lista de permissões da pessoa)."""
    c = view.company
    out = {"id": c.id, "name": c.name, "cnpj": c.cnpj, "niche": c.niche, "description": c.description,
           "website": c.website, "location": c.location, "instagram": c.instagram, "has_photo": c.has_photo, "members": c.members,
           "vacancies": c.vacancies, "created_at": iso(c.created_at)}
    if view.permissions is not None:
        out["my_permissions"] = sorted(p.value for p in view.permissions)
        out["is_owner"] = view.owner
    return {k: v for k, v in out.items() if v is not None}


def member_view(m: Membership) -> dict:
    return {"user_id": str(m.user_public_id), "name": m.user_name, "email": m.user_email, "owner": m.owner,
            "permissions": sorted(p.value for p in m.permissions), "created_at": iso(m.created_at)}


def invitation_view(i: Invitation) -> dict:
    return {"id": i.id, "company_id": i.company_id, "company_name": i.company_name, "email": i.email,
            "permissions": sorted(p.value for p in i.permissions), "created_at": iso(i.created_at)}
