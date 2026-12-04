"""Récupération avec LlamaIndex : la question est vectorisée (Ollama bge-m3) puis cherchée dans PGVectorStore.

Même contrat que `PgVectorRetriever` : une liste de {file_name, page, content, score}, score = similarité cosinus.
"""
from __future__ import annotations

from app.infrastructure.rag import store
from app.infrastructure.rag.llamaindex_setup import configure_llamaindex


def to_hit(result) -> dict:
    """NodeWithScore LlamaIndex → passage au format attendu par le classement et les citations."""
    metadata = result.node.metadata or {}
    return {
        "file_name": metadata.get("file_name") or "?",
        "page": metadata.get("page"),
        "content": result.node.get_content(),
        "score": float(result.score) if result.score is not None else 0.0,
    }


class LlamaIndexRetriever:
    def __init__(self, index=None):
        self._index = index

    def _get_index(self):
        if self._index is None:
            from llama_index.core import Settings, VectorStoreIndex

            configure_llamaindex()
            self._index = VectorStoreIndex.from_vector_store(
                store.get_vector_store(), embed_model=Settings.embed_model)
        return self._index

    def page_chunks(self, file_name: str, page: int) -> list[str]:
        """Passages d'une page, dans l'ordre du document (complète un passage trouvé par la recherche)."""
        return store.page_texts(file_name, page)

    def keyword_search(self, terms: list[str], k: int) -> list[dict]:
        """Recherche exacte de termes du corpus (ex. « MHM ») ; renfort de la recherche vectorielle."""
        return store.keyword_passages(terms, k)

    def search(self, query: str, k: int, stage: str = "embedding") -> list[dict]:
        results = self._get_index().as_retriever(similarity_top_k=k).retrieve(query)
        return sorted((to_hit(r) for r in results), key=lambda hit: hit["score"], reverse=True)
