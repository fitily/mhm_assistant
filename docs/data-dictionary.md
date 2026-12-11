# Dictionnaire de données

La liste blanche et les descriptions utilisées par l'application sont dans
[`config/data_dictionary.yaml`](../config/data_dictionary.yaml). Les définitions métier sont
dans [`config/metrics.yaml`](../config/metrics.yaml).

| Vue | Grain | Date |
|---|---|---|
| `analytics.fact_obstetricals` | Consultation obstétricale | `created_at` |
| `analytics.fact_pediatrics` | Consultation pédiatrique | `created_at` |
| `analytics.fact_generalists` | Consultation de médecine générale | `created_at` |
| `analytics.fact_o_t` | Consultation/prestation d'ergothérapie | `created_at` |
| `analytics.fact_ultrasounds` | Examen/prestation d'échographie | `created_at` |
| `analytics.fact_dentists` | Consultation dentaire | `created_at` |
| `analytics.fact_labworks` | Enregistrement de laboratoire | `created_at` |

Les colonnes exactes et les règles de filtrage sont maintenues dans le dictionnaire et
les scripts SQL correspondants sous `data/analytics/views/`. `patient_id` ne peut être
utilisé que dans un agrégat `COUNT`; le SQL généré ne peut pas le retourner. `gender`
est normalisé en `M`, `F` ou `NULL`.

La vue technique `analytics.v_data_freshness` agrège les dates minimales et maximales des
vues métier; elle n'est pas ajoutée à la liste accessible au chatbot.
