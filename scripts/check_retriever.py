"""Compare le retriever LlamaIndex et l'ancienne requête SQL sur la table data_documents_kb.

    python scripts/check_retriever.py "votre question" ["autre question" ...]

Affiche aussi la décision du chatbot (MIN_BEST_SCORE puis MIN_SCORE). Vérifie que les scores (similarité cosinus) sont sur la même échelle que MIN_SCORE (0,55) : pour chaque question,
le score LlamaIndex du meilleur passage doit être égal à 1 - (embedding <=> requête) calculé directement en SQL.
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))

from sqlalchemy import text  # noqa: E402

from app.core.config import get_settings  # noqa: E402
from app.infrastructure.db import vectors  # noqa: E402
from app.infrastructure.llm import ollama  # noqa: E402
from app.infrastructure.rag import store  # noqa: E402
from app.infrastructure.rag.llamaindex_retriever import LlamaIndexRetriever  # noqa: E402


def sql_top(vector: list[float], k: int) -> list[tuple[float, str, int]]:
    literal = "[" + ",".join(f"{x:.6f}" for x in vector) + "]"
    sql = (f'SELECT 1 - (embedding <=> CAST(:v AS vector)) AS score, metadata_->>\'file_name\', '
           f'(metadata_->>\'page\')::int FROM "{store.table_name()}" '
           "ORDER BY embedding <=> CAST(:v AS vector) LIMIT :k")
    with vectors.engine().connect() as conn:
        return [(float(r[0]), r[1], r[2]) for r in conn.execute(text(sql), {"v": literal, "k": k})]


def main(questions: list[str]) -> int:
    settings = get_settings()
    threshold, best_threshold = settings.min_score, settings.min_best_score
    retriever, ok = LlamaIndexRetriever(), True
    for question in questions:
        hits = retriever.search(question, 5)
        reference = sql_top(ollama.embed([question])[0], 5)
        best = hits[0]["score"] if hits else 0.0
        decision = ("le chatbot répond avec les passages ≥ MIN_SCORE" if best >= best_threshold
                    else "le chatbot répond « information absente du document »")
        print(f"\n« {question} »  (MIN_BEST_SCORE = {best_threshold}, MIN_SCORE = {threshold})")
        print(f"  Meilleur passage {best:.3f} → {decision}")
        for rank, hit in enumerate(hits):
            sql_score = reference[rank][0] if rank < len(reference) else float("nan")
            print(f"  {hit['score']:.4f} (SQL {sql_score:.4f})  {hit['file_name']} - page {hit['page']}  "
                  f"{'≥ seuil' if hit['score'] >= threshold else '< seuil'} | {hit['content'][:70]!r}")
        if hits and reference and abs(hits[0]["score"] - reference[0][0]) > 1e-3:
            ok = False
            print("  ÉCART : le score LlamaIndex diffère du cosinus SQL.")
    print("\n" + ("OK : mêmes scores que le cosinus SQL." if ok else "ÉCHEC : échelle de scores différente."))
    return 0 if ok else 1


if __name__ == "__main__":
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    sys.exit(main(sys.argv[1:]))
