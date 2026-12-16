import os

import pytest

import exceptions as ex
from auth import CodePurpose
from config.settings import Kafka, Settings, _normalize_origin, find_env_file, load_env_file
from consumers.messages import parse_analysis, parse_email, parse_resume_vector, parse_vacancy_vector
from repository.database.url import DatabaseUrl
from service.composer import HtmlEmailComposer, escape
from topics import connection_kwargs, parse_bootstrap
from utils.sender import EmailMessage, validate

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
        with pytest.raises(ex.ConfigurationError):
            DatabaseUrl.parse(raw, "x")


class TestKafkaConfig:
    def test_bootstrap(self):
        assert parse_bootstrap(None) == "localhost:9092"
        assert parse_bootstrap("none") == "localhost:9092"
        assert parse_bootstrap("kafka://broker") == "broker:9092"
        assert parse_bootstrap("PLAINTEXT://a:1, b:2/") == "a:1,b:2"
        for bad in ("a:xx", "a:70000", ",,,"):
            with pytest.raises(ex.ConfigurationError):
                parse_bootstrap(bad)

    def test_sasl_so_com_chave_segura(self):
        assert "sasl_mechanism" not in connection_kwargs(Kafka(url="h:1"))
        kw = connection_kwargs(Kafka(url="h:1", api_key="k" * 32))
        assert kw["sasl_mechanism"] == "PLAIN" and kw["sasl_plain_username"] == "rhhub"
        with pytest.raises(ex.ConfigurationError):
            connection_kwargs(Kafka(api_key='ruim"chave'))

    def test_mensagens(self):
        assert parse_analysis('{"resumeId": 42}') == 42
        for bad in ("não é json", "{}", "[]", '{"resumeId": "x"}'):
            with pytest.raises(ex.Invalid):
                parse_analysis(bad)
        m = parse_email('{"to":"a@b.co","subject":"s","content":"c","type":"html"}')
        assert (m.to, m.type) == ("a@b.co", "html")
        with pytest.raises(ex.Invalid):
            parse_email('{"image": "%%%"}')
        assert parse_vacancy_vector('{"action": "upsert", "vacancyId": 3}') == ("upsert", 3)
        assert parse_resume_vector('{"action": "delete", "savedResumeId": 4}') == ("delete", 4)
        with pytest.raises(ex.Invalid):
            parse_vacancy_vector('{"action": "outra", "vacancyId": 3}')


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
        assert validate(EmailMessage.html("a@gmail.com", "s", "<p>x</p>")) is None
        for bad in (EmailMessage("sem-arroba", "s", "c"), EmailMessage("a@gmail.com", " ", "c"),
                    EmailMessage("a@gmail.com", "s", ""), None):
            with pytest.raises(ex.Invalid):
                validate(bad)

    def test_composer_escapa(self):
        mail = HtmlEmailComposer().verification_code(CodePurpose.SIGNUP, "a@gmail.com", "<b>Ana</b>", "123456")
        assert "123456" in mail.content and "<b>Ana</b>" not in mail.content and "&lt;b&gt;" in mail.content
        assert escape("a&b") == "a&amp;b"
        stage = HtmlEmailComposer().stage_changed("a@gmail.com", "Ana", "Dev", "Entrevista", 2, 3)
        assert "Etapa 2 de 3" in stage.content and stage.subject == "Sua candidatura para Dev: etapa Entrevista"
        assert "cid:brand-image" not in stage.content and stage.image is None

    def test_composer_com_empresa_e_imagem(self):
        logo = (b"\x89PNG\r\n\x1a\nxx", "image/png")
        stage = HtmlEmailComposer().stage_changed("a@gmail.com", "Ana", "Dev", "Entrevista", 2, 3, "Acme <Ltda>", logo)
        assert "cid:brand-image" in stage.content and "Acme &lt;Ltda&gt;" in stage.content and stage.image == logo[0]
        doc = "<!DOCTYPE html><html><body style='x'><p>Oi</p></body></html>"
        result = HtmlEmailComposer().analysis_result("a@gmail.com", "Assunto", doc, "Dev", "Acme", logo)
        assert result.content.index("Acme") < result.content.index("<p>Oi</p>") and result.image_type == "image/png"
        assert HtmlEmailComposer().analysis_result("a@gmail.com", "A", doc, "Dev").content == doc


class TestEnvFile:
    def test_le_o_env_sem_sobrescrever_o_ambiente(self, tmp_path, monkeypatch):
        (tmp_path / ".env").write_text("RH_TESTE_A=do-arquivo\nRH_TESTE_B=do-arquivo  # comentário\n")
        monkeypatch.setenv("RH_TESTE_B", "do-ambiente")
        monkeypatch.delenv("RH_TESTE_A", raising=False)
        monkeypatch.setenv("ENV_FILE", str(tmp_path / ".env"))
        assert find_env_file() == tmp_path / ".env" and load_env_file() == tmp_path / ".env"
        assert os.environ["RH_TESTE_A"] == "do-arquivo" and os.environ["RH_TESTE_B"] == "do-ambiente"
        monkeypatch.delenv("RH_TESTE_A")

    def test_sem_arquivo_segue_so_com_as_variaveis(self, tmp_path, monkeypatch):
        monkeypatch.setenv("ENV_FILE", str(tmp_path / "nao-existe.env"))
        monkeypatch.setenv("ADMIN_EMAIL", "x@gmail.com")
        assert load_env_file() is None and Settings.from_env().admin_email == "x@gmail.com"
