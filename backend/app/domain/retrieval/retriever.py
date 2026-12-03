"""Interface de récupération des passages documentaires.

`get_doc_context` ne dépend que de cette interface : l'implémentation (pgvector « maison » aujourd'hui,
LlamaIndex ensuite) se remplace sans toucher au classement, aux prompts ni aux garde-fous.
"""
from __future__ import annotations

from functools import lru_cache
from typing import Protocol

from app.core.config import get_settings


class DocumentRetriever(Protocol):
    def search(self, query: str, k: int, stage: str = "embedding") -> list[dict]:
        """Retourne au plus k passages triés par pertinence décroissante.

        Chaque passage est un dict {file_name, page, content, score}, score = similarité cosinus (0..1).
        `stage` ne sert qu'au libellé des traces de débogage.
        """
        ...


@lru_cache(maxsize=1)
def get_retriever() -> DocumentRetriever:
    """LlamaIndex par défaut (table data_documents_kb) ; RAG_BACKEND=pgvector réactive l'ancien moteur (table documents_kb)."""
    if get_settings().rag_backend == "pgvector":
        from app.infrastructure.rag.pgvector_retriever import PgVectorRetriever
        return PgVectorRetriever()
    from app.infrastructure.rag.llamaindex_retriever import LlamaIndexRetriever
    return LlamaIndexRetriever()
