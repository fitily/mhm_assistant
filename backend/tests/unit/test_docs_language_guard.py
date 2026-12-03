import pytest

from app.services import document_answers

QUESTION = "Inona no tokony hataon'ny ray aman-dreny rehefa teraka tsy tonga volana ny zaza?"
MALAGASY_CONTEXT = ("EXTRAITS :\n[qc.pdf - page 83]\nTsy azonao adinona fa ny zanakao dia marefo kokoa noho ny zazakely.\n"
                    "\n1. Miverena foana amin'ny fanaraha-maso rehetra satria tianay arahina ny fahasalaman'ny zanakao.\n")
ENGLISH_CONTEXT = "EXTRAITS :\n[qc.pdf - page 5]\nPlease always come back for all check-ups of your baby.\n"
SOURCES = [(0.6, "qc.pdf - page 83")]


@pytest.fixture
def no_llm(monkeypatch):
    def forbidden(*args, **kwargs):
        raise AssertionError("llama3.2 ne doit pas générer de malagasy.")

    monkeypatch.setattr(document_answers.ollama, "stream", forbidden)
    monkeypatch.setattr(document_answers.ollama, "complete", forbidden)


def _docs(context):
    streamed = []
    result = document_answers._docs(QUESTION, "mg", [], on_docs_token=streamed.append,
                                    context_loader=lambda *args: (context, SOURCES))
    return result, streamed


def test_malagasy_question_is_answered_with_the_document_text_without_generation(no_llm):
    result, streamed = _docs(MALAGASY_CONTEXT)

    assert result.text.startswith(document_answers.DOCS_MALAGASY_LEAD)
    assert "Tsy azonao adinona fa ny zanakao dia marefo kokoa" in result.text
    assert "1. Miverena foana amin'ny fanaraha-maso rehetra" in result.text
    assert "Loharano: qc.pdf - page 83" in result.text
    assert result.mode == "DOCS" and result.sources == tuple(SOURCES)
    assert streamed and streamed[0].startswith(document_answers.DOCS_MALAGASY_LEAD)


def test_malagasy_question_without_malagasy_passage_shows_the_excerpts_not_a_generated_text(no_llm):
    result, streamed = _docs(ENGLISH_CONTEXT)

    assert result.audit_stage == "response_language"
    assert result.text.startswith(document_answers.DOCS_LANGUAGE_FALLBACK)
    assert "Please always come back for all check-ups" in result.text
    assert not streamed


def test_french_and_english_answers_are_still_generated(monkeypatch):
    monkeypatch.setattr(document_answers.ollama, "stream", lambda prompt, **kwargs: "The baby must be kept warm.")

    result = document_answers._docs("How to keep a premature baby warm?", "en", [],
                                    context_loader=lambda *args: (ENGLISH_CONTEXT, SOURCES))

    assert result.text.startswith("The baby must be kept warm.")
