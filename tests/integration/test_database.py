from datetime import datetime, timedelta, timezone

import pytest

import exceptions as ex
from consumers.consumer import dead_letter_of
from repository.database.manage import DatabaseManager
from repository.database.models import (DeadLetterStatus, Execution, ExecutionType, Notification, Resume, ResumeStatus, Role, Search, SearchType,
                                        Vacancy)
from tests.support import user

JPEG = b"\xff\xd8\xff\xe0data"
PNG = b"\x89PNG\r\n\x1a\nxx"


def new_database(path) -> DatabaseManager:
    return DatabaseManager(f"sqlite+aiosqlite:///{path}")


@pytest.fixture
async def db(tmp_path):
    database = new_database(tmp_path / "t.db")
    await database.start()
    yield database
    await database.close()


async def make_user(db, email="a@gmail.com", cpf="12345678901", role=Role.USER):
    return await db.operations.user_operations.save(user(None, email, role, cpf=cpf))


async def make_vacancy(db, name="Dev"):
    return await db.operations.vacancy_operations.save(Vacancy(name=name, description="desc"))


def application(user_id, vacancy_id, content=b"%PDF", **extra):
    return Resume(user_id=user_id, vacancy_id=vacancy_id, file=content, file_name="cv.pdf",
                  content_type="application/pdf", **extra)


async def test_tabelas_sao_idempotentes(db):
    await db.start()
    await db.start()
    assert await db.migrator.missing_tables() == []


async def test_migra_colunas_novas_em_banco_antigo(tmp_path):
    database = new_database(tmp_path / "old.db")
    async with database.connection.engine.begin() as conn:
        await conn.exec_driver_sql("CREATE TABLE vacancies (id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL, "
                                   "description TEXT NOT NULL, created_by INTEGER, created_at TEXT)")
    lacking = (await database.migrator.missing_columns())["vacancies"]
    assert {"company_id", "requirements", "responsibilities", "stages", "expires_at"} <= set(lacking)
    await database.start()
    assert await database.migrator.missing_columns() == {}
    await database.close()


async def test_usuarios_unicidade_e_leituras(db):
    users = db.operations.user_operations
    saved = await make_user(db)
    assert saved.id and saved.created_at and (await users.find_by_email("a@gmail.com")).id == saved.id
    assert await users.exists_by_cpf("12345678901") and not await users.exists_by_email("x@gmail.com")
    with pytest.raises(ex.Conflict, match="E-mail"):
        await make_user(db, cpf="99999999999")
    with pytest.raises(ex.Conflict, match="CPF"):
        await make_user(db, email="b@gmail.com")
    saved.role = Role.ADMIN
    await users.save(saved)
    assert (await users.find_by_id(saved.id)).is_admin and await users.exists_admin()
    await users.delete_by_public_id(saved.public_id)
    assert await users.find_by_id(saved.id) is None
    with pytest.raises(ex.NotFound):
        await users.delete_by_public_id(saved.public_id)


async def test_vagas_nome_unico_contador_e_foto(db):
    vacancies, photos = db.operations.vacancy_operations, db.operations.vacancy_photo_operations
    v = await make_vacancy(db)
    with pytest.raises(ex.Conflict):
        await make_vacancy(db)
    assert await vacancies.count_applicants(v.id) == 0 and not await photos.exists(v.id)
    await photos.save(v.id, JPEG, "image/jpeg")
    await photos.save(v.id, PNG, "image/png")  # troca
    assert (await photos.find(v.id)).content_type == "image/png" and await photos.exists(v.id)
    with pytest.raises(ex.NotFound):
        await photos.save(9999, JPEG, "image/jpeg")
    with pytest.raises(ex.Invalid):
        await photos.save(v.id, b"GIF89a", "image/gif")
    await photos.delete(v.id)
    assert not await photos.exists(v.id)


async def test_candidaturas(db):
    u, v = await make_user(db), await make_vacancy(db)
    resumes, vacancies = db.operations.resume_operations, db.operations.vacancy_operations
    r = await resumes.create(application(u.id, v.id))
    assert r.stage == "Triagem" and r.status == ResumeStatus.PENDING
    assert await vacancies.count_applicants(v.id) == 1
    with pytest.raises(ex.Conflict):
        await resumes.create(application(u.id, v.id))
    with pytest.raises(ex.NotFound):
        await resumes.create(application(999, v.id))
    with pytest.raises(ex.Invalid):
        await resumes.create(application(u.id, v.id, b""))
    assert (await resumes.find_file(r.id))[0] == b"%PDF"
    assert (await resumes.update_result(r.id, ResumeStatus.APROVED, "ok")).status == ResumeStatus.APROVED
    assert (await resumes.update_stage(r.id, "Entrevista")).stage == "Entrevista"
    assert len(await resumes.find_all(ResumeStatus.APROVED, v.id)) == 1
    assert await resumes.find_all(ResumeStatus.PENDING, None) == []
    with pytest.raises(ex.NotFound):
        await resumes.update_result(999, ResumeStatus.RECUSE, None)
    # apagar a vaga leva as candidaturas (cascata)
    await vacancies.delete_by_id(v.id)
    assert await resumes.find_by_id(r.id) is None


async def test_avisos(db):
    u, other = await make_user(db), await make_user(db, "b@gmail.com", "11111111111")
    repo = db.operations.notification_operations
    n = await repo.create(Notification(user_id=u.id, title="t", message="m", link="/x"))
    await repo.create(Notification(user_id=u.id, title="t2", message="m2"))
    assert await repo.count_unread(u.id) == 2 and [x.title for x in await repo.find_by_user(u.id, 30)] == ["t2", "t"]
    with pytest.raises(ex.NotFound):
        await repo.mark_read(n.id, other.id)  # aviso de outro usuário
    assert await repo.mark_read(n.id, u.id) and await repo.count_unread(u.id) == 1
    assert await repo.mark_all_read(u.id) == 1
    assert await repo.count_unread(u.id) == 0
    with pytest.raises(ex.NotFound):
        await repo.create(Notification(user_id=999, title="t", message="m"))


async def test_buscas_e_itens(db):
    u, v = await make_user(db), await make_vacancy(db)
    ops = db.operations
    s = await ops.search_operations.create(Search(user_id=u.id, type=SearchType.VACANCY))
    await ops.search_vacancy_operations.add_many(s.id, [{"vacancy_id": v.id, "score": 0.8}])
    assert [x.vacancy_id for x in await ops.search_vacancy_operations.find_by_search(s.id)] == [v.id]
    assert [x.id for x in await ops.search_operations.find_by_user(u.id)] == [s.id]
    with pytest.raises(ex.Conflict):
        await ops.search_vacancy_operations.add_many(s.id, [{"vacancy_id": v.id, "score": 0.8}])
    with pytest.raises(ex.NotFound):
        await ops.search_resume_operations.add_many(s.id, [{"saved_resume_id": 999, "score": 0.5}])
    await ops.search_operations.delete_by_id(s.id)
    assert await ops.search_vacancy_operations.find_by_search(s.id) == []


async def test_dlq_nunca_duplica(db):
    repo = db.operations.dead_letter_operations
    failure = lambda: dead_letter_of("resume.analysis", "7", 1, 10, '{"resumeId": 7}',  # noqa: E731
                                     RuntimeError("falhou"), 4)
    first, again = await repo.save(failure()), await repo.save(failure())
    assert first.id == again.id and first.error_type.endswith("RuntimeError") and first.attempts == 4
    assert [d.id for d in await repo.find_by_key("resume.analysis", "7")] == [first.id]
    resolved = await repo.mark_resolved(first.id)
    assert resolved.status == DeadLetterStatus.RESOLVED and resolved.resolved_at
    assert await repo.find_all() and await repo.find_all(DeadLetterStatus.FAILED) == []
    with pytest.raises(ex.NotFound):
        await repo.mark_resolved(999)


async def test_busca_por_origem_e_atualizacao(db):
    u, v = await make_user(db), await make_vacancy(db)
    ops = db.operations
    s = await ops.search_operations.create(Search(user_id=u.id, type=SearchType.RESUME, vacancy_id=v.id))
    found = await ops.search_operations.find_by_source(u.id, SearchType.RESUME, v.id)
    assert found.id == s.id and found.source_id == v.id
    await ops.search_vacancy_operations.replace(s.id, [{"vacancy_id": v.id, "score": 0.4}])
    await ops.search_vacancy_operations.replace(s.id, [{"vacancy_id": v.id, "score": 0.9}])
    assert [x.score for x in await ops.search_vacancy_operations.find_by_search(s.id)] == [0.9]
    with pytest.raises(ex.Conflict):
        await ops.search_operations.create(Search(user_id=u.id, type=SearchType.RESUME, vacancy_id=v.id))


async def test_execucao_pendente_e_terminada(db):
    ops, since = db.operations, datetime.now(timezone.utc) - timedelta(seconds=30)
    e = await ops.execution_operations.create(Execution(type=ExecutionType.UPDATE))
    await ops.exec_vacancy_operations.add(e.id, 7)
    assert await ops.exec_vacancy_operations.has_pending(7, since)
    assert await ops.exec_vacancy_operations.has_pending(None, since)
    assert not await ops.exec_vacancy_operations.has_pending(8, since)
    assert not await ops.exec_resume_operations.has_pending(None, since)
    await ops.execution_operations.finish(e.id)
    assert not await ops.exec_vacancy_operations.has_pending(7, since)


async def test_copia_os_dados_para_outro_banco(db, tmp_path):
    await make_user(db)
    other = new_database(tmp_path / "novo.db")
    try:
        copied = await db.migrator.copy(other.connection.engine)
        assert copied["users"] == 1
        assert len(await other.migrator.existing_tables()) == len(other.migrator.model_tables())
        with pytest.raises(ex.Conflict):  # o destino já tem dados
            await db.migrator.copy(other.connection.engine)
    finally:
        await other.close()
    assert db.migrator.get_local() is None
    (tmp_path / "rhhub.db").touch()
    assert db.migrator.get_local().startswith("sqlite+aiosqlite:///")
