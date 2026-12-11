CREATE OR REPLACE VIEW analytics.fact_labworks AS
select  ic.id as labwork_id, 
    ic.patient_id, 
    analytics.norm_gender(p.gender::text) AS gender, 
    (ic.created_at AT TIME ZONE 'Indian/Antananarivo'::text)::date AS created_at
from internal_labworks ic
left join patients p on ic.patient_id=p.id;