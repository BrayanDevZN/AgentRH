import asyncio
import uuid
from datetime import timedelta

import pytest

from rhhub.domain import exceptions as ex
from rhhub.domain.auth import CodePurpose
from rhhub.domain.models import Notification, Resume, ResumeStatus, Vacancy
from rhhub.infra.cache import query_cache as qc
from rhhub.infra.cache.cached import (CachedNotificationRepository, CachedResumeRepository, CachedUserRepository,
                                      CachedVacancyRepository)
from rhhub.infra.redis.adapters import RateLimiter, RefreshTokenStore, VerificationCodeStore
from tests.support import memory_redis, user


async def test_incrementa_com_ttl_so_na_primeira_vez():
    redis = memory_redis()
    assert await redis.increment_with_ttl("c", timedelta(seconds=30)) == 1
    assert await redis.increment_with_ttl("c", timedelta(seconds=30)) == 2
    assert 0 < (await redis.ttl("c")).total_seconds() <= 30
    assert await redis.set_if_absent("k", "1", timedelta(seconds=5)) and not await redis.set_if_absent("k", "2",
                                                                                                       timedelta(5))


async def test_codigo_de_verificacao():
    store = VerificationCodeStore(memory_redis())
    code = await store.issue(CodePurpose.SIGNUP, "a@gmail.com")
    with pytest.raises(ex.TooManyRequests, match="um minuto"):
        await store.issue(CodePurpose.SIGNUP, "a@gmail.com")  # intervalo entre reenvios
    with pytest.raises(ex.Unauthorized):
        await store.verify(CodePurpose.SIGNUP, "a@gmail.com", "000000" if code != "000000" else "111111")
    await store.verify(CodePurpose.SIGNUP, "a@gmail.com", code)
    with pytest.raises(ex.Unauthorized):  # o código só vale uma vez
        await store.verify(CodePurpose.SIGNUP, "a@gmail.com", code)


async def test_codigo_bloqueia_apos_5_tentativas():
    store = VerificationCodeStore(memory_redis())
    code = await store.issue(CodePurpose.TWO_FACTOR, "a@gmail.com")
    wrong = "000000" if code != "000000" else "111111"
    for _ in range(4):
        with pytest.raises(ex.Unauthorized):
            await store.verify(CodePurpose.TWO_FACTOR, "a@gmail.com", wrong)
    with pytest.raises(ex.TooManyRequests):
        await store.verify(CodePurpose.TWO_FACTOR, "a@gmail.com", wrong)
    with pytest.raises(ex.Unauthorized):  # o código foi apagado: nem o certo vale mais
        await store.verify(CodePurpose.TWO_FACTOR, "a@gmail.com", code)


async def test_refresh_token_e_rate_limit():
    redis, who = memory_redis(), uuid.uuid4()
    refresh = RefreshTokenStore(redis)
    await refresh.save(who, "t1")
    assert await refresh.is_current(who, "t1") and not await refresh.is_current(who, "t0")
    await refresh.revoke(who)
    assert not await refresh.is_current(who, "t1")
    limiter = RateLimiter(redis)
    await limiter.check("ip:1", 2)
    await limiter.check("ip:1", 2)
    with pytest.raises(ex.TooManyRequests):
        await limiter.check("ip:1", 2)
    await limiter.check("ip:2", 2)


class CountingRepo:
    """Origem falsa: conta quantas vezes o banco foi consultado."""

    def __init__(self, **kw):
        self.calls = 0
        self.__dict__.update(kw)

    async def find_identity_by_public_id(self, public_id):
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
    redis = memory_redis()
    u = user().without_credentials()
    db = CountingRepo(user=u)
    repo = CachedUserRepository(db, qc.QueryCache(redis))
    assert (await repo.find_identity_by_public_id(u.public_id)).email == u.email
    assert (await repo.find_identity_by_public_id(u.public_id)).email == u.email
    assert db.calls == 1  # a segunda veio do cache
    raw = await redis.get(qc.user_identity_key(u.public_id))
    assert '"password_hash": null' in raw and '"google_sub": null' in raw
    await repo.save(u)
    await repo.find_identity_by_public_id(u.public_id)
    assert db.calls == 2  # salvar apagou a entrada


async def test_cache_de_vagas_e_contador_de_candidatos():
    redis, cache = memory_redis(), None
    cache = qc.QueryCache(redis)
    v = Vacancy(1, "Dev", "d", None, None, None, None)
    vdb = CountingRepo(items=[v])
    vacancies = CachedVacancyRepository(vdb, cache)
    assert len(await vacancies.find_all()) == 1 and len(await vacancies.find_all()) == 1 and vdb.calls == 1
    assert (await vacancies.find_by_id(1)).name == "Dev"
    assert (await vacancies.find_by_id(1)).stages == v.stages
    # criar candidatura invalida o cache das vagas (muda o contador)
    resumes = CachedResumeRepository(CountingRepo(), cache)
    await resumes.create(Resume(None, 1, 1, "f", "c", ResumeStatus.PENDING, None), b"x")
    await vacancies.find_all()
    assert vdb.calls == 3
    # vaga inexistente não é guardada
    vdb.items = []
    assert await vacancies.find_by_id(7) is None and await vacancies.find_by_id(7) is None and vdb.calls == 5


async def test_cache_de_avisos():
    cache = qc.QueryCache(memory_redis())
    n = Notification(1, 5, "t", "m", None, False)
    db = CountingRepo(items=[n], unread=1)
    repo = CachedNotificationRepository(db, cache)
    await repo.find_by_user(5, 30), await repo.find_by_user(5, 30), await repo.count_unread(5), await repo.count_unread(5)
    assert db.calls == 2
    await repo.mark_read(1, 5)
    await repo.find_by_user(5, 30)
    assert db.calls == 3


async def test_falha_do_redis_nunca_derruba_a_leitura():
    class Broken:
        async def get(self, key):
            raise ConnectionError("redis caiu")

        set = delete = delete_by_prefix = get

    u = user().without_credentials()
    db = CountingRepo(user=u)
    repo = CachedUserRepository(db, qc.QueryCache(Broken()))
    assert (await repo.find_identity_by_public_id(u.public_id)).email == u.email
    assert (await repo.find_identity_by_public_id(u.public_id)).email == u.email
    assert db.calls == 2  # cache pausado: vai direto ao banco
    await repo.save(u)  # invalidar também não explode


async def test_cache_lento_conta_como_falha():
    class Slow:
        async def get(self, key):
            await asyncio.sleep(1)

    cache = qc.QueryCache(Slow())

    async def loader():
        return 5

    assert await cache.one("k", qc.LONG, int, loader) == 5
