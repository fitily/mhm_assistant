"""Consigne de réponse documentaire (corpus Quality Metrics)."""
from __future__ import annotations


def _answer_guidance(language: str) -> str:
    return (
        "Réponse complète mais concise, selon les extraits uniquement."
        if language == "fr"
        else "Give a complete but concise answer, using only the excerpts."
    )
