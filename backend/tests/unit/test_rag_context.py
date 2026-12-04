"""Contexte documentaire QM : passages complets, plusieurs passages combinés, recherche exacte (« MHM »), pas de coupure.

Les quatre questions du test réel dans le chat (who is MHM, what is a pediatric service, what are the goals in
pediatric services, what to do before starting a shift) sont reproduites avec un faux retriever.
"""
from types import SimpleNamespace

from app.domain.retrieval import documents
from app.services import chat_service
from app.services.document_answers import _drop_unfinished_tail

LONG = ("Step one is to wash your hands before touching any patient. " * 20).strip()  # ≈ 1 200 caractères


def _settings(**kw):
    base = dict(top_k=5, min_score=0.45, min_best_score=0.55, max_context_chars=9000,
                rag_domain_terms=("MHM", "Ambovo", "QM"))
    return SimpleNamespace(**{**base, **kw})


class FakeRetriever:
    def __init__(self, hits, pages=None, keywords=None):
        self.hits, self.pages, self.keywords, self.keyword_calls = hits, pages or {}, keywords or [], []

    def search(self, query, k, stage="embedding"):
        return sorted(self.hits, key=lambda h: h["score"], reverse=True)

    def page_chunks(self, file_name, page):
        return self.pages.get((file_name, page), [])

    def keyword_search(self, terms, k):
        self.keyword_calls.append(terms)
        return self.keywords


def _hit(page, score, content, file="qm.pdf"):
    return {"file_name": file, "page": page, "score": score, "content": content}


def _use(monkeypatch, retriever, **settings):
    monkeypatch.setattr(documents, "get_settings", lambda: _settings(**settings))
    monkeypatch.setattr(documents, "get_retriever", lambda: retriever)


def test_a_retrieved_passage_is_given_whole_to_the_llm_not_cut_at_600_characters(monkeypatch):
    _use(monkeypatch, FakeRetriever([_hit(76, 0.8, LONG)]))

    context, sources = documents.get_doc_context("what to do before starting a shift", language="en")

    assert LONG in context  # avant : 600 caractères au plus par passage
    assert sources == [(0.8, "qm.pdf - page 76")]


def test_more_than_three_passages_are_kept_in_document_order(monkeypatch):
    hits = [_hit(p, 0.9 - i / 50, f"Passage de la page {p}.") for i, p in enumerate([88, 76, 86, 77, 90])]
    _use(monkeypatch, FakeRetriever(hits))

    context, sources = documents.get_doc_context("what to do before starting a shift", language="en")

    assert len(sources) == 5  # avant : 3 au plus, même avec TOP_K plus grand
    positions = [context.index(f"page {p}]") for p in (76, 77, 86, 88, 90)]
    assert positions == sorted(positions)  # lecture dans l'ordre du manuel


def test_best_pages_are_completed_with_their_other_passages(monkeypatch):
    first, second = "The goals of pediatric services are to prevent illness.", "They also aim to treat children early."
    retriever = FakeRetriever([_hit(5, 0.8, first)], pages={("qm.pdf", 5): [first, second]})
    _use(monkeypatch, retriever)

    context, sources = documents.get_doc_context("what are the goals in pediatric services", language="en")

    assert first in context and second in context
    assert context.index(first) < context.index(second)
    assert sources == [(0.8, "qm.pdf - page 5")]


def test_page_completion_is_skipped_when_it_would_exceed_the_context_budget(monkeypatch):
    first, other = "Goal one.", "x " * 400
    retriever = FakeRetriever([_hit(5, 0.8, first)], pages={("qm.pdf", 5): [first, other]})
    _use(monkeypatch, retriever, max_context_chars=300)

    context, _ = documents.get_doc_context("goals", language="en")

    assert first in context and other.strip() not in context


def test_a_passage_larger_than_the_budget_is_cut_at_a_sentence_end(monkeypatch):
    _use(monkeypatch, FakeRetriever([_hit(1, 0.8, LONG)]), max_context_chars=500)

    context, _ = documents.get_doc_context("shift", language="en")

    body = context.split("\n", 2)[2].strip()
    assert body.endswith("…") and body.removesuffix(" …").endswith(".")
    assert len(context) <= 500 + 10


def test_no_scientific_paper_markers_or_expanded_queries_are_added(monkeypatch):
    class Spy(FakeRetriever):
        def search(self, query, k, stage="embedding"):
            self.queries = getattr(self, "queries", []) + [query]
            return super().search(query, k, stage)

    spy = Spy([_hit(3, 0.9, "Results: the conclusion of the audit.")])
    _use(monkeypatch, spy)

    context, _ = documents.get_doc_context("what is an audit", language="en")

    assert "[RAG section" not in context
    assert spy.queries == ["what is an audit"]  # plus de seconde recherche « public awareness stigmatizing… »


def test_short_question_with_a_corpus_term_is_found_by_exact_search(monkeypatch):
    """« who is MHM » : l'embedding d'une question de trois mots reste sous le seuil, le terme exact retrouve la page."""
    about = _hit(1, 0.0, "MHM is the organisation that runs the hospital and wrote this manual. MHM works in Madagascar.")
    retriever = FakeRetriever([_hit(40, 0.50, "General note on hospital organisation.")], keywords=[about])
    _use(monkeypatch, retriever)

    context, sources = documents.get_doc_context("who is MHM", language="en")

    assert retriever.keyword_calls == [["MHM"]]
    assert "MHM is the organisation" in context
    assert [label for _, label in sources] == ["qm.pdf - page 1"]
    assert sources[0][0] >= 0.45  # score plancher, jamais 0


def test_exact_search_is_not_used_for_terms_that_are_not_corpus_terms(monkeypatch):
    retriever = FakeRetriever([_hit(40, 0.50, "General note.")], keywords=[_hit(2, 0.0, "HIV text")])
    _use(monkeypatch, retriever)

    assert documents.get_doc_context("what does HIV stand for", language="en") == ("", [])
    assert retriever.keyword_calls == []


def test_information_really_absent_stays_absent_even_with_a_corpus_term(monkeypatch):
    retriever = FakeRetriever([_hit(40, 0.30, "Unrelated.")], keywords=[])
    _use(monkeypatch, retriever)

    assert documents.get_doc_context("what is the MHM treatment of malaria", language="en") == ("", [])


def test_exact_search_failure_falls_back_to_vector_results(monkeypatch):
    class Broken(FakeRetriever):
        def keyword_search(self, terms, k):
            raise RuntimeError("db down")

    _use(monkeypatch, Broken([_hit(3, 0.8, "MHM quality metrics.")]))

    context, _ = documents.get_doc_context("who is MHM", language="en")

    assert "MHM quality metrics." in context


def test_unfinished_last_sentence_is_dropped_but_complete_answers_are_kept():
    assert _drop_unfinished_tail("Wash your hands. Check the equipment. Put on the") == \
        "Wash your hands. Check the equipment."
    assert _drop_unfinished_tail("Wash your hands. Check the equipment.") == "Wash your hands. Check the equipment."
    assert _drop_unfinished_tail("Steps:\n1. Wash your hands.\n2. Check") == "Steps:\n1. Wash your hands."
    assert _drop_unfinished_tail("Short") == "Short"


def test_generation_gets_a_larger_window_and_answer_length_than_before(monkeypatch):
    seen = {}

    def stream(prompt, predict, emit=None, **kwargs):
        seen.update(predict=predict, num_ctx=kwargs["num_ctx"])
        return "Wash your hands. Check the equipment."

    monkeypatch.setattr(chat_service.ollama, "stream", stream)

    monkeypatch.setattr(chat_service, "get_doc_context",
                        lambda *a: ("EXTRAITS :\n[a.pdf - page 1]\nx\n", [(0.8, "a.pdf - page 1")]))

    result = chat_service._docs("q", "en", [])

    assert seen["predict"] >= 400 and seen["num_ctx"] >= 6144  # avant : 200 et 4096
    assert result.text.startswith("Wash your hands. Check the equipment.")


def test_prompt_asks_to_combine_excerpts_and_not_to_deny_reworded_goals(monkeypatch):
    from app.domain import prompts
    prompt = prompts.render("docs", history="", context="EXTRAITS :\n", question="q", language="English",
                            research_guidance="")
    assert "Combine the relevant excerpts" in prompt
    assert "only when no excerpt addresses the question" in prompt


def test_new_settings_have_values_that_stop_truncation(monkeypatch):
    from app.core.config import get_settings
    for name in ("TOP_K", "MAX_CONTEXT_CHARS", "DOCS_NUM_CTX", "DOCS_MAX_TOKENS", "RAG_DOMAIN_TERMS"):
        monkeypatch.delenv(name, raising=False)
    get_settings.cache_clear()
    try:
        s = get_settings()
        assert (s.top_k, s.max_context_chars, s.docs_num_ctx, s.docs_max_tokens) == (5, 9000, 6144, 450)
        assert s.rag_domain_terms == ("MHM", "Ambovo", "QM")
    finally:
        get_settings.cache_clear()


def test_keyword_search_only_sends_plain_terms_to_the_database(monkeypatch):
    from app.infrastructure.rag import store
    executed = []

    class Result:
        def scalar(self): return "tbl"
        def __iter__(self): return iter([])

    class Conn:
        def __enter__(self): return self
        def __exit__(self, *a): return False
        def execute(self, statement, params=None):
            executed.append(params)
            return Result()

    monkeypatch.setattr(store.vectors, "engine", lambda: SimpleNamespace(connect=lambda: Conn()))
    monkeypatch.setattr(store, "text", lambda sql: sql)

    store.keyword_passages(["MHM", "x'; DROP TABLE y;--"], 3)

    assert any(p and "t0" in p and "t1" not in p for p in executed)  # le terme non alphanumérique est écarté


def test_title_pages_and_tables_of_contents_are_not_sent_to_the_llm(monkeypatch):
    """Diagnostic réel : « goals in pediatric services » ramenait le titre (p.1) et le sommaire de 2 500 caractères (p.3)."""
    toc = "5 Pediatric service – MHM\nContents\n" + "".join(f"5.{i} SECTION ........................ {i}\n" for i in range(12))
    goals = "Our goals in the pediatric Service:\n• Avoiding sickness and development delay\n• Providing high quality care"
    hits = [_hit(5, 0.645, goals), _hit(1, 0.583, "5 Pediatric\nservice"), _hit(3, 0.536, toc)]
    _use(monkeypatch, FakeRetriever(hits))

    context, sources = documents.get_doc_context("what are the goals in pediatric services", language="en")

    assert "Our goals in the pediatric Service" in context
    assert "Contents" not in context and "page 1]" not in context
    assert [label for _, label in sources] == ["qm.pdf - page 5"]


def test_exact_search_keeps_only_passages_close_to_the_best_semantic_match(monkeypatch):
    """Diagnostic réel : « who is MHM » ramenait aussi la page 48 (« MHM Mix », dosage) classée par nombre d'occurrences."""
    page5 = _hit(5, 0.0, "Who is MHM? MHM is an NGO that provides medical services to people in need.")
    page6 = _hit(6, 0.0, "MHM has 2 big and 4 small categories of pediatric medical care.")
    page48 = _hit(48, 0.0, "MHM Mix MHM Mix MHM Mix: required dosage of medicine, 76/40 = 1.91 ml.")
    vector = [_hit(5, 0.443, page5["content"]), _hit(6, 0.406, page6["content"]), _hit(48, 0.350, page48["content"])]
    retriever = FakeRetriever(vector, keywords=[page48, page6, page5])  # ordre « nombre d'occurrences »
    _use(monkeypatch, retriever)

    context, sources = documents.get_doc_context("who is MHM", language="en")

    assert [label.rsplit("page ", 1)[1] for _, label in sources] == ["5", "6"]
    assert "1.91 ml" not in context
    assert "Who is MHM? MHM is an NGO" in context
