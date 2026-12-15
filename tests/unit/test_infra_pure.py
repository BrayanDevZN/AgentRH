import pytest

from rhhub.domain import exceptions as ex
from rhhub.domain.auth import CodePurpose
from rhhub.domain.models import EmailMessage
from rhhub.infra.config.settings import Settings, _normalize_origin
from rhhub.infra.database.url import DatabaseUrl
from rhhub.infra.email.composer import HtmlEmailComposer, escape
from rhhub.infra.email.sender import validate
from rhhub.infra.messaging.kafka import (connection_kwargs, parse_analysis_message, parse_bootstrap,
                                         parse_email_message)
from rhhub.infra.config.settings import Kafka


class TestDatabaseUrl:
    @pytest.mark.parametrize("raw", [None, "", "none", "NULL"])
    def test_sem_url_usa_sqlite(self, raw):
        assert DatabaseUrl.parse(raw, "./x.db").kind == "sqlite"

    def test_postgres_com_usuario_codificado(self):
        u = DatabaseUrl.parse("postgresql+asyncpg://us%40er:p%23ss@host:6543/banco?sslmode=require", "x")
        assert (u.host, u.port, u.database, u.user, u.password, u.ssl) == ("host", 6543, "banco", "us@er", "p#ss", True)
        assert DatabaseUrl.parse("postgres://u:p@h/db", "x").port == 5432

    @pytest.mark.parametrize("raw", ["mysql://u:p@h/db", "semesquema", "postgresql://h/"])
    def test_invalida(self, raw):
        with pytest.raises(ValueError):
            DatabaseUrl.parse(raw, "x")


class TestKafkaConfig:
    def test_bootstrap(self):
        assert parse_bootstrap(None) == "localhost:9092"
        assert parse_bootstrap("none") == "localhost:9092"
        assert parse_bootstrap("kafka://broker") == "broker:9092"
        assert parse_bootstrap("PLAINTEXT://a:1, b:2/") == "a:1,b:2"
        for bad in ("a:xx", "a:70000", ",,,"):
            with pytest.raises(ValueError):
                parse_bootstrap(bad)

    def test_sasl_so_com_chave_segura(self):
        assert "sasl_mechanism" not in connection_kwargs(Kafka(url="h:1"))
        kw = connection_kwargs(Kafka(url="h:1", api_key="k" * 32))
        assert kw["sasl_mechanism"] == "PLAIN" and kw["sasl_plain_username"] == "rhhub"
        with pytest.raises(ValueError):
            connection_kwargs(Kafka(api_key='ruim"chave'))

    def test_mensagens(self):
        assert parse_analysis_message('{"resumeId": 42}') == 42
        for bad in ("não é json", "{}", "[]"):
            with pytest.raises(ValueError):
                parse_analysis_message(bad)
        m = parse_email_message('{"to":"a@b.co","subject":"s","content":"c","type":"html"}')
        assert (m.to, m.type) == ("a@b.co", "html")


class TestSettings:
    def test_origens(self):
        assert _normalize_origin("localhost:9000/") == "http://localhost:9000"
        assert _normalize_origin("app.exemplo.com") == "https://app.exemplo.com"
        s = Settings(frontend_origin='"https://a.com/", b.com')
        assert s.origins == ["https://a.com", "https://b.com"] and s.home_url == "https://a.com/"
        assert Settings().home_url == "/"

    def test_cookie_seguro_por_padrao_menos_em_teste(self):
        assert Settings().secure_cookies and not Settings(environment="test").secure_cookies
        assert not Settings(cookie_secure=False).secure_cookies


class TestEmail:
    def test_validacao(self):
        ok = EmailMessage.html("a@gmail.com", "s", "<p>x</p>")
        assert validate(ok) is None
        assert validate(EmailMessage("sem-arroba", "s", "c")) is not None
        assert validate(EmailMessage("a@gmail.com", " ", "c")) is not None
        assert validate(EmailMessage("a@gmail.com", "s", "")) is not None
        assert validate(None) is not None

    def test_composer_escapa(self):
        mail = HtmlEmailComposer().verification_code(CodePurpose.SIGNUP, "a@gmail.com", "<b>Ana</b>", "123456")
        assert "123456" in mail.content and "<b>Ana</b>" not in mail.content and "&lt;b&gt;" in mail.content
        assert escape("a&b") == "a&amp;b"
        stage = HtmlEmailComposer().stage_changed("a@gmail.com", "Ana", "Dev", "Entrevista", 2, 3)
        assert "etapa 2 de 3" in stage.content and stage.subject == "Sua candidatura para Dev: etapa Entrevista"
