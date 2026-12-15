"""Repositórios SQL (PostgreSQL e SQLite com o mesmo SQL). Erros de negócio saem como DomainException.

As consultas de metadados do currículo não selecionam a coluna `file`; o arquivo só é lido por `find_file`.
"""

from __future__ import annotations

import uuid
from datetime import datetime

from rhhub.domain import exceptions as ex
from rhhub.domain import stages as stages_mod
from rhhub.domain.models import (AuthProvider, DeadLetter, DeadLetterStatus, Gender, Notification, ProfilePhoto,
                                 Resume, ResumeFile, ResumeStatus, Role, User, Vacancy, utcnow)
from rhhub.infra.database.executor import ConstraintViolation, Row, SqlExecutor


# ---------------------------------------------------------------- usuários
USER_COLUMNS = ("id, public_id, name, email, cpf, age, gender, password, two_factor, role, provider, google_sub, "
                "created_at")


def _user(r: Row) -> User:
    return User(r.long("id"), r.uuid("public_id"), r.string("name"), r.string("email"), r.string("cpf"),
                r.integer("age"), Gender(r.string("gender")) if r.string("gender") else None, r.string("password"),
                r.bool("two_factor"), Role(r.string("role")), AuthProvider(r.string("provider")),
                r.string("google_sub"), r.instant("created_at"))


def _conflict_message(detail: str) -> str:
    if "email" in detail:
        return "E-mail já cadastrado"
    if "cpf" in detail:
        return "CPF já cadastrado"
    if "google_sub" in detail:
        return "Conta Google já vinculada"
    return "Usuário já existe"


class UserRepository:
    def __init__(self, sql: SqlExecutor):
        self.sql = sql

    async def _one(self, where: str, value) -> User | None:
        row = await self.sql.one(f"SELECT {USER_COLUMNS} FROM users WHERE {where}", {"v": value})
        return _user(row) if row else None

    async def find_by_id(self, id_: int) -> User | None:
        return await self._one("id = :v", id_)

    async def find_by_public_id(self, public_id: uuid.UUID) -> User | None:
        return await self._one("public_id = :v", public_id)

    async def find_identity_by_public_id(self, public_id: uuid.UUID) -> User | None:
        """Quem está logado, sem credenciais (pode ir para o cache)."""
        user = await self.find_by_public_id(public_id)
        return user.without_credentials() if user else None

    async def find_by_email(self, email: str) -> User | None:
        return await self._one("email = :v", email)

    async def find_by_google_sub(self, sub: str) -> User | None:
        return await self._one("google_sub = :v", sub)

    async def exists_by_email(self, email: str) -> bool:
        return bool(await self.sql.query("SELECT 1 AS found FROM users WHERE email = :v LIMIT 1", {"v": email}))

    async def exists_by_cpf(self, cpf: str) -> bool:
        return bool(await self.sql.query("SELECT 1 AS found FROM users WHERE cpf = :v LIMIT 1", {"v": cpf}))

    async def find_all(self) -> list[User]:
        return [_user(r) for r in await self.sql.query(f"SELECT {USER_COLUMNS} FROM users ORDER BY id")]

    async def save(self, user: User) -> User:
        params = {"name": user.name, "email": user.email, "cpf": user.cpf, "age": user.age,
                  "gender": user.gender.value if user.gender else None, "password": user.password_hash,
                  "two_factor": user.two_factor, "role": user.role.value, "provider": user.provider.value,
                  "google_sub": user.google_sub}
        try:
            if user.id is None:
                params["public_id"] = user.public_id or uuid.uuid4()
                params["created_at"] = user.created_at or utcnow()
                rows = await self.sql.query(f"""
                    INSERT INTO users (public_id, name, email, cpf, age, gender, password, two_factor, role, provider,
                                       google_sub, created_at)
                    VALUES (:public_id, :name, :email, :cpf, :age, :gender, :password, :two_factor, :role, :provider,
                            :google_sub, :created_at)
                    RETURNING {USER_COLUMNS}""", params)
            else:
                params["id"] = user.id
                rows = await self.sql.query(f"""
                    UPDATE users SET name = :name, email = :email, cpf = :cpf, age = :age, gender = :gender,
                                     password = :password, two_factor = :two_factor, role = :role,
                                     provider = :provider, google_sub = :google_sub
                    WHERE id = :id RETURNING {USER_COLUMNS}""", params)
        except ConstraintViolation as e:
            raise ex.Conflict(_conflict_message(e.detail)) from e
        if not rows:
            raise ex.NotFound("Usuário não encontrado")
        return _user(rows[0])

    async def delete_by_public_id(self, public_id: uuid.UUID) -> None:
        await self.sql.update("DELETE FROM users WHERE public_id = :v", {"v": public_id})


# ---------------------------------------------------------------- fotos
class PhotoRepository:
    """Foto de perfil (user_photos) ou de vaga (vacancy_photos): a mesma estrutura."""

    def __init__(self, sql: SqlExecutor, table: str, key: str, missing: str):
        self.sql, self.table, self.key, self.missing = sql, table, key, missing

    async def save(self, owner_id: int, photo: ProfilePhoto) -> None:
        try:
            await self.sql.update(f"""
                INSERT INTO {self.table} ({self.key}, content, content_type, updated_at)
                VALUES (:id, :content, :content_type, :updated_at)
                ON CONFLICT ({self.key}) DO UPDATE SET content = excluded.content,
                    content_type = excluded.content_type, updated_at = excluded.updated_at""",
                                  {"id": owner_id, "content": photo.content, "content_type": photo.content_type,
                                   "updated_at": utcnow()})
        except ConstraintViolation as e:
            raise ex.NotFound(self.missing) from e

    async def find(self, owner_id: int) -> ProfilePhoto | None:
        row = await self.sql.one(f"SELECT content, content_type FROM {self.table} WHERE {self.key} = :id",
                                 {"id": owner_id})
        return ProfilePhoto(row.bytes("content"), row.string("content_type")) if row else None

    async def exists(self, owner_id: int) -> bool:
        return bool(await self.sql.query(f"SELECT 1 AS found FROM {self.table} WHERE {self.key} = :id",
                                         {"id": owner_id}))

    async def delete(self, owner_id: int) -> None:
        await self.sql.update(f"DELETE FROM {self.table} WHERE {self.key} = :id", {"id": owner_id})


# ---------------------------------------------------------------- vagas
VACANCY_COLUMNS = ("id, created_by, name, description, requirements, responsibilities, stages, expires_at, "
                   "created_at, EXISTS (SELECT 1 FROM vacancy_photos p WHERE p.vacancy_id = vacancies.id) AS has_photo, "
                   "(SELECT COUNT(*) FROM resumes r WHERE r.vacancy_id = vacancies.id) AS applicants")


def _vacancy(r: Row) -> Vacancy:
    return Vacancy(r.long("id"), r.string("name"), r.string("description"), r.string("requirements"),
                   r.string("responsibilities"), r.long("created_by"), r.instant("created_at"), r.bool("has_photo"),
                   stages_mod.parse(r.string("stages")), r.instant("expires_at"), r.integer("applicants") or 0)


class VacancyRepository:
    def __init__(self, sql: SqlExecutor):
        self.sql = sql

    async def find_by_id(self, id_: int) -> Vacancy | None:
        row = await self.sql.one(f"SELECT {VACANCY_COLUMNS} FROM vacancies WHERE id = :id", {"id": id_})
        return _vacancy(row) if row else None

    async def find_all(self) -> list[Vacancy]:
        rows = await self.sql.query(f"SELECT {VACANCY_COLUMNS} FROM vacancies ORDER BY created_at DESC, id DESC")
        return [_vacancy(r) for r in rows]

    async def exists_by_name(self, name: str) -> bool:
        return bool(await self.sql.query("SELECT 1 AS found FROM vacancies WHERE name = :name LIMIT 1",
                                         {"name": name}))

    async def save(self, v: Vacancy) -> Vacancy:
        params = {"name": v.name, "description": v.description, "requirements": v.requirements,
                  "responsibilities": v.responsibilities, "stages": stages_mod.join(v.stages),
                  "expires_at": v.expires_at, "created_by": v.created_by}
        try:
            if v.id is None:
                params["created_at"] = v.created_at or utcnow()
                rows = await self.sql.query("""
                    INSERT INTO vacancies (created_by, name, description, requirements, responsibilities, stages,
                                           expires_at, created_at)
                    VALUES (:created_by, :name, :description, :requirements, :responsibilities, :stages, :expires_at,
                            :created_at)
                    RETURNING id""", params)
            else:
                params["id"] = v.id
                rows = await self.sql.query("""
                    UPDATE vacancies SET created_by = :created_by, name = :name, description = :description,
                                         requirements = :requirements, responsibilities = :responsibilities,
                                         stages = :stages, expires_at = :expires_at
                    WHERE id = :id RETURNING id""", params)
        except ConstraintViolation as e:
            raise ex.Conflict("Já existe uma vaga com esse nome") from e
        saved = await self.find_by_id(rows[0].long("id")) if rows else None
        if saved is None:
            raise ex.NotFound("Vaga não encontrada")
        return saved

    async def delete_by_id(self, id_: int) -> None:
        await self.sql.update("DELETE FROM vacancies WHERE id = :id", {"id": id_})


# ---------------------------------------------------------------- candidaturas
RESUME_COLUMNS = "id, user_id, vacancy_id, file_name, content_type, status, reason, stage, created_at"


def _resume(r: Row) -> Resume:
    return Resume(r.long("id"), r.long("user_id"), r.long("vacancy_id"), r.string("file_name"),
                  r.string("content_type"), ResumeStatus(r.string("status")), r.string("reason"),
                  r.instant("created_at"), r.string("stage"))


class ResumeRepository:
    def __init__(self, sql: SqlExecutor):
        self.sql = sql

    async def find_by_id(self, id_: int) -> Resume | None:
        row = await self.sql.one(f"SELECT {RESUME_COLUMNS} FROM resumes WHERE id = :id", {"id": id_})
        return _resume(row) if row else None

    async def find_by_user_id(self, user_id: int) -> list[Resume]:
        rows = await self.sql.query(f"SELECT {RESUME_COLUMNS} FROM resumes WHERE user_id = :u "
                                    "ORDER BY created_at DESC, id DESC", {"u": user_id})
        return [_resume(r) for r in rows]

    async def find_all(self, status: ResumeStatus | None = None, vacancy_id: int | None = None) -> list[Resume]:
        query = f"SELECT {RESUME_COLUMNS} FROM resumes WHERE 1 = 1"
        params: dict = {}
        if status is not None:
            query += " AND status = :status"
            params["status"] = status.value
        if vacancy_id is not None:
            query += " AND vacancy_id = :vacancy_id"
            params["vacancy_id"] = vacancy_id
        rows = await self.sql.query(query + " ORDER BY created_at DESC, id DESC", params)
        return [_resume(r) for r in rows]

    async def find_file(self, id_: int) -> ResumeFile | None:
        row = await self.sql.one("SELECT file, file_name, content_type FROM resumes WHERE id = :id", {"id": id_})
        return ResumeFile(row.bytes("file"), row.string("file_name"), row.string("content_type")) if row else None

    async def exists_by_user_id_and_vacancy_id(self, user_id: int, vacancy_id: int) -> bool:
        return bool(await self.sql.query(
            "SELECT 1 AS found FROM resumes WHERE user_id = :u AND vacancy_id = :v LIMIT 1",
            {"u": user_id, "v": vacancy_id}))

    async def create(self, resume: Resume, file: bytes) -> Resume:
        try:
            rows = await self.sql.query(f"""
                INSERT INTO resumes (user_id, vacancy_id, file, file_name, content_type, status, reason, stage,
                                     created_at)
                VALUES (:user_id, :vacancy_id, :file, :file_name, :content_type, :status, :reason, :stage, :created_at)
                RETURNING {RESUME_COLUMNS}""",
                                        {"user_id": resume.user_id, "vacancy_id": resume.vacancy_id, "file": file,
                                         "file_name": resume.file_name, "content_type": resume.content_type,
                                         "status": resume.status.value, "reason": resume.reason,
                                         "stage": resume.stage, "created_at": resume.created_at or utcnow()})
        except ConstraintViolation as e:
            if "FOREIGN KEY" in e.detail or "foreign key" in e.detail:
                raise ex.NotFound("Usuário ou vaga não encontrados") from e
            raise ex.Conflict("Você já se candidatou a esta vaga") from e
        return _resume(rows[0])

    async def update_result(self, id_: int, status: ResumeStatus, reason: str | None) -> Resume:
        rows = await self.sql.query(f"UPDATE resumes SET status = :status, reason = :reason WHERE id = :id "
                                    f"RETURNING {RESUME_COLUMNS}", {"id": id_, "status": status.value,
                                                                    "reason": reason})
        if not rows:
            raise ex.NotFound("Candidatura não encontrada")
        return _resume(rows[0])

    async def update_stage(self, id_: int, stage: str) -> Resume:
        rows = await self.sql.query(f"UPDATE resumes SET stage = :stage WHERE id = :id RETURNING {RESUME_COLUMNS}",
                                    {"id": id_, "stage": stage})
        if not rows:
            raise ex.NotFound("Candidatura não encontrada")
        return _resume(rows[0])

    async def delete_by_id(self, id_: int) -> None:
        await self.sql.update("DELETE FROM resumes WHERE id = :id", {"id": id_})


# ---------------------------------------------------------------- avisos
NOTIFICATION_COLUMNS = "id, user_id, title, message, link, is_read, created_at"


def _notification(r: Row) -> Notification:
    return Notification(r.long("id"), r.long("user_id"), r.string("title"), r.string("message"), r.string("link"),
                        r.bool("is_read"), r.instant("created_at"))


class NotificationRepository:
    def __init__(self, sql: SqlExecutor):
        self.sql = sql

    async def create(self, n: Notification) -> Notification:
        try:
            rows = await self.sql.query(f"""
                INSERT INTO notifications (user_id, title, message, link, created_at)
                VALUES (:user_id, :title, :message, :link, :created_at)
                RETURNING {NOTIFICATION_COLUMNS}""",
                                        {"user_id": n.user_id, "title": n.title, "message": n.message,
                                         "link": n.link, "created_at": n.created_at or utcnow()})
        except ConstraintViolation as e:
            raise ex.NotFound("Usuário não encontrado") from e
        return _notification(rows[0])

    async def find_by_user(self, user_id: int, limit: int) -> list[Notification]:
        rows = await self.sql.query(f"SELECT {NOTIFICATION_COLUMNS} FROM notifications WHERE user_id = :u "
                                    "ORDER BY created_at DESC, id DESC LIMIT :limit", {"u": user_id, "limit": limit})
        return [_notification(r) for r in rows]

    async def count_unread(self, user_id: int) -> int:
        row = await self.sql.one("SELECT COUNT(*) AS total FROM notifications WHERE user_id = :u AND is_read = :unread",
                                 {"u": user_id, "unread": False})
        return row.long("total") if row else 0

    async def mark_read(self, id_: int, user_id: int) -> bool:
        return bool(await self.sql.query("UPDATE notifications SET is_read = :read WHERE id = :id AND user_id = :u "
                                         "RETURNING id", {"read": True, "id": id_, "u": user_id}))

    async def mark_all_read(self, user_id: int) -> None:
        await self.sql.update("UPDATE notifications SET is_read = :read WHERE user_id = :u AND is_read = :unread",
                              {"read": True, "u": user_id, "unread": False})


# ---------------------------------------------------------------- DLQ
DL_COLUMNS = ("id, topic, message_key, kafka_partition, kafka_offset, payload, error_type, error_message, attempts, "
              "status, created_at, resolved_at")


def _dead_letter(r: Row) -> DeadLetter:
    return DeadLetter(r.long("id"), r.string("topic"), r.string("message_key"), r.integer("kafka_partition"),
                      r.long("kafka_offset"), r.string("payload"), r.string("error_type"), r.string("error_message"),
                      r.integer("attempts"), DeadLetterStatus(r.string("status")), r.instant("created_at"),
                      r.instant("resolved_at"))


class DeadLetterRepository:
    def __init__(self, sql: SqlExecutor):
        self.sql = sql

    async def save(self, d: DeadLetter) -> DeadLetter:
        params = {"topic": d.topic, "message_key": d.key, "kafka_partition": d.partition, "kafka_offset": d.offset,
                  "payload": d.payload, "error_type": d.error_type, "error_message": d.error_message,
                  "attempts": d.attempts, "status": d.status.value, "created_at": d.created_at or utcnow()}
        rows = await self.sql.query(f"""
            INSERT INTO dead_letters (topic, message_key, kafka_partition, kafka_offset, payload, error_type,
                                      error_message, attempts, status, created_at)
            VALUES (:topic, :message_key, :kafka_partition, :kafka_offset, :payload, :error_type,
                    :error_message, :attempts, :status, :created_at)
            ON CONFLICT (topic, kafka_partition, kafka_offset) DO NOTHING
            RETURNING {DL_COLUMNS}""", params)
        if rows:
            return _dead_letter(rows[0])
        row = await self.sql.one(f"SELECT {DL_COLUMNS} FROM dead_letters WHERE topic = :topic "
                                 "AND kafka_partition = :kafka_partition AND kafka_offset = :kafka_offset",
                                 {"topic": d.topic, "kafka_partition": d.partition, "kafka_offset": d.offset})
        return _dead_letter(row)

    async def find_by_id(self, id_: int) -> DeadLetter | None:
        row = await self.sql.one(f"SELECT {DL_COLUMNS} FROM dead_letters WHERE id = :id", {"id": id_})
        return _dead_letter(row) if row else None

    async def find_by_key(self, topic: str, key: str) -> list[DeadLetter]:
        rows = await self.sql.query(f"SELECT {DL_COLUMNS} FROM dead_letters WHERE topic = :topic AND "
                                    "message_key = :key ORDER BY created_at DESC, id DESC",
                                    {"topic": topic, "key": key})
        return [_dead_letter(r) for r in rows]

    async def find_all(self, status: DeadLetterStatus | None = None) -> list[DeadLetter]:
        query = f"SELECT {DL_COLUMNS} FROM dead_letters"
        params = {}
        if status is not None:
            query += " WHERE status = :status"
            params["status"] = status.value
        rows = await self.sql.query(query + " ORDER BY created_at DESC, id DESC", params)
        return [_dead_letter(r) for r in rows]

    async def mark_resolved(self, id_: int) -> DeadLetter:
        rows = await self.sql.query(f"UPDATE dead_letters SET status = :status, resolved_at = :now WHERE id = :id "
                                    f"RETURNING {DL_COLUMNS}",
                                    {"id": id_, "status": DeadLetterStatus.RESOLVED.value, "now": utcnow()})
        if not rows:
            raise ex.NotFound("Registro da DLQ não encontrado")
        return _dead_letter(rows[0])


_ = datetime  # (tipo usado nas anotações dos modelos)
