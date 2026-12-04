"""Interface de récupération des passages documentaires.

`get_doc_context` ne dépend que de cette interface : l'implémentation (pgvector « maison » aujourd'hui,
LlamaIndex ensuite) se remplace sans toucher au classement, aux prompts ni aux garde-fous.
"""
from __future__ import annotations

from functools import lru_cache
from typing import Protocol



class DocumentRetriever(Protocol):
    def search(self, query: str, k: int, stage: str = "embedding") -> list[dict]:
        """Retourne au plus k passages triés par pertinence décroissante.

        Chaque passage est un dict {file_name, page, content, score}, score = similarité cosinus (0..1).
        `stage` ne sert qu'au libellé des traces de débogage.
        """
        ...


@lru_cache(maxsize=1)
def get_retriever() -> DocumentRetriever:
    """Retriever LlamaIndex (PGVectorStore, table data_documents_kb)."""
    from app.infrastructure.rag.llamaindex_retriever import LlamaIndexRetriever
    return LlamaIndexRetriever()
