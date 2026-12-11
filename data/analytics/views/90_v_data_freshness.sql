CREATE OR REPLACE VIEW analytics.v_data_freshness AS
    SELECT 'fact_obstetricals'::text AS source,
           min(created_at) AS min_date, max(created_at) AS max_date
    FROM analytics.fact_obstetricals
UNION ALL
    SELECT 'fact_pediatrics'::text AS source,
           min(created_at) AS min_date, max(created_at) AS max_date
    FROM analytics.fact_pediatrics
UNION ALL
    SELECT 'fact_generalists'::text AS source,
           min(created_at) AS min_date, max(created_at) AS max_date
    FROM analytics.fact_generalists
UNION ALL
    SELECT 'fact_o_t'::text AS source,
           min(created_at) AS min_date, max(created_at) AS max_date
    FROM analytics.fact_o_t
UNION ALL
    SELECT 'fact_ultrasounds'::text AS source,
           min(created_at) AS min_date, max(created_at) AS max_date
    FROM analytics.fact_ultrasounds
UNION ALL
    SELECT 'fact_dentists'::text AS source,
           min(created_at) AS min_date, max(created_at) AS max_date
    FROM analytics.fact_dentists
UNION ALL
    SELECT 'fact_labworks'::text AS source,
           min(created_at) AS min_date, max(created_at) AS max_date
    FROM analytics.fact_labworks;