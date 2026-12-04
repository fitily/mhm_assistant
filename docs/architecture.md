# Architecture

## Flux d'une question
```
Vue ──(login → JWT avec rôle)──▶ POST /v1/chat
                           │
                  chat_service.answer
                           │
        ┌──────────────────┼───────────────────────┐
   quick_reply         router.route            audit (jsonl)
 (urgence, terme       règles d'abord,
  non défini, …)       LLM si doute
                           │
     ┌───────────┬─────────┴─────────┬────────────┐
 INDICATOR      SQL                DOCS        GENERAL / PATIENT
 requêtes     LLM → validator     LlamaIndex    réponse courte /
 écrites      → EXPLAIN → exec    + pgvector    refus (dossier individuel)
 à la main    (vues analytics)
```

## Décisions
- **Monolithe modulaire** : un seul service FastAPI. 10 utilisateurs et un seul développeur
  ne justifient pas de microservices.
- **Indicateurs d'abord** : les questions fréquentes n'utilisent pas le LLM (exactes, rapides).
  Le text-to-SQL libre est le second niveau, borné aux vues autorisées.
- **Authentification dans FastAPI** (JWT émis à la connexion, mots de passe hachés argon2).
  Comptes dans une base `ambovo_app` séparée des données médicales. Deux rôles :
  `doctor` (documents QM uniquement) et `admin` (documents QM, statistiques et dashboards).
- **Ollama et PostgreSQL en local** en développement ; Docker seulement pour la production.
- **LlamaIndex pour le RAG** (documents Quality Metrics) : ingestion (`infrastructure/rag/llamaindex_ingest.py`) et
  recherche (`llamaindex_retriever.py`) dans une table unique `data_documents_kb` (PGVectorStore). Le reste (routage,
  seuils, prompts, sources, rôles) reste dans le code du projet. Voir `docs/rag-llamaindex.md`.

## À ajouter plus tard
Observabilité (Prometheus/Grafana), `docker-compose`, CI GitHub, migrations Alembic,
interface Vue (`frontend/`), rôles par vue (une vue par profil utilisateur).
