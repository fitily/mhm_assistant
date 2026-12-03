"""Mesure la qualité de la recherche documentaire LlamaIndex sur un jeu de questions.

    python scripts/eval_retrieval.py [backend/tests/gold/rag_retrieval.yaml]

Pour chaque question : rang et score du passage attendu, meilleur score obtenu. À la fin : hit@3 et plage de valeurs
de MIN_BEST_SCORE (seuil du meilleur passage) qui garde les bons passages tout en rejetant les questions hors document.
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from app.core.config import get_settings  # noqa: E402
from app.infrastructure.rag.evaluation import TOP_RANK, evaluate_case, load_cases, summarize  # noqa: E402
from app.infrastructure.rag.llamaindex_retriever import LlamaIndexRetriever  # noqa: E402

DEFAULT_FILE = ROOT / "backend" / "tests" / "gold" / "rag_retrieval.yaml"


def main(path: Path) -> int:
    settings = get_settings()
    threshold, best_threshold = settings.min_score, settings.min_best_score
    retriever = LlamaIndexRetriever()
    outcomes = []
    for case in load_cases(path):
        hits = retriever.search(case.question, 8)
        outcome = evaluate_case(case, hits)
        outcomes.append(outcome)
        label = f"[{case.lang or '?'}] {case.question[:70]}"
        if case.negative:
            verdict = "OK (rejetée)" if outcome.top_score < best_threshold else "REJET MANQUÉ"
            print(f"  hors document   meilleur {outcome.top_score:.3f}  {verdict}  {label}")
        elif outcome.rank is None:
            print(f"  NON RETROUVÉE   meilleur {outcome.top_score:.3f}  pages attendues {list(case.pages)}  {label}")
        else:
            kept = ("retenue" if outcome.top_score >= best_threshold and outcome.expected_score >= threshold
                    else "PERDUE (sous le seuil)")
            print(f"  rang {outcome.rank}  attendu {outcome.expected_score:.3f} {kept}  "
                  f"meilleur {outcome.top_score:.3f}  {label}")
    summary = summarize(outcomes)
    print(f"\nQuestions avec réponse : {summary.positives} | retrouvées : {summary.found} | "
          f"hit@{TOP_RANK} : {summary.hit_at_top}")
    if summary.negatives:
        print(f"Hors document : {summary.negatives} | meilleur score obtenu : {summary.highest_negative:.3f}")
    print(f"MIN_BEST_SCORE actuel : {best_threshold} | MIN_SCORE actuel : {threshold}")
    if summary.suggested is not None:
        print(f"Plage utile : > {summary.threshold_low:.3f} et ≤ {summary.threshold_high:.3f}  →  "
              f"MIN_BEST_SCORE conseillé ≈ {summary.suggested}")
    elif summary.threshold_low is not None and summary.threshold_high is not None:
        print("Aucun seuil ne sépare à la fois les bons passages et les questions hors document : "
              "le seuil seul ne suffit pas (voir les cas ci-dessus).")
    return 0 if summary.found == summary.positives else 1


if __name__ == "__main__":
    sys.exit(main(Path(sys.argv[1]) if len(sys.argv) > 1 else DEFAULT_FILE))
