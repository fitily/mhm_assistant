CREATE OR REPLACE VIEW analytics.fact_o_t AS
select  ic.id as o_t_id, 
    ic.patient_id,
    analytics.norm_gender(p.gender::text) AS gender, 
    (ic.created_at AT TIME ZONE 'Indian/Antananarivo'::text)::date AS created_at
from o_t_admissions ic
left join patients p on ic.patient_id=p.id;