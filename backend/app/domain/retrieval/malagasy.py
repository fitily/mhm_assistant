"""Passages malagasy du manuel Quality Metrics.

Dans ce manuel, chaque paragraphe anglais est suivi de sa version malagasy entre parenthèses. Pour une question en
malagasy, on reprend directement ces paragraphes : llama3.2 n'écrit pas un malagasy fiable, alors que le texte du
document, lui, est exact.
"""
from __future__ import annotations

import re

from app.domain.router import detect_lang

_PARENTHESES = re.compile(r"\(([^()]+)\)")
_EXCERPT = re.compile(r"(?m)^\[([^\]\n]+)\]\n(.*?)(?=^---\s*$|\Z)", re.S)
_MARKER = re.compile(r"(?m)^\[RAG section=[^\]]+\]\s*\n")
MIN_WORDS = 5


def _normalize(text: str) -> str:
    text = re.sub(r"\s*-\s*\n\s*", "-", text)  # mot coupé en fin de ligne : « fanaraha-\nmaso » → « fanaraha-maso »
    return re.sub(r"\s+", " ", text).strip()


def malagasy_blocks(content: str) -> list[str]:
    """Paragraphes malagasy (entre parenthèses) d'un passage, dans l'ordre du document."""
    blocks = []
    for match in _PARENTHESES.finditer(content):
        block = _normalize(match.group(1))
        if len(block.split()) >= MIN_WORDS and detect_lang(block) == "mg":
            blocks.append(block)
    return blocks


def malagasy_excerpt(content: str, question: str, limit: int = 1500) -> str:
    """Paragraphes malagasy d'un passage (les plus proches de la question d'abord si `limit` est dépassé)."""
    blocks = malagasy_blocks(content)
    terms = {w.casefold() for w in re.findall(r"[a-zA-ZÀ-ÿ0-9]+", question) if len(w) > 2}

    def overlap(index: int) -> int:
        return len(terms & {w.casefold() for w in re.findall(r"[a-zA-ZÀ-ÿ0-9]+", blocks[index])})

    chosen, size = [], 0
    for index in sorted(range(len(blocks)), key=lambda i: (-overlap(i), i)):
        if chosen and size + len(blocks[index]) > limit:
            continue
        chosen.append(index)
        size += len(blocks[index]) + 2
    return "\n\n".join(blocks[i] for i in sorted(chosen))


def answer_from_context(context: str) -> str:
    """Texte malagasy des extraits d'un contexte (sans doublon) ; vide si aucun extrait n'est en malagasy."""
    seen, paragraphs = set(), []
    for _label, content in _EXCERPT.findall(context):
        content = _MARKER.sub("", content).strip()
        if not content or detect_lang(content) != "mg":
            continue
        for paragraph in re.split(r"\n\s*\n", content):
            paragraph = paragraph.strip()
            if paragraph and paragraph not in seen:
                seen.add(paragraph)
                paragraphs.append(paragraph)
    return "\n\n".join(paragraphs)
