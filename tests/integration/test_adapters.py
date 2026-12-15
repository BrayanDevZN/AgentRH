import io
import json
import zipfile

import httpx
import pytest
from docx import Document

from rhhub.domain import exceptions as ex
from rhhub.domain.models import DocumentType
from rhhub.infra.document.extractor import PdfDocxTextExtractor
from rhhub.infra.google.client import GoogleOAuthClient, LoginFailure
from rhhub.infra.llm import providers
from rhhub.infra.llm.providers import AiException, OpenAiCompatibleProvider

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


def provider(handler, **kw):
    return OpenAiCompatibleProvider("groq", "chave", "modelo-x", "https://llm.test/v1", 5,
                                    transport=httpx.MockTransport(handler))


async def test_llm_envia_prompt_e_le_a_resposta():
    seen = {}

    def handler(request: httpx.Request):
        seen["auth"], seen["body"], seen["url"] = request.headers["authorization"], json.loads(request.content), \
            str(request.url)
        return httpx.Response(200, json={"choices": [{"message": {"content": "resposta"}}]})

    assert await provider(handler).complete("sistema", "usuario") == "resposta"
    assert seen["auth"] == "Bearer chave" and seen["url"] == "https://llm.test/v1/chat/completions"
    assert seen["body"]["model"] == "modelo-x"
    assert seen["body"]["messages"] == [{"role": "system", "content": "sistema"},
                                        {"role": "user", "content": "usuario"}]


async def test_llm_espera_o_retry_after_no_429(monkeypatch):
    waits, calls = [], []

    async def fake_sleep(seconds):
        waits.append(seconds)

    monkeypatch.setattr(providers.asyncio, "sleep", fake_sleep)

    def handler(request):
        calls.append(1)
        if len(calls) < 3:
            return httpx.Response(429, headers={"Retry-After": "7"})
        return httpx.Response(200, json={"choices": [{"message": {"content": "ok"}}]})

    assert await provider(handler).complete("s", "u") == "ok" and waits == [7.0, 7.0]


async def test_llm_desiste_depois_de_duas_esperas(monkeypatch):
    async def no_sleep(_):
        return None

    monkeypatch.setattr(providers.asyncio, "sleep", no_sleep)
    with pytest.raises(AiException, match="HTTP 429"):
        await provider(lambda r: httpx.Response(429)).complete("s", "u")


@pytest.mark.parametrize("response", [httpx.Response(500, text="quebrou"),
                                      httpx.Response(200, json={"choices": []}),
                                      httpx.Response(200, json={"choices": [{"message": {"content": "  "}}]})])
async def test_llm_erros_viram_ai_exception(response):
    with pytest.raises(AiException):
        await provider(lambda r: response).complete("s", "u")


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
    with pytest.raises(LoginFailure) as e:
        await client.fetch_profile("abc")
    assert e.value.reason == "invalid_grant"
    with pytest.raises(LoginFailure) as e:
        await google(lambda r: httpx.Response(502, text="<html>")).fetch_profile("abc")
    assert e.value.reason == "google_http_502"
    with pytest.raises(ex.Unauthorized):
        await client.fetch_profile("")
