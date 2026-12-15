from urllib.parse import parse_qs, urlparse

import pytest

from rhhub.domain import exceptions as ex
from rhhub.infra.google.client import GoogleProfile, LoginFailure
from tests.functional.conftest import Env


class FakeGoogle:
    enabled = True

    def __init__(self, profile=None, error=None):
        self.profile, self.error = profile, error

    def authorization_url(self, state):
        return "https://accounts.google.com/auth?state=" + state

    async def fetch_profile(self, code):
        if self.error:
            raise self.error
        return self.profile


def make(tmp_path, google):
    from rhhub import container as cm
    from rhhub.application.web.app import create_app
    from tests.support import RecordingPublisher, make_settings, memory_redis
    settings = make_settings(tmp_path, frontend_origin="http://localhost:9000")
    c = cm.build(settings, redis=memory_redis(), analysis_publisher=RecordingPublisher(),
                 email_publisher=RecordingPublisher(), google=google)
    e = Env.__new__(Env)
    e.container, e.app, e.clients = c, create_app(settings, c), []
    return e


def start(client, mode=None):
    r = client.get("/oauth2/authorization/google", params={"mode": mode} if mode else None, follow_redirects=False)
    return r, parse_qs(urlparse(r.headers["location"]).query)["state"][0]


def test_desligado_responde_404_e_o_front_esconde_o_botao(env):
    c = env.client()
    assert c.get("/api/auth/providers").json() == {"google": False}
    assert c.get("/oauth2/authorization/google", follow_redirects=False).status_code == 404
    assert c.get("/login/oauth2/code/google", follow_redirects=False).status_code == 404


def test_cadastro_com_google_cria_conta_sem_cpf_e_abre_sessao(tmp_path):
    e = make(tmp_path, FakeGoogle(GoogleProfile("sub-1", "nova@gmail.com", True, "Nova Pessoa")))
    with e.client() as c:
        assert c.get("/api/auth/providers").json() == {"google": True}
        r, state = start(c, "signup")
        assert state.startswith("signup.") and "X-oauth_state" in r.headers["set-cookie"]
        back = c.get("/login/oauth2/code/google", params={"code": "c", "state": state}, follow_redirects=False)
        assert back.status_code == 302 and back.headers["location"] == "http://localhost:9000/"
        assert "samesite=lax" in "".join(back.headers.get_list("set-cookie")).lower()  # volta de outro site
        me = c.get("/api/users/me").json()
        assert me["provider"] == "google" and "cpf" not in me and me["name"] == "Nova Pessoa"
        # o passo de completar o cadastro: os três campos juntos
        assert c.put("/api/users/me/profile", json={"cpf": "12345678901", "age": 30}).status_code == 400
        done = c.put("/api/users/me/profile", json={"cpf": "123.456.789-01", "age": 30, "gender": "other"}).json()
        assert done["cpf"] == "12345678901" and done["age"] == 30
        assert c.put("/api/users/me/profile", json={"cpf": "99999999999", "age": 30, "gender": "other"}).status_code == 422
        assert c.patch("/api/users/me", json={"set": "two_factor", "value": True}).status_code == 422
        assert c.post("/api/auth/login", json={"email": "nova@gmail.com", "password": "Senha1234"}).status_code == 401
        assert c.post("/api/auth/password/reset-code", json={"email": "nova@gmail.com"}).json() == {"status": True}
        assert c.request("DELETE", "/api/users/me").status_code == 204  # conta Google confirma pela sessão


def test_login_com_google_sem_conta_avisa_em_vez_de_criar(tmp_path):
    e = make(tmp_path, FakeGoogle(GoogleProfile("sub-2", "ninguem@gmail.com", True, "Ninguém")))
    with e.client() as c:
        _, state = start(c)  # modo login (padrão)
        back = c.get("/login/oauth2/code/google", params={"code": "c", "state": state}, follow_redirects=False)
        assert back.headers["location"] == "http://localhost:9000/login?error=google&reason=no_account"


def test_login_vincula_a_conta_do_mesmo_email(tmp_path):
    e = make(tmp_path, FakeGoogle(GoogleProfile("sub-3", "ana@gmail.com", True, "Ana")))
    with e.client() as c:
        from tests.functional.conftest import signup
        assert signup(c).status_code == 201
        c.cookies.clear()
        _, state = start(c)
        back = c.get("/login/oauth2/code/google", params={"code": "c", "state": state}, follow_redirects=False)
        assert back.headers["location"] == "http://localhost:9000/"
        me = c.get("/api/users/me").json()
        assert me["provider"] == "local" and me["cpf"] == "12345678901"  # a mesma conta, agora vinculada


@pytest.mark.parametrize("profile,reason", [
    (GoogleProfile("s", "x@outlook.com", True, "X"), "not_gmail"),
    (GoogleProfile("s", "x@gmail.com", False, "X"), "email_not_verified")])
def test_perfil_recusado(tmp_path, profile, reason):
    e = make(tmp_path, FakeGoogle(profile))
    with e.client() as c:
        _, state = start(c, "signup")
        back = c.get("/login/oauth2/code/google", params={"code": "c", "state": state}, follow_redirects=False)
        assert back.headers["location"].endswith(f"login?error=google&reason={reason}")


def test_state_invalido_erro_do_google_e_falha_de_rede(tmp_path):
    e = make(tmp_path, FakeGoogle(error=LoginFailure("invalid_grant")))
    with e.client() as c:
        loc = lambda r: r.headers["location"].split("reason=")[1]  # noqa: E731
        assert loc(c.get("/login/oauth2/code/google", params={"code": "c", "state": "x"}, follow_redirects=False)) \
            == "state"  # sem o cookie do state
        _, state = start(c)
        assert loc(c.get("/login/oauth2/code/google", params={"error": "access_denied", "state": state},
                         follow_redirects=False)) == "google_access_denied"
        _, state = start(c)
        assert loc(c.get("/login/oauth2/code/google", params={"state": state}, follow_redirects=False)) == "no_code"
        _, state = start(c)
        assert loc(c.get("/login/oauth2/code/google", params={"code": "c", "state": state},
                         follow_redirects=False)) == "invalid_grant"
        e.container.auth.google.error = RuntimeError("banco caiu")
        _, state = start(c)
        assert loc(c.get("/login/oauth2/code/google", params={"code": "c", "state": state},
                         follow_redirects=False)) == "server_error%3ARuntimeError"
    assert ex


def test_primeiro_admin_pelo_google_e_depois_fecha(tmp_path):
    from rhhub import container as cm
    from rhhub.application.web.app import create_app
    from tests.support import RecordingPublisher, make_settings, memory_redis
    settings = make_settings(tmp_path, frontend_origin="http://localhost:9000", admin_email="", admin_password="")
    google = FakeGoogle(GoogleProfile("sub-a", "dono@gmail.com", True, "Dono"))
    c = cm.build(settings, redis=memory_redis(), analysis_publisher=RecordingPublisher(),
                 email_publisher=RecordingPublisher(), google=google)
    e = Env.__new__(Env)
    e.container, e.app, e.clients = c, create_app(settings, c), []
    with e.client() as first:
        _, state = start(first, "setup")
        assert state.startswith("setup.")
        back = first.get("/login/oauth2/code/google", params={"code": "c", "state": state}, follow_redirects=False)
        assert back.headers["location"] == "http://localhost:9000/"
        me = first.get("/api/users/me").json()
        assert me["role"] == "admin" and me["provider"] == "google"
        assert first.get("/api/setup/status").json() == {"setup_required": False}
        # com o admin criado, outra pessoa não consegue repetir
        google.profile = GoogleProfile("sub-b", "outro@gmail.com", True, "Outro")
        other = e.client()
        _, state = start(other, "setup")
        back = other.get("/login/oauth2/code/google", params={"code": "c", "state": state}, follow_redirects=False)
        assert back.headers["location"].endswith("login?error=google&reason=already_set_up")
        assert other.get("/api/users/me").status_code == 401
        assert [u["email"] for u in first.get("/api/admin/users").json()] == ["dono@gmail.com"]
