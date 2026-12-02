"""Table vectorielle UNIQUE de LlamaIndex (PGVectorStore) pour tous les documents MHM."""
from __future__ import annotations

from functools import lru_cache

from sqlalchemy import text

from app.core.config import get_settings
from app.core.errors import ConfigurationError
from app.infrastructure.db import vectors


def table_name() -> str:
    """Nom réel de la table : LlamaIndex préfixe RAG_TABLE par « data_ » (voir docs/rag-llamaindex.md)."""
    return f"data_{get_settings().rag_table}"


@lru_cache(maxsize=1)
def get_vector_store():
    """PGVectorStore sur la base documentaire ; crée la table et l'extension pgvector si besoin."""
    from llama_index.vector_stores.postgres import PGVectorStore

    s = get_settings()
    url = s.vec_url
    if not url.password:
        raise ConfigurationError("VEC_PASSWORD est requis pour accéder à la base documentaire.")
    return PGVectorStore.from_params(
        database=url.database, host=url.host, port=str(url.port), user=url.username, password=url.password,
        table_name=s.rag_table, embed_dim=s.rag_embed_dim)


def ingested_files() -> set[str]:
    """Noms des PDF déjà indexés (vide si la table n'existe pas encore)."""
    table = table_name()
    with vectors.engine().connect() as conn:
        if conn.execute(text("SELECT to_regclass(:t)"), {"t": table}).scalar() is None:
            return set()
        rows = conn.execute(text(f'SELECT DISTINCT metadata_->>\'file_name\' FROM "{table}"'))
        return {r[0] for r in rows if r[0]}


def reset_store() -> None:
    """Supprime la table des documents (elle est recréée à la prochaine utilisation)."""
    with vectors.engine().begin() as conn:
        conn.execute(text(f'DROP TABLE IF EXISTS "{table_name()}"'))
    get_vector_store.cache_clear()
