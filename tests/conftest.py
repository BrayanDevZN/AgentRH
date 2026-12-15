"""Fixtures comuns. Todos os testes rodam com ENVIRONMENT=test: IA fixa, e-mail só no log, códigos na resposta."""

import os
import sys
from pathlib import Path

import pytest

BACKEND = Path(__file__).resolve().parents[1] / "src" / "backend"
sys.path.insert(0, str(BACKEND))
os.environ["ENVIRONMENT"] = "test"


def pytest_collection_modifyitems(items):
    for item in items:
        for category in ("unit", "integration", "functional", "live"):
            if f"/tests/{category}/" in str(item.fspath):
                item.add_marker(getattr(pytest.mark, category))
