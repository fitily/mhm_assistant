DROP VIEW IF EXISTS analytics.v_data_freshness;
DROP VIEW IF EXISTS analytics.fact_obstetricals;

CREATE VIEW analytics.fact_obstetricals AS
select ic.id as obstetrical_id, 
    ic.patient_id, 
    analytics.norm_gender(p.gender::text) AS gender, 
    (ic.created_at AT TIME ZONE 'Indian/Antananarivo'::text)::date AS created_at 
from internal_consultations ic
left join patients p on ic.patient_id=p.id where service='Obstetrical';