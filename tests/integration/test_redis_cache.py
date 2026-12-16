import asyncio
import json
import uuid
from datetime import timedelta

import pytest

import exceptions as ex
from auth import CodePurpose
from repository.aside.notification import NotificationAside
from repository.aside.resume import ResumeAside
from repository.aside.user import UserAside
from repository.aside.vacancy import VacancyAside
from repository.database.models import Notification, Resume, ResumeStatus, Vacancy
from tests.support import memory_cache, user


async def test_incrementa_com_ttl_so_na_primeira_vez():
    cache = memory_cache()
    assert await cache.increment_with_ttl("c", timedelta(seconds=30)) == 1
    assert await cache.increment_with_ttl("c", timedelta(seconds=30)) == 2
    assert 0 < (await cache.ttl("c")).total_seconds() <= 30
    assert await cache.set_if_absent("k", "1", timedelta(seconds=5))
    assert not await cache.set_if_absent("k", "2", timedelta(seconds=5))


async def test_codigo_de_verificacao():
    cache = memory_cache()
    code = await cache.issue_code(CodePurpose.SIGNUP, "a@gmail.com")
    with pytest.raises(ex.TooManyRequests, match="um minuto"):
        await cache.issue_code(CodePurpose.SIGNUP, "a@gmail.com")  # intervalo entre reenvios
    with pytest.raises(ex.Unauthorized):
        await cache.verify_code(CodePurpose.SIGNUP, "a@gmail.com", "000000" if code != "000000" else "111111")
    await cache.verify_code(CodePurpose.SIGNUP, "a@gmail.com", code)
    with pytest.raises(ex.Unauthorized):  # o código só vale uma vez
        await cache.verify_code(CodePurpose.SIGNUP, "a@gmail.com", code)


async def test_codigo_bloqueia_apos_5_tentativas():
    cache = memory_cache()
    code = await cache.issue_code(CodePurpose.TWO_FACTOR, "a@gmail.com")
    wrong = "000000" if code != "000000" else "111111"
    for _ in range(4):
        with pytest.raises(ex.Unauthorized):
            await cache.verify_code(CodePurpose.TWO_FACTOR, "a@gmail.com", wrong)
    with pytest.raises(ex.TooManyRequests):
        await cache.verify_code(CodePurpose.TWO_FACTOR, "a@gmail.com", wrong)
    with pytest.raises(ex.Unauthorized):  # o código foi apagado: nem o certo vale mais
        await cache.verify_code(CodePurpose.TWO_FACTOR, "a@gmail.com", code)


async def test_refresh_token_e_rate_limit():
    cache, who = memory_cache(), uuid.uuid4()
    await cache.save_refresh_token(who, "t1")
    assert await cache.is_current_refresh_token(who, "t1") and not await cache.is_current_refresh_token(who, "t0")
    await cache.revoke_refresh_token(who)
    assert not await cache.is_current_refresh_token(who, "t1")
    await cache.check_rate_limit("ip:1", 2)
    await cache.check_rate_limit("ip:1", 2)
    with pytest.raises(ex.TooManyRequests):
        await cache.check_rate_limit("ip:1", 2)
    await cache.check_rate_limit("ip:2", 2)


class CountingOps:
    """Operações falsas: contam quantas vezes o banco foi consultado."""

    def __init__(self, **kw):
        self.calls = 0
        self.__dict__.update(kw)

    async def find_by_public_id(self, public_id):
        self.calls += 1
        return self.user

    async def save(self, u):
        return u

    async def find_all(self, *a):
        self.calls += 1
        return self.items

    async def find_by_id(self, id_):
        self.calls += 1
        return self.items[0] if self.items else None

    async def count_unread(self, uid):
        self.calls += 1
        return self.unread

    async def find_by_user(self, uid, limit):
        self.calls += 1
        return self.items

    async def create(self, *a):
        return a[0]

    async def mark_read(self, *a):
        return True

    async def delete_by_id(self, id_):
        return None


async def test_cache_identidade_sem_credenciais_e_invalidacao():
    cache = memory_cache()
    u = user(password="hash-secreto")
    db = CountingOps(user=u)
    repo = UserAside(cache, db)
    assert (await repo.find_identity_by_public_id(u.public_id)).email == u.email
    cached = await repo.find_identity_by_public_id(u.public_id)
    assert cached.email == u.email and cached.password is None
    assert db.calls == 1  # a segunda veio do cache
    raw = json.loads(await cache.get(repo._identity_key(u.public_id)))
    assert "password" not in raw and "google_sub" not in raw
    await repo.save(u)
    await repo.find_identity_by_public_id(u.public_id)
    assert db.calls == 2  # salvar apagou a entrada


async def test_cache_de_vagas_e_contador_de_candidatos():
    cache = memory_cache()
    v = Vacancy(id=1, name="Dev", description="d")
    vdb = CountingOps(items=[v])
    vacancies = VacancyAside(cache, vdb)
    assert len(await vacancies.find_all()) == 1 and len(await vacancies.find_all()) == 1 and vdb.calls == 1
    assert (await vacancies.find_by_id(1)).name == "Dev"
    assert (await vacancies.find_by_id(1)).stages == v.stages and vdb.calls == 2
    # criar candidatura invalida o cache das vagas (muda o contador)
    resumes = ResumeAside(cache, CountingOps())
    await resumes.create(Resume(id=1, user_id=1, vacancy_id=1, file=b"x", file_name="f", content_type="c",
                                status=ResumeStatus.PENDING))
    await vacancies.find_all()
    assert vdb.calls == 3
    # vaga inexistente não é guardada
    vdb.items = []
    assert await vacancies.find_by_id(7) is None and await vacancies.find_by_id(7) is None and vdb.calls == 5


async def test_cache_de_avisos():
    n = Notification(id=1, user_id=5, title="t", message="m", is_read=False)
    db = CountingOps(items=[n], unread=1)
    repo = NotificationAside(memory_cache(), db)
    for _ in range(2):
        await repo.find_by_user(5, 30)
        await repo.count_unread(5)
    assert db.calls == 2
    await repo.mark_read(1, 5)
    await repo.find_by_user(5, 30)
    assert db.calls == 3


async def test_falha_do_redis_nunca_derruba_a_leitura():
    class Broken:
        async def get(self, *args, **kwargs):
            raise ConnectionError("redis caiu")

        set = delete = get

        def scan_iter(self, **kwargs):
            raise ConnectionError("redis caiu")

    cache = memory_cache()
    cache.client = Broken()
    u = user()
    db = CountingOps(user=u)
    repo = UserAside(cache, db)
    assert (await repo.find_identity_by_public_id(u.public_id)).email == u.email
    assert (await repo.find_identity_by_public_id(u.public_id)).email == u.email
    assert db.calls == 2  # cache pausado: vai direto ao banco
    await repo.save(u)  # invalidar também não explode
    with pytest.raises(ex.ServiceUnavailable):
        await cache.get("chave")  # fora do cache-aside, a falha do Redis aparece


async def test_cache_lento_conta_como_falha():
    class Slow:
        async def get(self, key):
            await asyncio.sleep(1)

    cache = memory_cache()
    cache.client = Slow()
    assert await cache.cache_get("k") is None
    assert cache._cache_paused()
