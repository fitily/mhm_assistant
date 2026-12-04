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


def page_texts(file_name: str, page: int) -> list[str]:
    """Tous les passages indexés d'une page, dans l'ordre du document (l'id suit l'ordre d'insertion)."""
    table = table_name()
    with vectors.engine().connect() as conn:
        if conn.execute(text("SELECT to_regclass(:t)"), {"t": table}).scalar() is None:
            return []
        rows = conn.execute(
            text(f'SELECT text FROM "{table}" WHERE metadata_->>\'file_name\' = :f '
                 f'AND metadata_->>\'page\' = :p ORDER BY id'),
            {"f": file_name, "p": str(page)})
        return [r[0] for r in rows]


def keyword_passages(terms: list[str], limit: int) -> list[dict]:
    """Passages contenant l'un des termes (mot entier, sans tenir compte de la casse), les plus fournis d'abord."""
    terms = [t for t in terms if t and all(c.isalnum() for c in t)]
    table = table_name()
    if not terms:
        return []
    params = {f"t{i}": rf"\m{t}\M" for i, t in enumerate(terms)}
    match = " OR ".join(f"text ~* :t{i}" for i in range(len(terms)))
    count = " + ".join(
        f"(length(text) - length(regexp_replace(text, :t{i}, '', 'gi')))" for i in range(len(terms)))
    with vectors.engine().connect() as conn:
        if conn.execute(text("SELECT to_regclass(:t)"), {"t": table}).scalar() is None:
            return []
        rows = conn.execute(
            text(f'SELECT text, metadata_ FROM "{table}" WHERE {match} ORDER BY ({count}) DESC, id LIMIT :k'),
            {**params, "k": limit})
        return [{"file_name": (m or {}).get("file_name") or "?", "page": (m or {}).get("page"),
                 "content": t, "score": 0.0} for t, m in rows]
