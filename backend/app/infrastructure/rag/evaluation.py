"""Évaluation de la recherche documentaire : la bonne page remonte-t-elle, et avec quel score ?

Fonctions pures (sans base ni Ollama) : le script `scripts/eval_retrieval.py` les alimente avec le vrai retriever.
Un cas « positif » liste les pages attendues ; un cas « négatif » (pages vides) est une question hors document :
aucun passage ne devrait dépasser le seuil.
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import yaml

TOP_RANK = 3  # « hit@3 » : une page attendue dans les 3 premiers passages


@dataclass(frozen=True)
class Case:
    question: str
    pages: tuple[int, ...]
    lang: str = ""
    file: str = ""

    @property
    def negative(self) -> bool:
        return not self.pages


@dataclass(frozen=True)
class Outcome:
    case: Case
    rank: int | None  # rang (à partir de 1) du premier passage attendu ; None s'il n'est pas retrouvé
    expected_score: float | None  # meilleur score d'un passage attendu
    top_score: float  # meilleur score toutes pages confondues


def load_cases(path: Path) -> list[Case]:
    cases = []
    for item in yaml.safe_load(path.read_text(encoding="utf-8")) or []:
        cases.append(Case(
            question=str(item["question"]).strip(),
            pages=tuple(int(p) for p in item.get("pages") or ()),
            lang=str(item.get("lang") or ""),
            file=str(item.get("file") or ""),
        ))
    return cases


def evaluate_case(case: Case, hits: list[dict]) -> Outcome:
    """`hits` : passages triés par score décroissant, au format {file_name, page, score}."""
    top = max((h["score"] for h in hits), default=0.0)
    if case.negative:
        return Outcome(case, None, None, top)
    expected = [
        (rank, h["score"]) for rank, h in enumerate(hits, 1)
        if h["page"] in case.pages and (not case.file or h["file_name"] == case.file)
    ]
    if not expected:
        return Outcome(case, None, None, top)
    return Outcome(case, expected[0][0], max(score for _, score in expected), top)


@dataclass(frozen=True)
class Summary:
    positives: int
    found: int
    hit_at_top: int
    negatives: int
    highest_negative: float | None  # meilleur score d'une question hors document
    lowest_expected: float | None  # plus faible meilleur score d'un passage attendu retrouvé
    threshold_low: float | None  # MIN_BEST_SCORE doit être au-dessus (rejette les questions hors document)
    threshold_high: float | None  # ...et au plus à (le meilleur passage de chaque question retrouvée doit passer)

    @property
    def suggested(self) -> float | None:
        if self.threshold_low is None or self.threshold_high is None or self.threshold_low >= self.threshold_high:
            return None
        return round((self.threshold_low + self.threshold_high) / 2, 2)


def summarize(outcomes: list[Outcome]) -> Summary:
    positives = [o for o in outcomes if not o.case.negative]
    negatives = [o for o in outcomes if o.case.negative]
    found = [o for o in positives if o.expected_score is not None]
    expected_scores = [o.expected_score for o in found]
    highest_negative = max((o.top_score for o in negatives), default=None)
    lowest_expected = min(expected_scores, default=None)
    return Summary(
        positives=len(positives),
        found=len(expected_scores),
        hit_at_top=sum(1 for o in positives if o.rank is not None and o.rank <= TOP_RANK),
        negatives=len(negatives),
        highest_negative=highest_negative,
        lowest_expected=lowest_expected,
        threshold_low=highest_negative,
        threshold_high=min((o.top_score for o in found), default=None),
    )
