"""Peças de teste: Redis em memória, publicadores que só guardam o que recebem e um container pronto."""

import uuid

import fakeredis

from rhhub import container as container_mod
from rhhub.domain.auth import AccessPolicy
from rhhub.domain.models import AuthProvider, Gender, Role, User
from rhhub.infra.config.settings import Settings
from rhhub.infra.redis.store import RedisStore


class RecordingPublisher:
    """Faz o papel do Kafka: guarda o que seria publicado (e pode falhar sob demanda)."""

    def __init__(self):
        self.sent = []
        self.fail = False

    async def publish(self, *args):
        if self.fail:
            raise RuntimeError("kafka fora do ar")
        self.sent.append(args)


def memory_redis() -> RedisStore:
    return RedisStore(fakeredis.FakeAsyncRedis(decode_responses=True))


def make_settings(tmp_path, **changes) -> Settings:
    base = dict(environment="test", sqlite_path=str(tmp_path / "rhhub.db"), jwt_secret="t" * 40,
                admin_email="root@gmail.com", admin_password="Senha1234", rate_limit=1000, global_rate_limit=100000)
    base.update(changes)
    return Settings(**base)


def make_container(tmp_path, **changes):
    settings = make_settings(tmp_path, **changes)
    analysis, emails = RecordingPublisher(), RecordingPublisher()
    container = container_mod.build(settings, redis=memory_redis(), analysis_publisher=analysis,
                                    email_publisher=emails)
    return container, analysis, emails


def user(id_=1, email="a@gmail.com", role=Role.USER, **kw) -> User:
    return User(id_, kw.get("public_id", uuid.uuid4()), kw.get("name", "Ana"), email, kw.get("cpf", "12345678901"),
                kw.get("age", 20), kw.get("gender", Gender.FEMALE), kw.get("password_hash", "hash"), False, role,
                kw.get("provider", AuthProvider.LOCAL), None)


def policy(root="root@gmail.com") -> AccessPolicy:
    return AccessPolicy(root)


PDF = b"%PDF-1.4\n1 0 obj\n<< /Type /Catalog >>\nendobj\ntrailer\n<< /Root 1 0 R >>\n%%EOF"
