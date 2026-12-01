"""Récupération actuelle : embedding Ollama + requête SQL pgvector (table documents_kb)."""
from __future__ import annotations

from app.infrastructure.db import vectors
from app.infrastructure.llm import ollama


class PgVectorRetriever:
    def search(self, query: str, k: int, stage: str = "embedding") -> list[dict]:
        vector = ollama.embed([query], stage=stage)[0]
        return vectors.similar(vector, k)
