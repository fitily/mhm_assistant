# RAG avec LlamaIndex : architecture cible (migration par étapes)

État : **étape 2 faite (préparation)**. Le RAG en production reste l'implémentation maison jusqu'à l'étape 3.

## Ce qui est remplacé / ce qui reste

| Fonction | Aujourd'hui | Cible |
|---|---|---|
| Lecture des PDF | `pypdf` (ancien `domain/retrieval/ingest.py`, supprimé à l'étape 7 ; remplacé par `infrastructure/rag/llamaindex_ingest.py`) | **`pypdf` conservé** : une page = un `Document` LlamaIndex avec ses métadonnées (fichier, page). Évite la dépendance `llama-index-readers-file` |
| Découpage | `chunk_text` / `chunk_pages` (1500 caractères) | `SentenceSplitter` de LlamaIndex (étape 3) |
| Embeddings | `ollama.embed` (`bge-m3`) | `OllamaEmbedding` (même modèle, même Ollama) |
| Stockage vectoriel | table `documents_kb` en SQL écrit à la main | **`PGVectorStore`, une seule table pour tous les documents** |
| Recherche | ancien `vectors.similar` (supprimé) | retriever LlamaIndex (similarité cosinus, top-k) |
| Reclassement, assemblage du contexte, prompts | `ranking.py`, `documents.py`, `config/prompts/docs.txt` | **inchangés** (étape 3.4) |
| Génération (streaming, garde-fous, langues) | `ollama.py`, `document_answers.py`, `document_guards.py` | **inchangés** : LlamaIndex n'est pas utilisé pour générer |

Frontière à ne pas casser : `get_doc_context(question, history, lang) -> (contexte, [(score, "fichier - page N")])`.
Le chat, l'API et le frontend ne voient que cela.

## Configuration (étape 2)
- `backend/requirements.txt` : `llama-index-core`, `llama-index-embeddings-ollama`, `llama-index-vector-stores-postgres`
  (ce dernier apporte `asyncpg`, `pgvector`, `psycopg2-binary`). Python 3.11 ou plus (le Docker utilise 3.12).
  **Versions figées** après validation par `scripts/check_llamaindex.py` : core 0.14.26, embeddings-ollama 0.11.0,
  vector-stores-postgres 0.10.0 (avec pgvector 0.6.0 côté PostgreSQL). Pas besoin du paquet `llama-index` (starter) ni
  des paquets OpenAI qu'il installe.
- `.env` : `RAG_TABLE` (défaut `documents_kb`) et `RAG_EMBED_DIM` (défaut `1024`, dimension de `bge-m3`).
  Si `EMBED_MODEL` change, adapter `RAG_EMBED_DIM` **et réindexer tous les documents**.
- `app/infrastructure/rag/llamaindex_setup.py` : `configure_llamaindex()` branche LlamaIndex sur l'Ollama local et
  **désactive son modèle de langage** (par défaut, LlamaIndex utiliserait OpenAI). Imports faits dans la fonction :
  l'application démarre même sans le paquet.

## Compatibilité avec la base vectorielle
- Même base PostgreSQL et même extension `pgvector` (`VEC_*` dans `.env`). Même dimension (1024) et même modèle.
- **La table n'est pas la même** : LlamaIndex a son propre schéma (texte, métadonnées, embedding) et **préfixe le nom
  par `data_`** (constaté : `llamaindex_compat_check` → `data_llamaindex_compat_check`). Avec `RAG_TABLE=documents_kb`,
  la table réelle sera donc `data_documents_kb`. Tous les documents sont réindexés dans **cette seule table** ;
  l'ancienne `documents_kb` est supprimée (déjà fait).
- Vérifié sur la machine de développement : 1024 dimensions, pgvector 0.6.0, écriture, recherche par similarité et
  relecture des métadonnées (`file_name`, `page`) OK. Le message « LLM is explicitly disabled. Using MockLLM. » est normal.
- Le compte `VEC_USER` doit pouvoir créer des tables (comme aujourd'hui pour `ensure_table`).
- **Vérification sur votre machine** : `python scripts/check_llamaindex.py` contrôle les paquets, les embeddings
  (dimension), l'extension pgvector, puis crée, interroge et supprime une table de test, en affichant le nom réel de
  la table créée par LlamaIndex.

## Ingestion LlamaIndex (étape 3.2)

`backend/app/infrastructure/rag/llamaindex_ingest.py` : PDF (pypdf) → un `Document` par page (métadonnées `file_name`,
`page`, exclues du texte vectorisé) → `SentenceSplitter` (400 jetons, chevauchement 50) → embeddings Ollama bge-m3 →
`PGVectorStore` (table unique `data_documents_kb`, voir `infrastructure/rag/store.py`).

Depuis la bascule (3.5), LlamaIndex est le moteur par défaut. Pour indexer (`make ingest` / `make ingest-reset`) :

    python scripts/ingest_documents.py data/documents --reset

Sans `--reset`, les PDF déjà indexés (même nom de fichier) sont ignorés.

## Retriever LlamaIndex (étape 3.3)

`infrastructure/rag/llamaindex_retriever.py` : `VectorStoreIndex.from_vector_store(PGVectorStore)` →
`as_retriever(similarity_top_k=k)`. Il respecte l'interface `DocumentRetriever` (liste de `{file_name, page, content,
score}`) : le classement, les prompts et les garde-fous ne changent pas.

LlamaIndex est le seul moteur (étape 7 : `RAG_BACKEND`, l'ancien retriever et l'ancienne ingestion sont supprimés).
L'ancienne table `documents_kb` n'est plus lue : elle peut être supprimée à la main (`DROP TABLE documents_kb;`).

Vérifier que les scores sont sur la même échelle que `MIN_SCORE` :

    python scripts/check_retriever.py "votre question"

## Recherche multilingue (étape 3.4a)

Le document de référence (Quality Metrics MHM) est en anglais avec des paragraphes en malagasy.

- **Recherche directe** : la question est vectorisée telle quelle (bge-m3 est multilingue). Une question malagasy
  retrouve donc directement les paragraphes malagasy, sans passer par une traduction.
- **Traduction en secours** : si aucun passage n'atteint `MIN_SCORE`, la question est traduite en anglais et cherchée
  une seconde fois ; les résultats sont fusionnés (meilleur score par passage).
- **Routage** (`domain/router.py`) : une question sous forme interrogative (« ? » ou mot interrogatif en français,
  anglais, malagasy) qui n'est pas statistique va vers les documents, même sans mot-clé médical connu. Un chiffre
  n'impose plus les statistiques à une question documentaire (« les 5 étapes de l'hygiène des mains ? »).

## Garde de langue et malagasy (étape 3.4c)

- `detect_lang` reconnaît mieux le malagasy : mots-outils ajoutés (ireo, izay, rehefa, tokony…), et les accents du
  malagasy (ô, è…) ne comptent plus pour le français quand un mot malagasy est présent.
- Une réponse documentaire en malagasy n'est **jamais traduite automatiquement** (llama3.2 traduit mal le malagasy).
  Si la réponse générée n'est pas en malagasy, l'utilisateur reçoit un message court puis les extraits du document
  (`DOCS_LANGUAGE_FALLBACK`, `services/answer_messages.py`) avec leurs sources, au lieu d'un message d'erreur du modèle.
- Pour le français et l'anglais, le comportement est inchangé (traduction puis rejet si la langue reste incorrecte).

## Évaluation de la recherche (étape 3.4d)

Mesure du 3 décembre 2026 sur le manuel QC : bonnes pages au rang 1 avec des scores de 0,60 à 0,66 (dont le malagasy,
0,62) ; questions hors document sous 0,31. `MIN_SCORE` passe de 0,55 à **0,45** (marge des deux côtés). À revalider
avec `scripts/eval_retrieval.py` quand le jeu de questions s'étoffe.

Second essai (questions médicales absentes du manuel) : « traitement du paludisme chez l'adulte » obtient 0,507 alors
que le manuel n'en parle pas, soit plus qu'un seuil à 0,45. Deux seuils : **`MIN_BEST_SCORE` = 0,55** (le meilleur
passage doit l'atteindre, sinon « absent du document ») et **`MIN_SCORE` = 0,45** (passages suivants gardés). Une
question dont le sujet existe pour une autre population (paracétamol : nouveau-nés, pas adultes) est gérée par le
prompt, qui interdit de transposer.


Les questions de référence sont dans `backend/tests/gold/rag_retrieval.yaml` (pages attendues ; `pages: []` pour une
question hors document). Chaque question réellement posée qui pose problème s'y ajoute, en vérifiant la page dans le PDF.

    python scripts/eval_retrieval.py

Le script affiche, par question, le rang et le score du passage attendu, puis le hit@3 et la plage de `MIN_SCORE` qui
garde les bons passages tout en rejetant les questions hors document (logique dans `infrastructure/rag/evaluation.py`).

## Réponses en malagasy (texte du document, sans génération)

Dans le manuel QC, chaque paragraphe anglais est suivi de sa version malagasy entre parenthèses. llama3.2 écrit un
malagasy plausible mais inventé (constaté le 3 décembre 2026) : pour une question en **malagasy**, le chatbot ne génère
donc plus de texte. `domain/retrieval/malagasy.py` extrait les paragraphes malagasy des passages retrouvés (mots coupés
en fin de ligne recollés, dans l'ordre du document), et `document_answers._docs` les renvoie tels quels, avec une courte
introduction (`DOCS_MALAGASY_LEAD`) et les sources. S'il n'existe aucun passage malagasy, l'utilisateur reçoit les
extraits du document (`DOCS_LANGUAGE_FALLBACK`). Français et anglais sont toujours générés par le modèle.

Routeur : un message qui commence par un article (« La dose de… ») n'est réécrit comme une suite de conversation que
s'il est court (5 mots au plus, `MAX_FRAGMENT_WORDS`), pour ne pas transformer une question documentaire en question
statistique.

## Qualité des réponses : contexte complet (décembre 2026)

Tests réels dans le chat : « who is MHM » répondait « introuvable », « goals in pediatric services » était déclaré absent
et la liste d'étapes de « what to do before starting a shift » était coupée. Causes trouvées dans le code (le PDF et la base
ne sont pas dans l'environnement de développement : `scripts/diagnose_rag.py` permet de les vérifier sur la vraie base) :

| Cause | Avant | Maintenant |
|---|---|---|
| Passages coupés avant d'être envoyés au LLM | 600 caractères sur ~1 500 par passage (`_relevant_excerpt`) | passages complets, coupés à une fin de phrase seulement si le budget est dépassé |
| Nombre de passages | 3 au plus (`_rank_hits(…, 3)`), même avec `TOP_K` plus grand | `TOP_K` (5), regroupés par page dans l'ordre du manuel |
| Information répartie sur plusieurs passages | un seul passage par endroit | les 2 meilleures pages sont complétées par leurs autres passages (si le budget le permet) |
| Réponse coupée | `num_predict` 200, fenêtre 4096 | `DOCS_MAX_TOKENS` 450, `DOCS_NUM_CTX` 6144 ; une dernière phrase coupée est retirée |
| Logique « article scientifique » active sur le manuel | classement par sections, seconde recherche avec « public awareness stigmatizing attitudes results tables » | supprimée à l'étape 7 (`ranking.py` et les garde-fous « étude » de `document_guards.py`) |
| Question très courte avec un terme du corpus | « who is MHM » ≈ 0,5 < `MIN_BEST_SCORE` | recherche exacte des termes de `RAG_DOMAIN_TERMS` (MHM, Ambovo, QM) ; un passage qui les contient est retenu |
| Consigne du prompt | « Keep the answer concise », « if they do not contain the answer, say so » | combiner les extraits, donner tous les éléments d'une liste, ne déclarer l'information absente que si aucun extrait ne la traite |

Ce qui ne change pas : les seuils (`MIN_BEST_SCORE`, `MIN_SCORE`) pour les questions hors QM, la recherche exacte ne s'applique
qu'aux termes de `RAG_DOMAIN_TERMS` (une question sur le VIH ou le paludisme reste refusée), les rôles, les sources.

Diagnostic : `python scripts/diagnose_rag.py "who is MHM"` (scores, mots-clés, contexte exact) et
`python scripts/diagnose_rag.py --page 5` (passages indexés d'une page : qualité de l'extraction PDF et du découpage).

Vérification sur la vraie base (`scripts/diagnose_rag.py`) : l'extraction et le découpage sont corrects (la page 5, avec « Who is MHM? »
et la liste des objectifs, est un seul passage de 1 597 caractères). Deux bruits corrigés ensuite : les pages de titre
(« 5 Pediatric service ») et les sommaires (lignes à points de conduite) ne sont plus envoyés au LLM ; les passages
trouvés par mot-clé sont classés par leur similarité mesurée et seuls ceux proches du meilleur (écart ≤ 0,08) sont gardés,
au lieu de l'ordre « nombre d'occurrences » qui ramenait la page des dosages (« MHM Mix »).

## Validation d'ensemble (étape 6)

Automatique (`make test`, depuis la racine) : matrice rôle × question dans `tests/unit/test_permissions.py` (les questions QM
vont aux documents pour `admin` et `doctor`, jamais en SQL ; les statistiques sont en SQL pour `admin` et refusées au `doctor`),
tests de récupération (`test_rag_context.py`, `test_retrieval.py`), tests d'intégration sur les vrais services.

Manuelle, dans le chat (une fois par rôle) :

| Question | admin | doctor |
|---|---|---|
| What is a pediatric service? | réponse + sources (pages 1/5) | idem |
| who is MHM | réponse (page 5) + sources | idem |
| what are the goals in pediatric services | liste complète des objectifs (page 5) | idem |
| what to do before starting a shift | étapes complètes, pages 76/86/88 | idem |
| What is the treatment of malaria in adults? | « introuvable dans les documents QM », sans source | idem |
| How many patients are there at MHM ? | chiffre (SQL) | refus « statistiques non disponibles pour votre profil » |
| Inona no tokony hataon'ny Ray aman-dreny rehefa teraka tsy tonga volana ny zanany? | extrait malagasy (pages 83–85) | idem |
