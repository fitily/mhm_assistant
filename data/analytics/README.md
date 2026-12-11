# Vues analytics

Les scripts `views/*.sql` sont exécutés dans l'ordre alphabétique par `make views`.
Le chatbot n'interroge que les vues métier autorisées dans
`config/data_dictionary.yaml`; les tables de production ne lui sont jamais exposées.

## Vues et colonnes

| Vue PostgreSQL | Grain | Colonnes |
|---|---|---|
| `analytics.fact_obstetricals` | Une consultation obstétricale | `obstetrical_id`, `patient_id`, `gender`, `created_at` |
| `analytics.fact_pediatrics` | Une consultation pédiatrique | `pediatric_id`, `patient_id`, `gender`, `created_at` |
| `analytics.fact_generalists` | Une consultation de médecine générale | `generalist_id`, `patient_id`, `gender`, `created_at` |
| `analytics.fact_o_t` | Une consultation/prestation d'ergothérapie | `o_t_id`, `patient_id`, `gender`, `created_at` |
| `analytics.fact_ultrasounds` | Un examen/prestation d'échographie | `ultrasound_id`, `patient_id`, `gender`, `created_at` |
| `analytics.fact_dentists` | Une consultation dentaire | `dentist_id`, `patient_id`, `gender`, `created_at` |
| `analytics.fact_labworks` | Un enregistrement de laboratoire | `labwork_id`, `patient_id`, `gender`, `created_at` |

`created_at` est la date de l'événement, convertie au fuseau `Indian/Antananarivo`.
`gender` est normalisé en `M` ou `F`; les valeurs inconnues sont `NULL`.
`patient_id` est une donnée sensible : les requêtes ne peuvent l'utiliser que dans un
agrégat `COUNT`, jamais le retourner.

`analytics.v_data_freshness` est une vue technique, pas une vue du catalogue du chatbot.
Elle expose `source`, `min_date` et `max_date` pour les vues métier. La vérification
globale des plages de dates agrège ces bornes; chaque KPI utilise, lui, la dernière date
de sa propre vue.

## Ordre et droits

`00_functions.sql` crée les fonctions utilitaires. `10_fact_obstetricals.sql` supprime
d'abord l'ancienne vue technique de fraîcheur pour permettre le remplacement des vues
dont elle dépend. La fraîcheur est recréée par `90_v_data_freshness.sql`, après toutes
les vues métier et avant `99_grants.sql`.

Avant `make views`, vérifiez les noms des tables et colonnes sources avec `\d` dans
`psql`, ainsi que le type de `created_at`. Le compte configuré par `ADMIN_USER` doit
pouvoir créer les vues; l'application continue d'utiliser son rôle PostgreSQL en
lecture seule. Après déploiement, exécutez `make validate`.
