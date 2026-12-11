"""Exemples de requêtes réservés au prompt text-to-SQL."""
from __future__ import annotations

import datetime as dt
import json
import re

from app.core.dictionary import approved_views
from app.domain.sql.validator import validate_sql
from app.infrastructure.db import analytics as db

EXAMPLES = (
    ("Combien de consultations obstétricales chez MHM ?",
     "SELECT COUNT(*) AS total_obstetrical_consultations FROM analytics.fact_obstetricals", {}),
    ("Combien de consultations dentaires chez MHM ?",
     "SELECT COUNT(*) AS total_consultation_dentaire FROM analytics.fact_dentists", {}),
    ("How many dental consultations have been conducted at MHM?",
     "SELECT COUNT(*) AS total_dental_consultations FROM analytics.fact_dentists", {}),
    ("Combien de consultations pédiatriques en 2026 ?",
     "SELECT COUNT(*) AS pediatric_consultations FROM analytics.fact_pediatrics "
     "WHERE created_at >= :start AND created_at < :end",
     {"start": "2026-01-01", "end": "2027-01-01"}),
    ("How many female generalist consultations were recorded in January 2026?",
     "SELECT COUNT(*) AS female_generalist_consultations FROM analytics.fact_generalists "
     "WHERE gender = :gender AND created_at >= :start AND created_at < :end",
     {"gender": "F", "start": "2026-01-01", "end": "2026-02-01"}),
)


def prompt_examples() -> str:
    return "\n\n".join(
        f"Question : {question}\nJSON : {json.dumps({'sql': sql, 'params': params}, ensure_ascii=False)}"
        for question, sql, params in EXAMPLES)


def check_all(offline: bool = False) -> list[str]:
    """Valide les requêtes d'exemple et, si possible, les colonnes réelles."""
    errors = []
    views = set(approved_views())
    dates = {"start": dt.date(2026, 1, 1), "end": dt.date(2026, 2, 1),
             "gender": "F", "place": "%Fianarantsoa%"}
    for question, sql, params in EXAMPLES:
        try:
            names = set(re.findall(r"(?<!:):([A-Za-z_]\w*)", sql))
            validated = validate_sql(sql, views, names)
            if not offline:
                used = names
                values = {**dates, **params}
                db.explain_cost(validated, {name: values[name] for name in used})
        except Exception as exc:
            errors.append(f"{question} : {str(exc).splitlines()[0]}")
    return errors
