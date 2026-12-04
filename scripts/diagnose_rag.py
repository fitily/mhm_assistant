"""Diagnostic du RAG sur la vraie base : que retrouve-t-on, qu'est-ce qui est gardé, que reçoit le LLM ?

    python scripts/diagnose_rag.py "who is MHM" "what are the goals in pediatric services"
    python scripts/diagnose_rag.py --page 5          # passages indexés de la page 5 (qualité de l'extraction / du découpage)

Pour chaque question : meilleurs passages vectoriels (score, page, début du texte), passages retrouvés par mots-clés,
décision (seuils), puis le contexte exact envoyé au LLM (taille en caractères et tokens estimés).
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))

from app.core.config import get_settings  # noqa: E402
from app.domain import router  # noqa: E402
from app.domain.retrieval import documents  # noqa: E402
from app.domain.retrieval.retriever import get_retriever  # noqa: E402
from app.infrastructure.rag import store  # noqa: E402


def show_page(page: int) -> None:
    from sqlalchemy import text

    from app.infrastructure.db import vectors

    with vectors.engine().connect() as conn:
        rows = conn.execute(text(
            f'SELECT id, metadata_->>\'file_name\', length(text), text FROM "{store.table_name()}" '
            f'WHERE metadata_->>\'page\' = :p ORDER BY id'), {"p": str(page)}).all()
    print(f"Page {page} : {len(rows)} passage(s)")
    for ident, file_name, size, content in rows:
        print(f"\n--- id {ident} · {file_name} · {size} caractères ---\n{content}")


def diagnose(question: str) -> None:
    s = get_settings()
    lang = router.detect_lang(question)
    print(f"\n=== {question!r} (langue {lang}) · TOP_K={s.top_k} MIN_BEST_SCORE={s.min_best_score} MIN_SCORE={s.min_score}")
    retriever = get_retriever()
    hits = retriever.search(question, 12)
    for hit in hits:
        mark = "✔" if hit["score"] >= s.min_score else "✘"
        print(f"  {mark} {hit['score']:.3f}  p.{hit['page']}  {hit['content'][:90]!r}")
    best = hits[0]["score"] if hits else 0.0
    print(f"  meilleur score {best:.3f} → {'passe' if best >= s.min_best_score else 'sous le seuil du meilleur passage'}")
    keyword = getattr(retriever, "keyword_search", None)
    terms = [t for t in s.rag_domain_terms if t.casefold() in question.casefold().split() or t.casefold() in question.casefold()]
    if keyword and terms:
        print(f"  mots-clés {terms} → pages {[h['page'] for h in keyword(terms, 3)]}")
    context, sources = documents.get_doc_context(question, [], lang)
    if not context:
        print("  → AUCUN contexte : la réponse sera « information absente des documents »")
        return
    print(f"  → contexte : {len(context)} caractères (≈ {len(context) // 4} tokens) ; sources : {[l for _, l in sources]}")
    print("  " + context.replace("\n", "\n  "))


if __name__ == "__main__":
    if len(sys.argv) >= 3 and sys.argv[1] == "--page":
        show_page(int(sys.argv[2]))
    elif len(sys.argv) >= 2:
        for q in sys.argv[1:]:
            diagnose(q)
    else:
        sys.exit(__doc__)
