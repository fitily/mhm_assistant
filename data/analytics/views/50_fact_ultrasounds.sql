CREATE OR REPLACE VIEW analytics.fact_ultrasounds AS

select  ic.id as ultrasound_id, 
  ic.patient_id, 
  analytics.norm_gender(p.gender::text) AS gender, 
  (ic.created_at AT TIME ZONE 'Indian/Antananarivo'::text)::date AS created_at
from ultrasounds ic
left join patients p on ic.patient_id=p.id;