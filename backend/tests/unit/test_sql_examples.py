from pathlib import Path
import re

import sqlglot
from sqlglot import exp

from app.core.dictionary import approved_views
from app.domain import kpis
from app.domain.sql import generator
from app.domain.sql.examples import EXAMPLES
from app.domain.sql.validator import validate_sql

ROOT = Path(__file__).resolve().parents[3]


def test_few_shot_examples_are_validated_against_approved_views():
    for _, sql, params in EXAMPLES:
        params = set(re.findall(r"(?<!:):([A-Za-z_]\w*)", sql))
        checked = validate_sql(sql, set(approved_views()), params)
        assert "analytics." in checked


def test_dental_view_is_approved_and_its_terms_reach_the_sql_prompt(monkeypatch):
    views = approved_views()
    assert ("analytics", "fact_dentists") in views

    monkeypatch.setattr(generator, "view_columns", lambda *_: ())
    schema = generator.schema_prompt(generator.select_views(
        "How many dental consultations have been conducted at MHM?", views))

    assert "analytics.fact_dentists" in schema
    assert "dentists" in schema


def test_analytics_view_columns_match_the_dictionary_and_kpis():
    sql_views = {}
    freshness_sources = set()
    for path in sorted((ROOT / "data/analytics/views").glob("*.sql")):
        for statement in sqlglot.parse(path.read_text(encoding="utf-8"), read="postgres"):
            if not isinstance(statement, exp.Create) or statement.args.get("kind") != "VIEW":
                continue
            name = statement.this.name.casefold()
            if name == "v_data_freshness":
                freshness_sources = {
                    table.name.casefold() for table in statement.find_all(exp.Table)
                    if table.name.casefold() != "v_data_freshness"
                }
                continue
            query = statement.expression
            assert isinstance(query, exp.Select)
            sql_views[("analytics", name)] = {
                projection.alias_or_name.casefold() for projection in query.expressions
            }

    approved = approved_views()
    assert set(sql_views) == set(approved)
    for view, columns in sql_views.items():
        assert columns == {column.casefold() for column in approved[view]["columns"]}
        assert approved[view]["date_column"].casefold() in columns
    assert freshness_sources == {name for _, name in sql_views}

    for definition in kpis.get_kpi_defs():
        assert (definition.schema, definition.view) in approved
        assert definition.date_column.casefold() in sql_views[(definition.schema, definition.view)]
