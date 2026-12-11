# Indicateurs clés (page Analytics, administrateur)

| Tuile | Calcul | Source |
|---|---|---|
| Obstetrical Consultations (Last 7 Days) | Nombre de consultations des 7 derniers jours, aujourd'hui inclus | `analytics.fact_obstetricals.created_at` |
| Dental Consultations (Last 7 Days) | Nombre de consultations des 7 derniers jours, aujourd'hui inclus | `analytics.fact_dentists.created_at` |
| Pediatric Consultations (Last Complete Month) | Nombre du dernier mois complet et évolution face au mois précédent | `analytics.fact_pediatrics.created_at` |

`config/kpis.yaml` référence uniquement une vue approuvée et sa colonne de date; le
backend génère les requêtes `COUNT(*)` et lie les bornes temporelles. Le mois de référence
est déterminé par la dernière date de la vue propre à chaque indicateur.

La route `GET /v1/kpis` reste réservée au rôle `admin` (médecin : 403). Les valeurs sont
mises en cache cinq minutes, sans mise en cache d'une réponse partiellement en erreur.
Une tuile indisponible ne bloque pas les autres et ne s'affiche jamais comme un faux zéro.
