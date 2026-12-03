from pathlib import Path

from app.infrastructure.rag import evaluation as ev

POSITIVE = ev.Case("q", pages=(5, 6), lang="en")
NEGATIVE = ev.Case("hors sujet", pages=())


def _hit(page, score, file_name="qc.pdf"):
    return {"file_name": file_name, "page": page, "score": score}


def test_rank_and_scores_of_the_expected_page():
    outcome = ev.evaluate_case(POSITIVE, [_hit(1, 0.7), _hit(6, 0.62), _hit(5, 0.6)])

    assert (outcome.rank, outcome.expected_score, outcome.top_score) == (2, 0.62, 0.7)


def test_expected_page_not_retrieved():
    outcome = ev.evaluate_case(POSITIVE, [_hit(1, 0.7), _hit(2, 0.5)])

    assert (outcome.rank, outcome.expected_score, outcome.top_score) == (None, None, 0.7)


def test_expected_file_is_checked_when_given():
    case = ev.Case("q", pages=(5,), file="qc.pdf")

    assert ev.evaluate_case(case, [_hit(5, 0.9, "other.pdf")]).rank is None
    assert ev.evaluate_case(case, [_hit(5, 0.9)]).rank == 1


def test_negative_case_only_reports_its_best_score_and_empty_results_are_safe():
    assert ev.evaluate_case(NEGATIVE, [_hit(1, 0.41), _hit(2, 0.3)]).top_score == 0.41
    assert ev.evaluate_case(NEGATIVE, []).top_score == 0.0
    assert ev.evaluate_case(POSITIVE, []).rank is None


def test_summary_gives_a_threshold_between_negatives_and_found_pages():
    outcomes = [
        ev.evaluate_case(POSITIVE, [_hit(5, 0.58)]),
        ev.evaluate_case(ev.Case("q2", pages=(9,)), [_hit(1, 0.7), _hit(2, 0.6), _hit(3, 0.5), _hit(9, 0.50)]),
        ev.evaluate_case(ev.Case("q3", pages=(7,)), [_hit(1, 0.7)]),  # non retrouvée
        ev.evaluate_case(NEGATIVE, [_hit(1, 0.40)]),
    ]

    summary = ev.summarize(outcomes)

    assert (summary.positives, summary.found, summary.hit_at_top, summary.negatives) == (3, 2, 1, 1)
    assert (summary.highest_negative, summary.lowest_expected) == (0.40, 0.50)
    # MIN_BEST_SCORE : au-dessus du meilleur score hors document, sous le meilleur passage de chaque question retrouvée
    assert (summary.threshold_low, summary.threshold_high) == (0.40, 0.58)
    assert summary.suggested == 0.49


def test_summary_has_no_suggestion_when_scores_overlap():
    outcomes = [ev.evaluate_case(POSITIVE, [_hit(5, 0.5)]), ev.evaluate_case(NEGATIVE, [_hit(1, 0.55)])]

    assert ev.summarize(outcomes).suggested is None


def test_the_shipped_question_file_is_valid():
    path = Path(__file__).resolve().parents[1] / "gold" / "rag_retrieval.yaml"

    cases = ev.load_cases(path)

    assert any(c.lang == "mg" and c.pages == (83, 84, 85) for c in cases)
    assert any(c.negative for c in cases) and any(not c.negative for c in cases)
