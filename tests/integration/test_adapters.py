import io
import json
import zipfile

import httpx
import pytest
from docx import Document

import exceptions as ex
from agent import Agent, DisabledAgent, FixedAgent, build_agent, load_prompt
from agent.response import NO_KEY
from config.settings import Ai, Google, Settings
from utils.document import DocumentType, PdfDocxTextExtractor
from utils.google import DisabledGoogle, GoogleOAuthClient, build_google

extractor = PdfDocxTextExtractor()


def pdf_with_text(text: str) -> bytes:
    objs = ["<< /Type /Catalog /Pages 2 0 R >>", "<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
            "<< /Type /Page /Parent 2 0 R /MediaBox [0 0 300 100] /Contents 4 0 R "
            "/Resources << /Font << /F1 5 0 R >> >> >>"]
    stream = f"BT /F1 12 Tf 10 50 Td ({text}) Tj ET"
    objs += [f"<< /Length {len(stream)} >>\nstream\n{stream}\nendstream", "<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>"]
    out, offsets = b"%PDF-1.4\n", []
    for i, body in enumerate(objs, 1):
        offsets.append(len(out))
        out += f"{i} 0 obj\n{body}\nendobj\n".encode()
    xref = len(out)
    out += f"xref\n0 {len(objs) + 1}\n0000000000 65535 f \n".encode()
    out += "".join(f"{o:010d} 00000 n \n" for o in offsets).encode()
    return out + f"trailer\n<< /Size {len(objs) + 1} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF".encode()


def docx_with_text(text: str) -> bytes:
    buffer = io.BytesIO()
    doc = Document()
    doc.add_paragraph(text)
    doc.save(buffer)
    return buffer.getvalue()


def test_detecta_pelo_conteudo_e_le_pdf_e_docx():
    pdf, docx = pdf_with_text("Engenheira Python"), docx_with_text("Analista de dados")
    assert extractor.detect(pdf) == DocumentType.PDF and extractor.detect(docx) == DocumentType.DOCX
    assert "Engenheira Python" in extractor.extract(pdf, DocumentType.PDF)
    assert "Analista de dados" in extractor.extract(docx, DocumentType.DOCX)


def test_recusa_o_que_nao_e_documento():
    other_zip = io.BytesIO()
    with zipfile.ZipFile(other_zip, "w") as z:
        z.writestr("planilha.xml", "x")
    for bad in (b"", None, b"GIF89a", b"MZ\x90\x00", other_zip.getvalue(), b"%PDFx"):
        assert extractor.detect(bad) is None


def test_arquivo_corrompido_vira_unprocessable():
    with pytest.raises(ex.Unprocessable):
        extractor.extract(b"%PDF-1.4 lixo", DocumentType.PDF)
    with pytest.raises(ex.Unprocessable):
        extractor.extract(b"PK\x03\x04lixo", DocumentType.DOCX)


class FakeChat:
    """Faz o papel do ChatOpenAI: guarda o que recebeu e devolve (ou levanta) o combinado."""

    def __init__(self, reply=None, error=None):
        self.reply, self.error, self.seen = reply, error, None

    async def ainvoke(self, messages):
        self.seen = messages
        if self.error:
            raise self.error
        from langchain_core.messages import AIMessage
        return AIMessage(content=self.reply)


@pytest.mark.llm
async def test_llm_envia_prompt_de_sistema_e_entrada_e_le_a_resposta():
    chat = FakeChat("resposta")
    assert await Agent("groq", "m", None, None, 5, chat=chat).complete("sistema", "usuario") == "resposta"
    assert [(type(m).__name__, m.content) for m in chat.seen] == [("SystemMessage", "sistema"),
                                                                  ("HumanMessage", "usuario")]


@pytest.mark.llm
async def test_llm_junta_os_prompts_dos_arquivos():
    chat = FakeChat("resposta")
    await Agent("x", "m", None, None, 5, chat=chat).respond("entrada", prompts=["resume_analysis"])
    assert chat.seen[0].content == load_prompt("resume_analysis")


@pytest.mark.llm
async def test_llm_blocos_de_conteudo_viram_texto():
    chat = FakeChat([{"type": "text", "text": "a"}, {"type": "text", "text": "b"}])
    assert await Agent("x", "m", None, None, 5, chat=chat).complete("s", "u") == "ab"


@pytest.mark.llm
@pytest.mark.parametrize("chat", [FakeChat("  "), FakeChat(error=RuntimeError("HTTP 500"))])
async def test_llm_erros_e_resposta_vazia_viram_ai_error(chat):
    with pytest.raises(ex.AiError):
        await Agent("x", "m", None, None, 5, chat=chat).complete("s", "u")


@pytest.mark.llm
def test_cliente_langchain_aceita_base_url_e_chave_opcional():
    local = Agent("llm", "llama3", "http://localhost:11434/v1", None, 5)  # sem chave: servidor local
    assert str(local.chat.openai_api_base) == "http://localhost:11434/v1" and local.chat.model_name == "llama3"
    assert local.chat.openai_api_key.get_secret_value() == NO_KEY
    keyed = Agent("llm", "m", "https://x.test/v1", "segredo", 5)
    assert keyed.chat.openai_api_key.get_secret_value() == "segredo"


@pytest.mark.llm
async def test_escolha_do_provedor():
    pick = lambda ai, env="production": build_agent(Settings(environment=env, ai=ai))  # noqa: E731
    assert isinstance(pick(Ai(base_url="http://x/v1"), "test"), FixedAgent)
    assert isinstance(pick(Ai()), DisabledAgent)
    with pytest.raises(ex.ServiceUnavailable):
        await pick(Ai()).complete("s", "u")
    assert pick(Ai(base_url="http://localhost:11434/v1", model="llama3", openai_key="k")).model_name == "llama3"
    assert pick(Ai(openai_key="k")).name == "openai" and pick(Ai(groq_key="k")).name == "groq"
    assert pick(Ai(openai_key="k", groq_key="g")).name == "openai"  # OpenAI tem prioridade sobre o Groq


async def test_google_desligado_ou_incompleto():
    assert isinstance(build_google(Settings()), DisabledGoogle)
    with pytest.raises(ex.NotFound):
        await DisabledGoogle().fetch_profile("abc")
    with pytest.raises(ex.ConfigurationError):
        build_google(Settings(google=Google(enabled=True)))


def google(handler):
    return GoogleOAuthClient("id", "segredo", "https://app/cb", transport=httpx.MockTransport(handler))


def test_google_monta_a_url():
    url = google(lambda r: None).authorization_url("login.abc")
    assert url.startswith("https://accounts.google.com/o/oauth2/v2/auth?client_id=id") and "state=login.abc" in url
    assert "redirect_uri=https%3A%2F%2Fapp%2Fcb" in url and "scope=openid%20email%20profile" in url


async def test_google_troca_o_code_pelo_perfil():
    def handler(request: httpx.Request):
        if request.url.path == "/token":
            assert b"code=abc" in request.content and b"grant_type=authorization_code" in request.content
            return httpx.Response(200, json={"access_token": "tk"})
        assert request.headers["authorization"] == "Bearer tk"
        return httpx.Response(200, json={"sub": "123", "email": "Ana@Gmail.com", "email_verified": True,
                                         "name": "Ana"})

    client = GoogleOAuthClient("id", "s", "https://app/cb", token_url="https://g.test/token",
                               userinfo_url="https://g.test/userinfo", transport=httpx.MockTransport(handler))
    profile = await client.fetch_profile("abc")
    assert (profile.sub, profile.email, profile.email_verified, profile.name) == ("123", "ana@gmail.com", True, "Ana")


async def test_google_recusa_vira_codigo_curto():
    client = google(lambda r: httpx.Response(400, json={"error": "invalid_grant"}))
    with pytest.raises(ex.GoogleLoginFailure) as e:
        await client.fetch_profile("abc")
    assert e.value.reason == "invalid_grant"
    with pytest.raises(ex.GoogleLoginFailure) as e:
        await google(lambda r: httpx.Response(502, text="<html>")).fetch_profile("abc")
    assert e.value.reason == "google_http_502"
    with pytest.raises(ex.Unauthorized):
        await client.fetch_profile("")
