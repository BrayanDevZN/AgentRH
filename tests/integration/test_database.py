import uuid

import pytest

from rhhub.domain import exceptions as ex
from rhhub.domain.models import (DeadLetter, Notification, ProfilePhoto, Resume, ResumeStatus, Role, Vacancy)
from rhhub.infra.database.executor import SqlExecutor
from rhhub.infra.database.repositories import (DeadLetterRepository, NotificationRepository, PhotoRepository,
                                               ResumeRepository, UserRepository, VacancyRepository)
from rhhub.infra.database.tables import create_tables
from rhhub.infra.database.url import DatabaseUrl
from tests.support import user


@pytest.fixture
async def sql(tmp_path):
    executor = SqlExecutor(DatabaseUrl.parse("none", str(tmp_path / "t.db")))
    await create_tables(executor)
    yield executor
    await executor.dispose()


async def make_user(sql, email="a@gmail.com", cpf="12345678901", role=Role.USER):
    from dataclasses import replace
    return await UserRepository(sql).save(replace(user(None, email, role, cpf=cpf), id=None,
                                                  public_id=uuid.uuid4()))


async def make_vacancy(sql, name="Dev"):
    return await VacancyRepository(sql).save(Vacancy(None, name, "desc", None, None, None, None))


async def test_tabelas_sao_idempotentes(sql):
    await create_tables(sql)
    await create_tables(sql)


async def test_migra_colunas_novas_em_banco_antigo(tmp_path):
    executor = SqlExecutor(DatabaseUrl.parse("none", str(tmp_path / "old.db")))
    await executor.update("CREATE TABLE vacancies (id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL, "
                          "description TEXT NOT NULL, created_by INTEGER, created_at TEXT)")
    await create_tables(executor)
    columns = {r.string("name") for r in await executor.query("SELECT name FROM pragma_table_info('vacancies')")}
    assert {"requirements", "responsibilities", "stages", "expires_at"} <= columns
    await executor.dispose()


async def test_usuarios_unicidade_e_leituras(sql):
    users = UserRepository(sql)
    saved = await make_user(sql)
    assert saved.id and saved.created_at and (await users.find_by_email("a@gmail.com")).id == saved.id
    assert await users.exists_by_cpf("12345678901") and not await users.exists_by_email("x@gmail.com")
    with pytest.raises(ex.Conflict, match="E-mail"):
        await make_user(sql, cpf="99999999999")
    with pytest.raises(ex.Conflict, match="CPF"):
        await make_user(sql, email="b@gmail.com")
    identity = await users.find_identity_by_public_id(saved.public_id)
    assert identity.password_hash is None
    await users.save(saved.with_role(Role.ADMIN))
    assert (await users.find_by_id(saved.id)).is_admin
    await users.delete_by_public_id(saved.public_id)
    assert await users.find_by_id(saved.id) is None


async def test_vagas_nome_unico_contador_e_foto(sql):
    vacancies = VacancyRepository(sql)
    v = await make_vacancy(sql)
    with pytest.raises(ex.Conflict):
        await make_vacancy(sql)
    assert not v.has_photo and v.applicants == 0
    photos = PhotoRepository(sql, "vacancy_photos", "vacancy_id", "Vaga não encontrada")
    await photos.save(v.id, ProfilePhoto.of(b"\xff\xd8\xff\xe0data"))
    await photos.save(v.id, ProfilePhoto.of(b"\x89PNG\r\n\x1a\nxx"))  # troca
    assert (await photos.find(v.id)).content_type == "image/png"
    assert (await vacancies.find_by_id(v.id)).has_photo
    with pytest.raises(ex.NotFound):
        await photos.save(9999, ProfilePhoto.of(b"\xff\xd8\xff\xe0data"))
    await photos.delete(v.id)
    assert not await photos.exists(v.id)


async def test_candidaturas(sql):
    u, v = await make_user(sql), await make_vacancy(sql)
    resumes = ResumeRepository(sql)
    r = await resumes.create(Resume(None, u.id, v.id, "cv.pdf", "application/pdf", ResumeStatus.PENDING, None), b"%PDF")
    assert r.stage == "Triagem" and (await VacancyRepository(sql).find_by_id(v.id)).applicants == 1
    with pytest.raises(ex.Conflict):
        await resumes.create(Resume(None, u.id, v.id, "cv.pdf", "application/pdf", ResumeStatus.PENDING, None), b"x")
    with pytest.raises(ex.NotFound):
        await resumes.create(Resume(None, 999, v.id, "cv.pdf", "application/pdf", ResumeStatus.PENDING, None), b"x")
    assert (await resumes.find_file(r.id)).content == b"%PDF"
    assert (await resumes.update_result(r.id, ResumeStatus.APROVED, "ok")).status == ResumeStatus.APROVED
    assert (await resumes.update_stage(r.id, "Entrevista")).stage == "Entrevista"
    assert len(await resumes.find_all(ResumeStatus.APROVED, v.id)) == 1
    assert await resumes.find_all(ResumeStatus.PENDING, None) == []
    with pytest.raises(ex.NotFound):
        await resumes.update_result(999, ResumeStatus.RECUSE, None)
    # apagar a vaga leva as candidaturas (cascata)
    await VacancyRepository(sql).delete_by_id(v.id)
    assert await resumes.find_by_id(r.id) is None


async def test_avisos(sql):
    u, other = await make_user(sql), await make_user(sql, "b@gmail.com", "11111111111")
    repo = NotificationRepository(sql)
    n = await repo.create(Notification(None, u.id, "t", "m", "/x", False))
    await repo.create(Notification(None, u.id, "t2", "m2", None, False))
    assert await repo.count_unread(u.id) == 2 and [x.title for x in await repo.find_by_user(u.id, 30)] == ["t2", "t"]
    assert not await repo.mark_read(n.id, other.id)  # aviso de outro usuário
    assert await repo.mark_read(n.id, u.id) and await repo.count_unread(u.id) == 1
    await repo.mark_all_read(u.id)
    assert await repo.count_unread(u.id) == 0
    with pytest.raises(ex.NotFound):
        await repo.create(Notification(None, 999, "t", "m", None, False))


async def test_dlq_nunca_duplica(sql):
    repo = DeadLetterRepository(sql)
    failure = DeadLetter.failed("resume.analysis", "7", 1, 10, '{"resumeId": 7}', RuntimeError("falhou"), 4)
    first, again = await repo.save(failure), await repo.save(failure)
    assert first.id == again.id and first.error_type.endswith("RuntimeError") and first.attempts == 4
    assert [d.id for d in await repo.find_by_key("resume.analysis", "7")] == [first.id]
    resolved = await repo.mark_resolved(first.id)
    assert resolved.status.value == "resolved" and resolved.resolved_at
    assert await repo.find_all() and await repo.find_all(DeadLetterStatusFailed()) == []
    with pytest.raises(ex.NotFound):
        await repo.mark_resolved(999)


def DeadLetterStatusFailed():
    from rhhub.domain.models import DeadLetterStatus
    return DeadLetterStatus.FAILED
