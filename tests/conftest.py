"""Fixtures comuns. Todos os testes rodam com ENVIRONMENT=test: IA fixa, e-mail só no log, códigos na resposta."""

import os
import sys
import tempfile
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
# O back end importa sem prefixo (`config`, `service`, `app`...), a partir da pasta rhhub
sys.path.insert(0, str(ROOT / "src" / "backend" / "rhhub"))
sys.path.insert(1, str(ROOT))  # para `from tests.support import ...`

# Importar app.main já monta o app a partir do ambiente: o .env e as conexões de quem está rodando ficam de fora.
# Precisa acontecer antes de qualquer import do back end (o logs.py lê LOG_DIR ao ser importado).
_TMP = Path(tempfile.mkdtemp(prefix="rhhub-tests-"))
for _name in ("DATABASE_URL", "REDIS_HOST", "REDIS_PORT", "REDIS_PASSWORD", "KAFKA_URL", "KAFKA_BOOTSTRAP_SERVERS",
              "KAFKA_API_KEY", "JWT_SECRET", "ADMIN_EMAIL", "ADMIN_PASSWORD", "GOOGLE_OAUTH_ENABLED", "QDRANT_URL",
              "FRONTEND_URL", "FRONTEND_ORIGIN", "COOKIE_SECURE", "COOKIE_SAMESITE", "CACHE_ENABLED"):
    os.environ.pop(_name, None)
os.environ["ENVIRONMENT"] = "test"
os.environ["ENV_FILE"] = str(_TMP / "sem.env")
os.environ["LOG_DIR"] = str(_TMP / "logs")

from repository.database import url as database_url  # noqa: E402 - só depois do ambiente acima

database_url.SQLITE_PATH = str(_TMP / "rhhub.db")


@pytest.fixture(autouse=True)
def banco_local_isolado(tmp_path, monkeypatch):
    """Cada teste tem o seu banco local: o de verdade nunca é tocado."""
    monkeypatch.setattr(database_url, "SQLITE_PATH", str(tmp_path / "rhhub.db"))


def pytest_collection_modifyitems(items):
    for item in items:
        for category in ("unit", "integration", "functional", "live"):
            if f"/tests/{category}/" in str(item.fspath):
                item.add_marker(getattr(pytest.mark, category))
