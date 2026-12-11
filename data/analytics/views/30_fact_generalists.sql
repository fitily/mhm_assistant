CREATE OR REPLACE VIEW analytics.fact_generalists AS
 SELECT c.id::text AS generalist_id,
    c.patient_id,
    analytics.norm_gender(p.gender::text) AS gender,
    (c.created_at AT TIME ZONE 'Indian/Antananarivo'::text)::date AS created_at
   FROM generalist_consultations c
     LEFT JOIN patients p ON c.patient_id = p.id;