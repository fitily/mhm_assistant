"""Configuration globale de LlamaIndex pour iA'mbovo.

LlamaIndex utilise OpenAI par défaut (embeddings ET modèle de langage). Ici, on le branche explicitement sur
l'Ollama local, comme le reste du projet : aucun appel réseau vers un service externe.

 - embeddings : le même modèle qu'avant (EMBED_MODEL, bge-m3) servi par Ollama ;
 - modèle de langage : AUCUN. LlamaIndex ne sert qu'à indexer et rechercher ; la génération des réponses reste dans
   infrastructure/llm/ollama.py (streaming, garde-fous, langues).

Les imports LlamaIndex sont faits DANS la fonction : le reste de l'application démarre même si le paquet n'est pas
installé (tant que le RAG n'est pas migré).
"""
from __future__ import annotations

from app.core.config import get_settings

EMBED_TIMEOUT_SECONDS = 180.0  # même délai que le client Ollama existant (infrastructure/llm/ollama.py)


def configure_llamaindex() -> None:
    """Fixe `Settings.embed_model` et désactive `Settings.llm`. Sans danger si appelée plusieurs fois."""
    from llama_index.core import Settings
    from llama_index.embeddings.ollama import OllamaEmbedding

    s = get_settings()
    Settings.embed_model = OllamaEmbedding(
        model_name=s.embed_model,
        base_url=s.ollama_host,
        client_kwargs={"timeout": EMBED_TIMEOUT_SECONDS},
    )
    Settings.llm = None
