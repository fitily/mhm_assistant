import pytest

from app.core.config import get_settings
from app.domain import router
from app.infrastructure.llm import ollama
from app.services.chat_service import answer


@pytest.fixture(scope="module", autouse=True)
def local_document_services():
    if not get_settings().vec_url.password or not ollama.is_up():
        pytest.skip("Les services locaux Ollama et PostgreSQL vectoriel sont requis.")


# Le corpus indexé ne contient plus que le manuel Quality Metrics (QM) : on vérifie qu'une question QM est répondue
# avec ses sources, et qu'une question médicale hors QM est refusée clairement, sans source.
@pytest.mark.parametrize("question", [
    "What is a pediatric service?",
    "Qu'est-ce qu'un service de pédiatrie ?",
])
def test_real_document_answers_include_sources(question):
    history = [("Bonjour", "Bonjour, comment puis-je vous aider.")]
    result = answer(question, forced="DOCS", history=history, user="integration")

    assert result.mode == "DOCS"
    assert router.has_useful_content(result.text)
    assert result.sources
    assert all("page" in label for _, label in result.sources)


@pytest.mark.parametrize("question", [
    "what does HIV stand for",
    "What is the treatment of malaria in adults?",
])
def test_medical_questions_outside_qm_documents_are_declined(question):
    result = answer(question, forced="DOCS", history=[], user="integration")

    assert result.mode == "DOCS"
    assert not result.sources
    assert "Quality Metrics (QM)" in result.text
