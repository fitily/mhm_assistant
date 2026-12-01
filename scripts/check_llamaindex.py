"""Vérifie que LlamaIndex est prêt : paquets, embeddings Ollama, base pgvector, table de test.

    python scripts/check_llamaindex.py

Le script crée une table TEMPORAIRE « llamaindex_compat_check », y range deux passages, les retrouve par
similarité, affiche le nom RÉEL des tables créées par LlamaIndex (préfixe compris), puis la supprime.
Il ne touche pas aux autres tables. Aucun secret n'est affiché.
"""
from __future__ import annotations

import sys
from importlib import metadata
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))

from sqlalchemy import text  # noqa: E402

from app.core.config import get_settings  # noqa: E402
from app.core.errors import ConfigurationError  # noqa: E402
from app.infrastructure.db import vectors  # noqa: E402
from app.infrastructure.rag.llamaindex_setup import configure_llamaindex  # noqa: E402

CHECK_TABLE = "llamaindex_compat_check"
PACKAGES = ("llama-index-core", "llama-index-embeddings-ollama", "llama-index-vector-stores-postgres",
            "pgvector", "asyncpg", "psycopg2-binary", "SQLAlchemy", "pypdf")


def step_packages() -> bool:
    ok = True
    for name in PACKAGES:
        try:
            print(f"  OK     {name:<38} {metadata.version(name)}")
        except metadata.PackageNotFoundError:
            ok = False
            print(f"  ABSENT {name:<38} -> pip install -r backend/requirements.txt")
    return ok


def step_embeddings() -> list[float] | None:
    from llama_index.core import Settings

    s = get_settings()
    configure_llamaindex()
    vector = Settings.embed_model.get_text_embedding("test de dimension")
    status = "OK    " if len(vector) == s.rag_embed_dim else "ÉCHEC "
    print(f"  {status} {s.embed_model} renvoie {len(vector)} dimensions (RAG_EMBED_DIM={s.rag_embed_dim})")
    return vector if len(vector) == s.rag_embed_dim else None


def step_database() -> None:
    with vectors.engine().connect() as conn:
        version = conn.execute(text("SELECT extversion FROM pg_extension WHERE extname = 'vector'")).scalar()
        print(f"  {'OK    ' if version else 'ÉCHEC '} extension pgvector : {version or 'non installée'}")
        tables = [r[0] for r in conn.execute(text(
            "SELECT table_name FROM information_schema.tables WHERE table_schema = 'public' ORDER BY 1"))]
    print(f"  Tables existantes dans la base vectorielle : {', '.join(tables) or '(aucune)'}")


def step_vector_store(vector: list[float]) -> bool:
    from llama_index.core.schema import TextNode
    from llama_index.core.vector_stores.types import VectorStoreQuery
    from llama_index.vector_stores.postgres import PGVectorStore

    s = get_settings()
    url = s.vec_url
    store = PGVectorStore.from_params(
        database=url.database, host=url.host, port=str(url.port), user=url.username, password=url.password,
        table_name=CHECK_TABLE, embed_dim=s.rag_embed_dim)
    try:
        store.add([
            TextNode(text="Passage de test A", embedding=vector, metadata={"file_name": "test.pdf", "page": 1}),
            TextNode(text="Passage de test B", embedding=vector, metadata={"file_name": "test.pdf", "page": 2}),
        ])
        result = store.query(VectorStoreQuery(query_embedding=vector, similarity_top_k=2))
        found = len(result.nodes or [])
        print(f"  {'OK    ' if found == 2 else 'ÉCHEC '} 2 passages écrits puis retrouvés par similarité : {found}/2")
        if result.nodes:
            print(f"         métadonnées relues : {result.nodes[0].metadata}")
        return found == 2
    finally:
        with vectors.engine().begin() as conn:
            created = [r[0] for r in conn.execute(text(
                "SELECT table_name FROM information_schema.tables WHERE table_name LIKE :p"),
                {"p": f"%{CHECK_TABLE}%"})]
            print(f"  Table(s) réellement créée(s) par LlamaIndex pour « {CHECK_TABLE} » : {', '.join(created)}")
            for name in created:
                conn.execute(text(f'DROP TABLE IF EXISTS "{name}"'))
        print("  Table(s) de test supprimée(s).")


def main() -> int:
    try:
        print("1. Paquets")
        if not step_packages():
            return 1
        print("2. Embeddings (Ollama)")
        vector = step_embeddings()
        if vector is None:
            return 1
        print("3. Base vectorielle")
        step_database()
        print("4. Stockage LlamaIndex (pgvector)")
        return 0 if step_vector_store(vector) else 1
    except ConfigurationError as exc:
        print(f"Configuration : {exc}")
        return 2


if __name__ == "__main__":
    sys.exit(main())
