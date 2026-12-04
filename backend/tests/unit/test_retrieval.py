from types import SimpleNamespace

import pytest

from app.domain.retrieval import documents
from app.services import chat_service


# Faux retriever « embedding + similarité » : ces tests décrivent la logique de documents.get_doc_context (seuils,
# traduction de secours) indépendamment du moteur de recherche.
vectors_stub = SimpleNamespace(similar=None)


class _EmbeddingRetriever:
    def search(self, query, k, stage="embedding"):
        vector = documents.ollama.embed([query], stage=stage)[0]
        return vectors_stub.similar(vector, k)


@pytest.fixture(autouse=True)
def fake_retriever(monkeypatch):
    monkeypatch.setattr(documents, "get_retriever", lambda: _EmbeddingRetriever())


def test_below_threshold_returns_no_context(monkeypatch):
    settings = SimpleNamespace(top_k=4, min_score=0.55, min_best_score=0.55, max_context_chars=1000)
    monkeypatch.setattr(documents, "get_settings", lambda: settings)
    monkeypatch.setattr(documents.ollama, "embed", lambda texts, **kwargs: [[0.0]])
    monkeypatch.setattr(vectors_stub, "similar", lambda vector, k: [
        {"score": 0.54, "file_name": "guide.pdf", "page": 1, "content": "irrelevant"}])

    assert documents.get_doc_context("question") == ("", [])


def test_non_english_query_is_searched_as_written_without_translation(monkeypatch):
    settings = SimpleNamespace(top_k=4, min_score=0.55, min_best_score=0.55, max_context_chars=1000)
    monkeypatch.setattr(documents, "get_settings", lambda: settings)

    def no_translation(*args, **kwargs):
        raise AssertionError("Pas de traduction quand la recherche directe trouve un passage.")

    monkeypatch.setattr(documents.ollama, "complete", no_translation)
    embedded = []
    monkeypatch.setattr(documents.ollama, "embed",
                        lambda texts, **kwargs: embedded.extend(texts) or [[0.0]])
    monkeypatch.setattr(vectors_stub, "similar", lambda vector, k: [
        {"score": 0.6, "file_name": "qc.pdf", "page": 84, "content": "Aza mahandro sakafo iray efitra"}])

    context, sources = documents.get_doc_context("Inona no tokony hatao ?", language="mg")

    assert embedded == ["Inona no tokony hatao ?"]
    assert "Aza mahandro sakafo" in context
    assert sources == [(0.6, "qc.pdf - page 84")]


def test_translation_is_only_a_fallback_when_nothing_passes_the_threshold(monkeypatch):
    settings = SimpleNamespace(top_k=4, min_score=0.55, min_best_score=0.55, max_context_chars=1000)
    monkeypatch.setattr(documents, "get_settings", lambda: settings)
    monkeypatch.setattr(documents.ollama, "complete", lambda *args, **kwargs: "What is HIV?")
    embedded = []

    def embed(texts, **kwargs):
        embedded.extend(texts)
        return [[float(len(embedded))]]

    monkeypatch.setattr(documents.ollama, "embed", embed)
    monkeypatch.setattr(vectors_stub, "similar", lambda vector, k: [
        {"score": 0.40 if vector[0] == 1.0 else 0.56, "file_name": "guide.pdf", "page": 1,
         "content": "HIV definition"}])

    context, sources = documents.get_doc_context("C'est quoi le VIH ?", language="fr")

    assert embedded == ["C'est quoi le VIH ?", "What is HIV?"]
    assert "HIV definition" in context
    assert sources == [(0.56, "guide.pdf - page 1")]


def test_malagasy_query_is_translated_before_vector_search(monkeypatch):
    seen = []
    monkeypatch.setattr(
        documents.ollama, "complete",
        lambda prompt, *args, **kwargs: seen.append(prompt) or "What are HIV symptoms?")

    translated = documents._english_query("Inona no soritr'aretin'ny VIH?", [], "mg")

    assert translated == "What are HIV symptoms?"
    assert "English search query" in seen[0]


def test_empty_retrieval_does_not_call_the_llm(monkeypatch):
    monkeypatch.setattr(chat_service, "get_doc_context", lambda *args: ("", []))

    def unexpected_call(*args, **kwargs):
        raise AssertionError("appel LLM inattendu")

    monkeypatch.setattr(chat_service.ollama, "complete", unexpected_call)

    result = chat_service._docs("question", "fr", [])

    assert result.text == "Je ne trouve pas cette information dans les documents Quality Metrics (QM) disponibles. Ma base documentaire ne contient que ces documents."


def test_document_citations_are_built_from_retrieved_metadata(monkeypatch):
    monkeypatch.setattr(chat_service, "get_doc_context",
                        lambda *args: ("EXTRAITS : contenu", [(0.8, "guide.pdf - page 1")]))
    monkeypatch.setattr(chat_service.ollama, "stream",
                        lambda *args, **kwargs:
                        "A grounded answer.\nSources: autre.pdf - page 5")

    result = chat_service._docs("question", "fr", [])

    assert "autre.pdf" not in result.text
    assert "guide.pdf - page 1" in result.text






def test_useless_document_response_is_rejected(monkeypatch):
    monkeypatch.setattr(chat_service, "get_doc_context",
                        lambda *args: ("EXTRAITS : contexte", [(0.8, "guide.pdf - page 1")]))
    monkeypatch.setattr(chat_service.ollama, "stream",
                        lambda *args, **kwargs: "Hello, how can I help?")

    result = chat_service._docs("What is in this document?", "en", [])

    assert result.text.startswith("I cannot find this information in the available Quality Metrics (QM) documents.")
    assert "guide.pdf - page 1" in result.text


def test_get_doc_context_uses_the_retriever_interface(monkeypatch):
    settings = SimpleNamespace(top_k=4, min_score=0.55, min_best_score=0.55, max_context_chars=1000)
    monkeypatch.setattr(documents, "get_settings", lambda: settings)
    calls = []

    class FakeRetriever:
        def search(self, query, k, stage="embedding"):
            calls.append((query, k))
            return [{"score": 0.9, "file_name": "mhm.pdf", "page": 4, "content": "MHM guideline text"}]

    monkeypatch.setattr(documents, "get_retriever", lambda: FakeRetriever())

    context, sources = documents.get_doc_context("What is MHM?")

    assert calls == [("What is MHM?", 32)]
    assert "MHM guideline text" in context
    assert sources == [(0.9, "mhm.pdf - page 4")]


def _two_threshold_settings():
    return SimpleNamespace(top_k=4, min_score=0.45, min_best_score=0.55, max_context_chars=1000)


def test_no_context_when_the_best_passage_is_below_the_best_threshold(monkeypatch):
    monkeypatch.setattr(documents, "get_settings", _two_threshold_settings)
    monkeypatch.setattr(documents.ollama, "embed", lambda texts, **kwargs: [[0.0]])
    monkeypatch.setattr(vectors_stub, "similar", lambda vector, k: [
        {"score": 0.507, "file_name": "qc.pdf", "page": 107, "content": "aminoglycosides therapy"},
        {"score": 0.48, "file_name": "qc.pdf", "page": 19, "content": "gestational age"}])

    assert documents.get_doc_context("What is the treatment of malaria in adults?") == ("", [])


def test_passages_down_to_min_score_are_kept_once_the_best_one_passes(monkeypatch):
    monkeypatch.setattr(documents, "get_settings", _two_threshold_settings)
    monkeypatch.setattr(documents.ollama, "embed", lambda texts, **kwargs: [[0.0]])
    monkeypatch.setattr(vectors_stub, "similar", lambda vector, k: [
        {"score": 0.62, "file_name": "qc.pdf", "page": 1, "content": "Pediatric service overview"},
        {"score": 0.50, "file_name": "qc.pdf", "page": 10, "content": "Healthy food after breastfeeding"},
        {"score": 0.40, "file_name": "qc.pdf", "page": 99, "content": "Unrelated passage"}])

    context, sources = documents.get_doc_context("What is a pediatric service?")

    assert [label for _, label in sources] == ["qc.pdf - page 1", "qc.pdf - page 10"]
    assert "Unrelated passage" not in context


def test_malagasy_question_gets_the_malagasy_paragraphs_of_the_passages(monkeypatch):
    settings = SimpleNamespace(top_k=4, min_score=0.45, min_best_score=0.55, max_context_chars=7000)
    monkeypatch.setattr(documents, "get_settings", lambda: settings)
    monkeypatch.setattr(documents.ollama, "embed", lambda texts, **kwargs: [[0.0]])
    english = "Pediatric service overview for the whole hospital with no translation at all."
    bilingual = ("Please always come back for all check-ups.\n(1. Miverena foana amin'ny fanaraha-maso rehetra "
                 "satria tianay arahina ny fahasalaman'ny zanakao)")
    monkeypatch.setattr(vectors_stub, "similar", lambda vector, k: [
        {"score": 0.70, "file_name": "qc.pdf", "page": 1, "content": english},
        {"score": 0.62, "file_name": "qc.pdf", "page": 84, "content": bilingual},
        {"score": 0.60, "file_name": "qc.pdf", "page": 83, "content": bilingual.replace("1.", "2.")}])

    context, sources = documents.get_doc_context("Inona no tokony hataon'ny ray aman-dreny?", language="mg")

    assert "Miverena foana" in context and "Please always" not in context and "Pediatric service" not in context
    assert [label for _, label in sources] == ["qc.pdf - page 83", "qc.pdf - page 84"]  # ordre du document
