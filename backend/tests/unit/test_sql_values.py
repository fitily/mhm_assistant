from app.sql import values


def test_fact_view_is_recognized_for_value_checks():
    assert values.view_of(
        "SELECT gender FROM analytics.fact_obstetricals"
    ) == "analytics.fact_obstetricals"


def test_patient_count_correction_uses_the_current_patient_id_column():
    sql, error = values.fix_count_distinct(
        "SELECT COUNT(DISTINCT gender) AS total_patients "
        "FROM analytics.fact_obstetricals"
    )

    assert error is None
    assert "COUNT(DISTINCT patient_id) AS total_patients" in sql
