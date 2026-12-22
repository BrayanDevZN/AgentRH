"""O JSON que a API devolve (snake_case). Campos nulos ficam de fora."""

from __future__ import annotations

import json

from datetime import datetime, timezone

from repository.database.models import Notification, Resume, User


def iso(value: datetime | None) -> str | None:
    if value is None:
        return None
    if isinstance(value, str):  # o que vem de um cache antigo ou de outra fonte em texto
        value = datetime.fromisoformat(value)
    utc = value.replace(tzinfo=timezone.utc) if value.tzinfo is None else value.astimezone(timezone.utc)
    return utc.strftime("%Y-%m-%dT%H:%M:%S.") + f"{utc.microsecond // 1000:03d}Z"


def _clean(view: dict) -> dict:
    return {k: v for k, v in view.items() if v is not None}


def user_view(u: User, has_photo: bool | None = None) -> dict:
    return _clean({"id": u.id, "public_id": str(u.public_id), "name": u.name, "email": u.email, "cpf": u.cpf,
                   "age": u.age, "gender": u.gender.value if u.gender else None, "two_factor": u.two_factor,
                   "role": u.role.value, "provider": u.provider.value, "has_photo": has_photo,
                   "created_at": iso(u.created_at)})


def location_view(item) -> dict | None:
    if item is None:
        return None
    return _clean({"state": item.state, "city": item.city, "label": f"{item.city}, {item.state}",
                   "neighborhood": item.neighborhood, "street": item.street, "number": item.number,
                   "zip_code": item.zip_code, "complement": item.complement})


def vacancy_view(view, admin: bool) -> dict:
    """`view` é um VacancyView. created_by, applicants e preferences só para quem gerencia a vaga."""
    v = view.vacancy
    return _clean({"id": v.id, "name": v.name, "description": v.description, "requirements": v.requirements,
                   "responsibilities": v.responsibilities, "has_photo": view.has_photo, "company_id": v.company_id,
                   "company_name": view.company_name, "stages": list(view.stages), "expires_at": iso(v.expires_at),
                   "applicants": view.applicants if admin else None, "created_by": v.created_by if admin else None,
                   "preferences": v.preferences if admin else None, "niche": v.niche or view.company_niche,
                   "work_model": v.work_model.value if v.work_model else None, "location": location_view(view.location),
                   "created_at": iso(v.created_at)})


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


def vacancy_invite_view(v) -> dict:
    """`v` é um InviteView."""
    i = v.invite
    return {"id": i.id, "vacancy_id": i.vacancy_id, "vacancy_name": v.vacancy_name, "company_id": v.company_id,
            "company_name": v.company_name, "resume_title": v.resume_title, "status": i.status.value,
            "created_at": iso(i.created_at), "responded_at": iso(i.responded_at)}


def notification_view(n: Notification) -> dict:
    return {"id": n.id, "title": n.title, "message": n.message, "link": n.link, "read": n.is_read,
            "created_at": iso(n.created_at)}


def code_body(sent) -> dict:
    """Em ENVIRONMENT=test o código vem na resposta; em produção só chega por e-mail."""
    body: dict = {"status": True}
    if sent.code is not None:
        body["code"] = sent.code
    return body


def company_view(view) -> dict:
    """`view` é um CompanyView. my_permissions só vem para membros e admins."""
    info = view.info
    c = info.company
    out = {"id": c.id, "name": c.name, "cnpj": c.cnpj, "niche": c.niche, "description": c.description,
           "website": c.website, "location": c.location, "instagram": c.instagram, "has_photo": info.has_photo,
           "members": info.members, "vacancies": info.vacancies, "created_at": iso(c.created_at)}
    if view.permissions is not None:
        out["my_permissions"] = sorted(p.value for p in view.permissions)
        out["is_owner"] = view.owner
        out["is_member"] = view.member
    return _clean(out)


def member_view(m) -> dict:
    """`m` é um MemberView."""
    return {"user_id": str(m.user.public_id), "name": m.user.name, "email": m.user.email, "owner": m.member.owner,
            "permissions": sorted(p.value for p in m.permissions), "created_at": iso(m.member.created_at)}


def invitation_view(v) -> dict:
    """`v` é um InvitationView."""
    i = v.invitation
    return {"id": i.id, "company_id": i.company_id, "company_name": v.company_name, "email": i.email,
            "permissions": sorted(p.value for p in v.permissions), "created_at": iso(i.created_at)}


def conversation_view(c) -> dict:
    return {"id": c.id, "name": c.name, "created_at": iso(c.created_at)}


def chat_file_view(f) -> dict:
    return {"id": f.id, "name": f.file_name, "type": f.type.value, "content_type": f.content_type}


def chat_view(chat, files) -> dict:
    return {"id": chat.id, "type": chat.type.value, "user": chat.user_message, "assistant": chat.assistant_message,
            "files": [chat_file_view(f) for f in files], "resumes": json.loads(chat.resumes or "[]"),
            "created_at": iso(chat.created_at)}
