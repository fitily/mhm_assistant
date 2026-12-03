from types import SimpleNamespace

import pytest

from app.core.config import get_settings
from app.domain.retrieval.retriever import get_retriever
from app.infrastructure.rag import llamaindex_retriever as lr
from app.infrastructure.rag.pgvector_retriever import PgVectorRetriever


def _result(text, score, **metadata):
    return SimpleNamespace(node=SimpleNamespace(metadata=metadata, get_content=lambda: text), score=score)


class FakeIndex:
    def __init__(self, results):
        self.results, self.calls = results, []

    def as_retriever(self, similarity_top_k):
        self.calls.append(similarity_top_k)
        return SimpleNamespace(retrieve=lambda query: self.results)


def test_hits_have_the_format_expected_by_ranking_and_citations():
    index = FakeIndex([_result("Gestion de l'hygiène menstruelle", 0.81, file_name="mhm.pdf", page=7)])

    hits = lr.LlamaIndexRetriever(index).search("hygiène menstruelle", 32)

    assert hits == [{"file_name": "mhm.pdf", "page": 7, "content": "Gestion de l'hygiène menstruelle",
                     "score": 0.81}]
    assert index.calls == [32]


def test_hits_are_sorted_by_decreasing_score_and_missing_values_are_safe():
    index = FakeIndex([_result("b", 0.4, file_name="a.pdf", page=1), _result("c", None),
                       _result("a", 0.9, file_name="a.pdf", page=2)])

    hits = lr.LlamaIndexRetriever(index).search("q", 3)

    assert [h["content"] for h in hits] == ["a", "b", "c"]
    assert hits[-1] == {"file_name": "?", "page": None, "content": "c", "score": 0.0}


@pytest.fixture
def fresh(monkeypatch):
    get_settings.cache_clear()
    get_retriever.cache_clear()
    yield monkeypatch
    get_settings.cache_clear()
    get_retriever.cache_clear()


def test_backend_defaults_to_llamaindex(fresh):
    fresh.delenv("RAG_BACKEND", raising=False)
    assert isinstance(get_retriever(), lr.LlamaIndexRetriever)


def test_legacy_retriever_stays_available_with_pgvector(fresh):
    fresh.setenv("RAG_BACKEND", "pgvector")
    assert isinstance(get_retriever(), PgVectorRetriever)


def test_backend_llamaindex_is_selected_by_setting(fresh):
    fresh.setenv("RAG_BACKEND", " LlamaIndex ")
    assert isinstance(get_retriever(), lr.LlamaIndexRetriever)
