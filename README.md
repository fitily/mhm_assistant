# iA'mbovo — assistant IA de MHM Ambovo

L'assistant répond aux questions **statistiques** (patients, consultations, sorties, diagnostics)
et aux questions fondées sur les documents Quality Metrics (QM) (seul corpus actuellement indexé ; pas de documentation médicale générale), sans exposer les données patients.

```
Question + historique → réécriture → règles déterministes → SQL validé | documents | chat → réponse + audit
```

Les questions chiffrées vont en `SQL`, les questions de santé en `DOCS`, et les salutations,
explications, demandes d'identité ou capacités en `CHAT`. Les suivis sont réécrits avant le routage.
En mode `CHAT`, les réponses médicales non sourcées sont refusées et redirigées vers la recherche dans les documents.
L'anglais est la langue par défaut. La langue de chaque message est détectée indépendamment de l'historique :
les réponses et messages d'état suivent l'anglais, le français ou le malgache utilisés par la personne, et
changent de langue si elle en change.

## Principes de sécurité
1. Le modèle ne voit que le schéma `analytics` (quelques vues), jamais les 220 tables.
2. Compte PostgreSQL en **lecture seule** + timeout + coût `EXPLAIN` limité.
3. Tout SQL généré est validé (un seul `SELECT`, vues autorisées, paramètres liés, pas de `SELECT *`, identifiants patients seulement dans un `COUNT`).
4. Les définitions métier (patient, visite, tranches d'âge…) sont fixées dans `config/metrics.yaml`.
5. Chaque question est journalisée (`logs/audit_log.jsonl`).
6. L'authentification est gérée par FastAPI : `POST /v1/auth/login` vérifie le mot de passe (haché avec
   argon2, comptes dans la base séparée `ambovo_app`) et renvoie un jeton JWT contenant le rôle
   (`doctor` : documents ; `admin` : statistiques et dashboards).

## Démarrage (sans Docker, sur ton Ubuntu)
```bash
cp .env.example .env            # puis remplir SRC_PASSWORD et VEC_PASSWORD
python3 -m venv .venv && source .venv/bin/activate
make install
make test                       # tests unitaires et intégration documentaire locale
```
1. **Adapter puis créer les vues** : ouvrir `data/analytics/views/*.sql`, vérifier les noms de colonnes avec `\d patients` dans `psql`, puis `make views` (ajouter `ADMIN_USER` et `ADMIN_PASSWORD` dans `.env`).
2. `make validate` : compare `config/data_dictionary.yaml` avec les vraies vues. Redémarrer le backend après toute modification du dictionnaire ou des métriques : ces fichiers sont mis en cache par processus.
3. `make chat` : tester dans le terminal (Ollama doit tourner).
4. `make run` : lancer l'API sur http://localhost:8000 (documentation interactive : `/docs`).
5. `make ingest` : indexer les PDF placés dans `data/documents/` avec LlamaIndex (table `data_documents_kb`) ; `make ingest-reset` repart de zéro.

Les conversations gardent les 10 derniers échanges; `/clear` les efface dans le CLI
et `POST /v1/clear` les efface pour une session API. Le seuil RAG se règle avec
`MIN_BEST_SCORE` (défaut `0.55` : le meilleur passage doit l'atteindre) et `MIN_SCORE` (défaut `0.45` : passages suivants), calibrés avec `scripts/eval_retrieval.py` dans `.env`; seuls les passages au-dessus du seuil sont envoyés au LLM.
`MHM_DEBUG=1` affiche localement les requêtes de recherche, scores, extraits et motifs de rejet.
Le CLI affiche le mode sous chaque réponse; l'API renvoie `text`, `sender`, `mode`, les sources et les données.
La constante `ASSISTANT_NAME` définit le nom utilisé par le CLI, l'API et les prompts.

## Appeler l'API
```bash
curl -X POST localhost:8000/v1/chat -H "Content-Type: application/json" \
     -d '{"question": "Combien de patients par district ?"}'
curl -X POST localhost:8000/v1/clear -H "Content-Type: application/json" -d '{}'
```
En production : `AUTH_DISABLED=0`, un `JWT_SECRET` long et secret, et l'en-tête
`Authorization: Bearer <jeton>` obtenu avec `POST /v1/auth/login`.

## Comptes utilisateurs
```bash
# 1. Créer la base séparée (une seule fois)
sudo -u postgres psql -c "CREATE ROLE ambovo_app LOGIN PASSWORD 'choisir-un-mot-de-passe';"
sudo -u postgres psql -c "CREATE DATABASE ambovo_app OWNER ambovo_app;"
psql -h localhost -U ambovo_app -d ambovo_app -f data/app/001_users.sql
# 2. Renseigner APP_PASSWORD dans .env, puis créer les comptes
python scripts/create_user.py create --email medecin@mhm.org --name "Docteur Test" --role doctor
python scripts/create_user.py create --email admin@mhm.org --name "Admin Test" --role admin
python scripts/create_user.py list
```

## Organisation
| Dossier | Rôle |
|---|---|
| `config/` | dictionnaire de données, définitions métier, prompts |
| `data/analytics/views/` | SQL des vues (source de vérité) |
| `backend/app/domain/` | logique : routeur, exemples text-to-SQL, validation SQL, recherche documentaire |
| `backend/app/infrastructure/` | accès PostgreSQL et Ollama |
| `backend/app/services/` | orchestration (`chat_service.py`) |
| `backend/app/api/` | routes FastAPI |
| `backend/tests/` | tests unitaires et questions de référence (gold) |
| `cli/`, `scripts/` | outils d'opérateur |
| `docs/` | architecture, dictionnaire, questions de référence |
| `backend/app/core/config.py` | configuration et identité affichée |

## Docker (production uniquement)
```bash
docker build -f backend/Dockerfile -t iambovo .
```
