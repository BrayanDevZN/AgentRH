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
                                    email_publisher=emails, vector_publisher=RecordingPublisher(),
                                    vector_store=FakeVectorStore(),
                                    resume_vector_publisher=RecordingPublisher(),
                                    resume_vector_store=FakeResumeStore())
    return container, analysis, emails


def user(id_=1, email="a@gmail.com", role=Role.USER, **kw) -> User:
    return User(id_, kw.get("public_id", uuid.uuid4()), kw.get("name", "Ana"), email, kw.get("cpf", "12345678901"),
                kw.get("age", 20), kw.get("gender", Gender.FEMALE), kw.get("password_hash", "hash"), False, role,
                kw.get("provider", AuthProvider.LOCAL), None)


def policy(root="root@gmail.com") -> AccessPolicy:
    return AccessPolicy(root)


PDF = b"%PDF-1.4\n1 0 obj\n<< /Type /Catalog >>\nendobj\ntrailer\n<< /Root 1 0 R >>\n%%EOF"


class FakeVectorStore:
    """Faz o papel do Qdrant sem modelo: as vagas ficam num dicionário e a busca devolve as que tiverem alguma palavra
    do texto (a pontuação é a fração de palavras da vaga que aparecem no texto)."""

    def __init__(self):
        self.points = {}

    async def upsert(self, vacancy_id, name, description):
        self.points[vacancy_id] = (name, description)

    async def delete(self, vacancy_id):
        self.points.pop(vacancy_id, None)

    async def ids(self):
        return set(self.points)

    async def query_many(self, texts, limit=10, min_score=None, candidates=None):
        words = {w.lower() for t in texts for w in t.split()}
        hits = []
        for vacancy_id, (name, description) in self.points.items():
            own = {w.lower() for w in f"{name} {description}".split()}
            score = len(own & words) / len(own) if own else 0
            if score > 0 and (min_score is None or score >= min_score):
                hits.append({"vacancy_id": vacancy_id, "name": name, "description": description, "score": score})
        return sorted(hits, key=lambda h: h["score"], reverse=True)[:limit]


class FakeResumeStore:
    """Currículos salvos sem modelo: a busca compara palavras do texto da vaga com as do currículo."""

    def __init__(self):
        self.points = {}

    async def upsert(self, saved_resume_id, user_id, content, parts):
        self.points[saved_resume_id] = (user_id, content)

    async def delete(self, saved_resume_id):
        self.points.pop(saved_resume_id, None)

    async def ids(self):
        return set(self.points)

    async def query(self, text, limit=10, min_score=None, candidates=None):
        words = {w.lower() for w in text.split()}
        hits = []
        for rid, (user_id, content) in self.points.items():
            own = {w.lower() for w in content.split()}
            score = len(own & words) / len(own) if own else 0
            if score > 0 and (min_score is None or score >= min_score):
                hits.append({"saved_resume_id": rid, "user_id": user_id, "score": score, "text": content})
        return sorted(hits, key=lambda h: h["score"], reverse=True)[:limit]
