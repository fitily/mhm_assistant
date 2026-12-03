from app.services import document_answers

CONTEXT = "EXTRAITS :\n[qc.pdf - page 84]\nAza mahandro sakafo iray efitra amin'ny zanakao.\n---\n"
SOURCES = [(0.6, "qc.pdf - page 84")]
QUESTION = "Inona no tokony hataon'ny ray aman-dreny rehefa teraka tsy tonga volana ny zaza?"


def _run(monkeypatch, reply):
    calls = {"translate": 0}

    def complete(*args, **kwargs):
        calls["translate"] += 1
        return "traduction inattendue"

    monkeypatch.setattr(document_answers.ollama, "stream", lambda prompt, **kwargs: reply)
    monkeypatch.setattr(document_answers.ollama, "complete", complete)
    result = document_answers._docs(QUESTION, "mg", [], context_loader=lambda *args: (CONTEXT, SOURCES))
    return result, calls


def test_malagasy_answer_is_returned_as_is_with_its_sources(monkeypatch):
    reply = "Tokony hovonjena any amin'ny sampana ho an'ny zaza vao teraka ny zaza."

    result, calls = _run(monkeypatch, reply)

    assert result.text.startswith(reply)
    assert "Loharano: qc.pdf - page 84" in result.text
    assert calls["translate"] == 0
    assert result.audit_stage != "response_language"


def test_malagasy_answer_in_another_language_is_never_machine_translated(monkeypatch):
    result, calls = _run(monkeypatch, "The baby should be kept warm and taken to the hospital.")

    assert calls["translate"] == 0
    assert result.audit_stage == "response_language"
    assert result.text.startswith(document_answers.DOCS_LANGUAGE_FALLBACK)
    assert "Aza mahandro sakafo iray efitra" in result.text  # extrait malagasy du document
    assert "qc.pdf - page 84" in result.text
