CREATE OR REPLACE VIEW analytics.fact_dentists AS
    SELECT
        dc.id AS dentist_id,
        dc.patient_id,
        analytics.norm_gender(p.gender::text) AS gender,
        (dc.created_at AT TIME ZONE 'Indian/Antananarivo'::text)::date AS created_at
    FROM dentist_consultations dc
    LEFT JOIN patients p
        ON dc.patient_id = p.id;