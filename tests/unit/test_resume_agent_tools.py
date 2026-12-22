import pytest
from langchain_core.messages import AIMessage
from langchain_core.tools import StructuredTool

import exceptions as ex
from agent import Agent, Answer
from repository.database.models import SavedResume, User
from service.resume_actions import run_resume_action
from service.tools.resumes import resume_tools
from utils.document import DocumentType, PdfDocxTextExtractor
from utils.pdf_writer import build_pdf, fit_pages


class FakeSaved:
    def __init__(self):
        self.deleted, self.updated = [], []

    async def get(self, actor, id_):
        return SavedResume(id=id_, user_id=actor.id, title="Backend")

    async def delete(self, actor, id_):
        self.deleted.append(id_)

    async def update_from_pages(self, actor, id_, pages):
        self.updated.append((id_, pages))
        return await self.get(actor, id_)


class FakePending:
    def __init__(self):
        self.actions = []

    async def put(self, conversation_id, actions):
        self.actions = list(actions)


ACTOR = User(id=1, email="a@gmail.com")


def tools(saved, pending):
    built = resume_tools(saved, pending, ACTOR, 9)
    return {t.name: t for t in built}


async def test_varios_de_uma_vez_so_pedem_permissao():
    saved, pending = FakeSaved(), FakePending()
    built = tools(saved, pending)
    await built["delete_resumes"].ainvoke({"items": [{"resume_id": 3}, {"resume_id": 4}]})
    await built["update_resumes"].ainvoke({"items": [{"resume_id": 5, "pages": ["# Ana"], "color": ""}]})
    assert [(a["action"], a["resume_id"]) for a in pending.actions] == [("delete", 3), ("delete", 4), ("update", 5)]
    assert saved.deleted == [] and saved.updated == []


async def test_acao_permitida_e_executada():
    saved = FakeSaved()
    await run_resume_action(saved, ACTOR, {"action": "delete", "resume_id": 3, "title": "Backend"})
    assert saved.deleted == [3]
    with pytest.raises(ex.Invalid):
        await run_resume_action(saved, ACTOR, {"action": "outra", "resume_id": 3})


def test_pdf_gerado_tem_o_texto_e_uma_pagina_por_item():
    content = build_pdf(["# Ana\n## Experiência\n- **Dev** na Acme <b>", "## Projetos 🚀"])
    extractor = PdfDocxTextExtractor()
    assert extractor.detect(content) == DocumentType.PDF
    text = extractor.extract(content, DocumentType.PDF)
    assert "Acme <b>" in text and "Projetos" in text
    from io import BytesIO

    from pypdf import PdfReader
    assert len(PdfReader(BytesIO(content)).pages) == 2
    with pytest.raises(ex.Invalid):
        build_pdf(["   "])


class FakeChat:
    """Pede a ferramenta na primeira chamada e responde em texto na segunda."""

    def __init__(self, name):
        self.name, self.calls = name, 0

    def bind_tools(self, tools):
        return self

    async def ainvoke(self, messages):
        self.calls += 1
        calls = [{"name": self.name, "args": {}, "id": "1"}] if self.calls == 1 else []
        return AIMessage(content="" if calls else "texto da IA", tool_calls=calls)


@pytest.mark.parametrize("result, direct, expected, calls", [
    ("Pronto", True, "Pronto", 1),
    ("Error: falhou", True, "texto da IA", 2),
    ("dados", False, "texto da IA", 2),
])
async def test_resultado_direto_nao_volta_para_a_ia(result, direct, expected, calls):
    async def run() -> str:
        return result

    tool = StructuredTool.from_function(coroutine=run, name="acao", description="x", return_direct=direct)
    chat = FakeChat("acao")
    agent = Agent("teste", "m", None, None, 1, chat=chat).with_tools([tool])
    answers = [e.text async for e in agent.converse("", []) if isinstance(e, Answer)]
    assert answers == [expected] and chat.calls == calls


def test_pdf_colorido_e_cor_invalida():
    assert build_pdf(["# Ana\n## Projetos\n- um"], "#1F4E79").startswith(b"%PDF-")
    with pytest.raises(ex.Invalid):
        build_pdf(["# Ana"], "azul")


def test_texto_grande_encolhe_para_caber_e_avisa_quando_nao_da():
    from io import BytesIO

    from pypdf import PdfReader

    assert len(PdfReader(BytesIO(build_pdf(["\n".join(["- item"] * 50)]))).pages) == 1
    with pytest.raises(ex.Unprocessable):
        build_pdf(["\n".join(["- item"] * 200)])


def test_o_que_nao_cabe_vai_para_a_proxima_pagina():
    text = "\n".join(["## Experiência", *["- item"] * 120])
    pages = fit_pages([text])
    assert len(pages) == 2 and len(PdfReader(BytesIO(build_pdf(pages))).pages) == 2
    assert fit_pages(["# Ana"]) == ["# Ana"]
