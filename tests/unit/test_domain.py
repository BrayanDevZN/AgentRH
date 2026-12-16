import uuid
from datetime import datetime, timedelta, timezone

import pytest

import exceptions as ex
from auth import JwtService, TokenType, six_digits
from repository.database.models import ResumeStatus, Role, Vacancy
from service import rules, stages
from service import permissions as perms
from service.analysis import AnalysisResult
from service.photo import validate_photo
from tests.support import policy, user

NOW = datetime(2026, 11, 3, 12, 0, tzinfo=timezone.utc)


class TestRules:
    def test_email_exige_sufixo_exato(self):
        assert rules.email("  Ana@GMAIL.com ") == "ana@gmail.com"
        for bad in ("x@gmail.com.outro.com", "ana@outlook.com", "", None, "a..b@gmail.com", "@gmail.com"):
            with pytest.raises(ex.Invalid):
                rules.email(bad)

    def test_senha(self):
        assert rules.password("Senha1234") == "Senha1234"
        for bad in ("curta1A", "semmaiuscula1", "SEMMINUSCULA1", "SemNumeroAqui", None, "A1b" * 30):
            with pytest.raises(ex.Invalid):
                rules.password(bad)

    def test_cpf_aceita_mascara(self):
        assert rules.cpf("123.456.789-01") == "12345678901"
        with pytest.raises(ex.Invalid):
            rules.cpf("123")

    def test_idade_genero_codigo(self):
        assert rules.age(18) == 18
        for bad in (17, None, 121):
            with pytest.raises(ex.Invalid):
                rules.age(bad)
        assert rules.gender("Female").value == "female"
        with pytest.raises(ex.Invalid):
            rules.gender("x")
        assert rules.code(" 123456 ") == "123456"
        with pytest.raises(ex.Invalid):
            rules.code("12345")

    def test_textos_da_vaga(self):
        assert rules.optional_text("   ", "x") is None
        assert rules.vacancy_name("  Dev   Python ") == "Dev Python"
        with pytest.raises(ex.Invalid):
            rules.vacancy_description(" ")


class TestStages:
    def test_padrao_e_triagem_sempre_primeira(self):
        assert stages.normalize(None) == stages.DEFAULT_STAGES
        assert stages.normalize(["", " "]) == stages.DEFAULT_STAGES
        assert stages.normalize(["Entrevista", "entrevista", "Teste"]) == ("Triagem", "Entrevista", "Teste")

    def test_limites(self):
        with pytest.raises(ex.Invalid):
            stages.normalize(["x" * 41])
        with pytest.raises(ex.Invalid):
            stages.normalize([f"e{i}" for i in range(10)])
        with pytest.raises(ex.Invalid):
            stages.normalize(["a\x00b"])

    def test_banco(self):
        assert stages.parse(stages.join(("Triagem", "Teste"))) == ("Triagem", "Teste")
        assert stages.parse(None) == stages.DEFAULT_STAGES


class TestAnalysisResult:
    HTML = "<!DOCTYPE html><html><body><p>Olá | mundo</p></body></html>"

    def test_parse_e_reason(self):
        r = AnalysisResult.parse(f"aproved | Resultado  da vaga | {self.HTML}")
        assert r.decision == ResumeStatus.APROVED and r.subject == "Resultado da vaga" and "|" in r.html
        assert r.reason().startswith("Resultado da vaga\n\nOlá | mundo")

    def test_tolera_cerca_de_codigo_e_maiusculas(self):
        r = AnalysisResult.parse(f"```\nRECUSE | Assunto | {self.HTML}\n```")
        assert r.decision == ResumeStatus.RECUSE

    @pytest.mark.parametrize("raw", [None, "", "aproved | so assunto", "talvez | a | <html></html>",
                                     "aproved |  | <html></html>", "aproved | a | sem html",
                                     "aproved | Professional subject text | <!DOCTYPE html><html><body>Olá mundo</body></html>",
                                     "aproved | Assunto | <!DOCTYPE html><html><body>...</body></html>",
                                     "aproved | Assunto | <html><body>Olá mundo</body></html>",
                                     "aproved | Assunto | <!DOCTYPE html><html><body>Olá mundo</body>",
                                     "aproved | Assunto | <!DOCTYPE html><html><body><script>x</script>Olá mundo</body></html>"])
    def test_formato_invalido(self, raw):
        with pytest.raises(ex.Unprocessable):
            AnalysisResult.parse(raw)


class TestJwt:
    def test_ciclo(self):
        jwt, sub = JwtService("s" * 32), uuid.uuid4()
        token = jwt.issue(sub, TokenType.ACCESS, NOW)
        assert jwt.verify(token, TokenType.ACCESS, NOW).subject == sub

    def test_tipo_expiracao_assinatura(self):
        jwt, sub = JwtService("s" * 32), uuid.uuid4()
        token = jwt.issue(sub, TokenType.ACCESS, NOW)
        with pytest.raises(ex.Unauthorized):
            jwt.verify(token, TokenType.REFRESH, NOW)
        with pytest.raises(ex.Unauthorized, match="expirada"):
            jwt.verify(token, TokenType.ACCESS, NOW + timedelta(minutes=16))
        head, body, sig = token.split(".")
        for forged in (f"{head}.{body}.{sig[:-2]}xx", f"{head}.{body}", "", None, "a.b.c"):
            with pytest.raises(ex.Unauthorized):
                jwt.verify(forged, TokenType.ACCESS, NOW)
        with pytest.raises(ex.Unauthorized):
            JwtService("outro" * 10).verify(token, TokenType.ACCESS, NOW)

    def test_segredo_curto(self):
        with pytest.raises(ex.ConfigurationError):
            JwtService("curto")

    def test_codigo_de_seis_digitos(self):
        assert all(len(six_digits()) == 6 for _ in range(50))


class TestAccessPolicy:
    def test_raiz_promove_e_rebaixa(self):
        p = policy()
        root = user(1, "root@gmail.com", Role.ADMIN)
        admin = user(2, "adm@gmail.com", Role.ADMIN)
        common = user(3, "u@gmail.com")
        assert p.is_root(root) and not p.is_root(admin)
        p.check_promote(admin, common)
        with pytest.raises(ex.Conflict):
            p.check_promote(root, admin)
        p.check_demote(root, admin)
        with pytest.raises(ex.Forbidden):
            p.check_demote(admin, root)
        with pytest.raises(ex.Forbidden):
            p.check_demote(root, root)

    def test_exclusao(self):
        p = policy()
        root, admin, common = user(1, "root@gmail.com", Role.ADMIN), user(2, "a@gmail.com", Role.ADMIN), user(3)
        p.check_delete(common, common)
        p.check_delete(root, common)
        with pytest.raises(ex.Forbidden):
            p.check_delete(admin, common)
        with pytest.raises(ex.Forbidden):
            p.check_delete(root, root)


class TestModels:
    def test_foto_confere_o_conteudo(self):
        for content, content_type in ((b"\xff\xd8\xff\xe0abc", "image/jpeg"), (b"\x89PNG\r\n\x1a\nxx", "image/png"),
                                      (b"RIFF\x00\x00\x00\x00WEBPxx", "image/webp")):
            assert validate_photo(content) == (content, content_type)
        for bad in (None, b"", b"GIF89a....", b"<svg/>", b"\xff\xd8\xff" + b"x" * (2 * 1024 * 1024)):
            with pytest.raises(ex.Invalid):
                validate_photo(bad)

    def test_vaga_expirada(self):
        v = Vacancy(name="n", description="d", expires_at=NOW)
        assert v.is_expired(NOW) and not v.is_expired(NOW - timedelta(seconds=1))
        assert not Vacancy(name="n", description="d").is_expired(NOW)
        assert stages.parse(Vacancy(name="n", description="d").stages) == stages.DEFAULT_STAGES


class TestCompanyRules:
    def test_cnpj(self):
        assert rules.cnpj("11.222.333/0001-81") == "11222333000181"
        for bad in ("11.222.333/0001-82", "123", "", None, "00000000000000", "11111111111111"):
            with pytest.raises(ex.Invalid):
                rules.cnpj(bad)

    def test_textos_e_site(self):
        assert rules.company_name("  Acme   Ltda ") == "Acme Ltda"
        for bad in ("", "A", "x" * 121, None):
            with pytest.raises(ex.Invalid):
                rules.company_name(bad)
        assert rules.niche(" Tecnologia ") == "Tecnologia"
        with pytest.raises(ex.Invalid):
            rules.niche(" ")
        assert rules.website("https://acme.com.br/vagas") == "https://acme.com.br/vagas" and rules.website("") is None
        for bad in ("acme.com", "ftp://x.com", "javascript:alert(1)", "https://a b.com"):
            with pytest.raises(ex.Invalid):
                rules.website(bad)
        assert rules.location("  São Paulo / SP ") == "São Paulo / SP"

    def test_permissoes(self):
        P = perms.CompanyPermission
        assert perms.parse_all(["vacancies", " RESUMES "]) == {P.VACANCIES, P.RESUMES}
        assert perms.parse_all(None) == frozenset()
        for bad in (["admin"], "vacancies", 5):
            with pytest.raises(ex.Invalid):
                perms.parse_all(bad)
        assert perms.split(perms.join({P.MEMBERS, P.COMPANY})) == {P.MEMBERS, P.COMPANY}
