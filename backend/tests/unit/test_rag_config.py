"""Préparation de LlamaIndex : réglages et configuration (sans installer LlamaIndex : modules factices)."""
import sys
import types

import pytest

from app.core.config import get_settings
from app.infrastructure.rag import llamaindex_setup


@pytest.fixture(autouse=True)
def fresh_settings():
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


def test_rag_settings_defaults(monkeypatch):
    monkeypatch.delenv("RAG_TABLE", raising=False)
    monkeypatch.delenv("RAG_EMBED_DIM", raising=False)
    s = get_settings()
    assert (s.rag_table, s.rag_embed_dim) == ("documents_kb", 1024)


def test_rag_settings_can_be_overridden(monkeypatch):
    monkeypatch.setenv("RAG_TABLE", "guidelines")
    monkeypatch.setenv("RAG_EMBED_DIM", "768")
    s = get_settings()
    assert (s.rag_table, s.rag_embed_dim) == ("guidelines", 768)


class FakeOllamaEmbedding:
    def __init__(self, **kwargs):
        self.kwargs = kwargs


def _fake_llamaindex(monkeypatch):
    core = types.ModuleType("llama_index.core")
    core.Settings = types.SimpleNamespace(embed_model="openai-par-defaut", llm="openai-par-defaut")
    ollama_module = types.ModuleType("llama_index.embeddings.ollama")
    ollama_module.OllamaEmbedding = FakeOllamaEmbedding
    for name, module in {"llama_index": types.ModuleType("llama_index"), "llama_index.core": core,
                         "llama_index.embeddings": types.ModuleType("llama_index.embeddings"),
                         "llama_index.embeddings.ollama": ollama_module}.items():
        monkeypatch.setitem(sys.modules, name, module)
    return core.Settings


def test_llamaindex_uses_local_ollama_and_no_llm(monkeypatch):
    monkeypatch.setenv("OLLAMA_HOST", "http://ollama.local:11434")
    monkeypatch.setenv("EMBED_MODEL", "bge-m3")
    settings = _fake_llamaindex(monkeypatch)

    llamaindex_setup.configure_llamaindex()

    assert settings.llm is None  # plus de modèle de langage OpenAI par défaut
    assert settings.embed_model.kwargs["model_name"] == "bge-m3"
    assert settings.embed_model.kwargs["base_url"] == "http://ollama.local:11434"
    assert settings.embed_model.kwargs["client_kwargs"]["timeout"] == llamaindex_setup.EMBED_TIMEOUT_SECONDS


def test_configure_is_idempotent(monkeypatch):
    settings = _fake_llamaindex(monkeypatch)
    llamaindex_setup.configure_llamaindex()
    first = settings.embed_model
    llamaindex_setup.configure_llamaindex()
    assert settings.embed_model is not None and settings.llm is None and first is not None
