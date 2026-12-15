import pytest
from fastapi.testclient import TestClient

from rhhub.application.web.app import create_app
from tests.support import make_container


class Env:
    def __init__(self, tmp_path, **changes):
        self.container, self.analysis, self.emails = make_container(tmp_path, **changes)
        self.app = create_app(self.container.settings, self.container)
        self.clients = []

    def client(self) -> TestClient:
        c = TestClient(self.app, base_url="http://localhost", raise_server_exceptions=False)
        self.clients.append(c)
        return c


@pytest.fixture
def env(tmp_path):
    e = Env(tmp_path)
    with TestClient(e.app):  # sobe o app (tabelas e admin raiz) uma vez
        yield e


def signup(client, email="ana@gmail.com", name="Ana", cpf="12345678901", password="Senha1234"):
    code = client.post("/api/sender/signup-code", json={"name": name, "email": email}).json()["code"]
    return client.post("/api/users", json={"name": name, "email": email, "cpf": cpf, "age": 20, "gender": "female",
                                           "password": password, "code": code})


@pytest.fixture
def ana(env):
    c = env.client()
    assert signup(c).status_code == 201
    return c


@pytest.fixture
def admin(env):
    c = env.client()
    assert c.post("/api/auth/login", json={"email": "root@gmail.com", "password": "Senha1234"}).status_code == 200
    return c


@pytest.fixture
def vacancy(admin):
    r = admin.post("/api/vacancies", json={"name": "Dev Python", "description": "Backend", "requirements": "FastAPI"})
    assert r.status_code == 201
    return r.json()
