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
os.environ["SQLITE_PATH"] = str(_TMP / "rhhub.db")
os.environ["LOG_DIR"] = str(_TMP / "logs")


def pytest_collection_modifyitems(items):
    for item in items:
        for category in ("unit", "integration", "functional", "live"):
            if f"/tests/{category}/" in str(item.fspath):
                item.add_marker(getattr(pytest.mark, category))
