"""Regression tests for grounded document responses."""

from app.services import chat_service


def test_docs_prompt_enforces_detected_language(monkeypatch):
    seen = []
    monkeypatch.setattr(
        chat_service,
        "get_doc_context",
        lambda *args: ("EXTRAITS : contexte", [(0.8, "guide.pdf - page 1")]),
    )

    def stream(prompt, *args, **kwargs):
        seen.append(prompt)
        return "The excerpt says this."

    monkeypatch.setattr(chat_service.ollama, "stream", stream)
    result = chat_service._docs(
        "What is in the document?",
        "en",
        [("Bonjour", "Je peux vous aider.")],
    )

    assert result.mode == "DOCS"
    assert "Answer only in English" in seen[0]
    assert "complete but concise answer" in seen[0]
    assert "Bonjour" in seen[0]


def test_short_document_answer_is_not_rejected(monkeypatch):
    monkeypatch.setattr(
        chat_service,
        "get_doc_context",
        lambda *args: (
            "EXTRAITS : HIV stands for Human Immunodeficiency Virus.",
            [(0.7, "guide.pdf - page 2")],
        ),
    )
    monkeypatch.setattr(
        chat_service.ollama,
        "stream",
        lambda *args, **kwargs: "HIV means Human Immunodeficiency Virus.",
    )

    result = chat_service._docs("What does HIV stand for?", "en", [])

    assert result.text.startswith("HIV means Human Immunodeficiency Virus.")
    assert "guide.pdf - page 2" in result.text


def test_docs_streams_with_wait_message_and_complete_answer_settings(monkeypatch):
    monkeypatch.setattr(
        chat_service,
        "get_doc_context",
        lambda *args: ("EXTRAITS : contexte", [(0.8, "guide.pdf - page 1")]),
    )
    calls = []
    events = []

    def stream(prompt, **kwargs):
        calls.append(kwargs)
        kwargs["emit"]("Réponse ")
        kwargs["emit"]("documentée.")
        return "Réponse documentée."

    monkeypatch.setattr(chat_service.ollama, "stream", stream)
    result = chat_service._docs(
        "question",
        "fr",
        [],
        on_docs_wait=lambda: events.append("wait"),
        on_docs_token=events.append,
    )

    assert events == ["wait", "Réponse documentée."]
    assert calls[0]["predict"] >= 400  # avant : 200, qui coupait les listes d'étapes
    assert calls[0]["num_ctx"] >= 6144  # avant : 4096
    assert calls[0]["stage"] == "génération DOCS"
    assert result.text.startswith("Réponse documentée.")






def test_document_answer_is_translated_to_question_language(monkeypatch):
    calls = []
    monkeypatch.setattr(
        chat_service,
        "get_doc_context",
        lambda *args: ("EXTRAITS : contexte", [(0.8, "guide.pdf - page 1")]),
    )

    def complete(prompt, *args, **kwargs):
        calls.append(prompt)
        return "Yes, the excerpts discuss HIV."

    monkeypatch.setattr(
        chat_service.ollama,
        "stream",
        lambda *args, **kwargs: "Oui, les extraits parlent du VIH.",
    )
    monkeypatch.setattr(chat_service.ollama, "complete", complete)

    result = chat_service._docs("Do you know about HIV?", "en", [("Bonjour", "Merci.")])

    assert result.text.startswith("Yes, the excerpts discuss HIV.")
    assert len(calls) == 1
    assert "English" in calls[0]
    assert "EXTRAITS : contexte" not in calls[0]
    assert result.text.count("Sources:") == 1


def test_document_stream_does_not_emit_tokens_in_the_wrong_language(monkeypatch):
    monkeypatch.setattr(
        chat_service,
        "get_doc_context",
        lambda *args: (
            "EXTRAITS : The excerpt says this.",
            [(0.8, "guide.pdf - page 1")],
        ),
    )
    emitted = []
    completions = iter(["Yes, the excerpt discusses HIV."])
    monkeypatch.setattr(
        chat_service.ollama,
        "complete",
        lambda *args, **kwargs: next(completions),
    )
    monkeypatch.setattr(
        chat_service.ollama,
        "stream",
        lambda *args, **kwargs: (
            kwargs["emit"]("Oui, l'extrait parle du VIH.")
            or "Oui, l'extrait parle du VIH."
        ),
    )

    result = chat_service._docs(
        "What does this document say?",
        "en",
        [],
        on_docs_token=emitted.append,
    )

    assert "Yes, the excerpt discusses HIV." in result.text
    assert "".join(emitted) == "Yes, the excerpt discusses HIV."
    assert "Oui" not in "".join(emitted)


def test_document_generation_error_still_shows_retrieved_sources(monkeypatch):
    monkeypatch.setattr(
        chat_service,
        "get_doc_context",
        lambda *args: (
            "EXTRAITS :\n[guide.pdf - page 1]\nExtrait utile du document.\n",
            [(0.8, "guide.pdf - page 1")],
        ),
    )

    def fail(*args, **kwargs):
        raise RuntimeError("local model unavailable")

    monkeypatch.setattr(chat_service.ollama, "stream", fail)
    result = chat_service._docs("What is in this document?", "en", [])

    assert "not available" in result.text
    assert "Sources:" not in result.text
    assert "guide.pdf - page 1" in result.text
    assert "Extrait utile du document." in result.text
    assert result.sources == ()


def test_document_generation_timeout_uses_timeout_message_and_excerpts(monkeypatch):
    monkeypatch.setattr(
        chat_service,
        "get_doc_context",
        lambda *args: (
            "EXTRAITS :\n[guide.pdf - page 1]\n"
            "[RAG section=results type=table table=2]\n"
            "HIV stands for Human Immunodeficiency Virus.\n",
            [(0.8, "guide.pdf - page 1")],
        ),
    )

    def timeout(*args, **kwargs):
        raise chat_service.httpx.ReadTimeout("late response")

    monkeypatch.setattr(chat_service.ollama, "stream", timeout)
    result = chat_service._docs("What is HIV?", "en", [])

    assert result.text.startswith("The AI request timed out.")
    assert "Human Immunodeficiency Virus" in result.text
    assert "Sources:" not in result.text
    assert "[RAG section=" not in result.text
    assert result.sources == ()
