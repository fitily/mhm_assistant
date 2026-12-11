"""Parseur des actualités du Ministère de la Santé Publique de Madagascar (msanp.gov.mg)."""
from __future__ import annotations

import re
import unicodedata
from datetime import datetime, timezone

from app.domain.feeds.html_tree import (
    _article,
    _elements,
    _Node,
    _safe_url,
    _text,
    _TreeParser,
)

# seul identifiant), puis on y cherche titre, date, image et extrait. À vérifier sur le vrai HTML : scripts/check_news.py.
_MSANP_BASE = "https://www.msanp.gov.mg/index.php/listActualites"
_MSANP_HOST = ".msanp.gov.mg"
_ARTICLE_ID = re.compile(r"article\?id=(\d+)")
_MORE_LINK = re.compile(r"^(voir\s+plus|lire\s+la\s+suite|read\s+more|hijery\s+bebe\s+kokoa|\.\.\.)\W*$", re.IGNORECASE)
_MONTHS = {
    **{name: i for i, names in enumerate((
        ("janv", "janvier", "janoary"), ("fevr", "fevrier", "febroary", "feb"), ("mars", "martsa"),
        ("avr", "avril", "aprily"), ("mai", "mey"), ("juin", "jona"), ("juil", "juillet", "jolay"),
        ("aout", "aogositra"), ("sept", "septembre", "septambra"), ("oct", "octobre", "oktobra"),
        ("nov", "novembre", "novambra"), ("dec", "decembre", "desambra")), 1) for name in names},
}
_FR_DATE = re.compile(r"\b(\d{1,2})\s+([^\W\d_]+)\.?\s+(\d{4})\b")


def _ascii(value: str) -> str:
    return unicodedata.normalize("NFKD", value).encode("ascii", "ignore").decode().casefold()


def _french_date(text: str) -> str | None:
    """« 20 nov. 2026 » -> « 2026-11-20T00:00:00+00:00 » (date seule : minuit UTC, comme les pages de l'OMS)."""
    for day, month_name, year in _FR_DATE.findall(text):
        month = _MONTHS.get(_ascii(month_name).rstrip("."))
        if month:
            try:
                return datetime(int(year), month, int(day), tzinfo=timezone.utc).isoformat()
            except ValueError:
                continue
    return None


def _article_ids(node: _Node) -> set[str]:
    return {m.group(1) for n in node.descendants() if n.tag == "a" and (m := _ARTICLE_ID.search(n.attrs.get("href", "")))}


def _cards(node: _Node) -> list[_Node]:
    """Plus grands blocs ne contenant les liens que d'UNE seule actualité."""
    ids = _article_ids(node)
    if not ids:
        return []
    if len(ids) == 1:
        return [node]
    return [card for child in node.children if isinstance(child, _Node) for card in _cards(child)]


def _sentence_case(title: str) -> str:
    """Les titres du site sont tout en majuscules, difficiles à lire : « AGORA SANTÉ… » -> « Agora santé… »."""
    letters = [c for c in title if c.isalpha()]
    if len(letters) > 12 and all(c.isupper() for c in letters):
        lowered = title.lower()
        return re.sub(r"(^|[.:!?]\s+)(\w)", lambda m: m.group(1) + m.group(2).upper(), lowered)
    return title


def parse_msanp_news(html: str) -> list[dict]:
    parser = _TreeParser()
    parser.feed(html)
    articles: dict[str, dict] = {}
    for card in _cards(parser.root):
        link = next((n for n in _elements(card, "a") if _ARTICLE_ID.search(n.attrs.get("href", ""))), None)
        if link is None:
            continue
        url = _safe_url(link.attrs["href"], _MSANP_BASE, _MSANP_HOST)
        if not url:
            continue
        heading = next((n for n in _elements(card) if n.tag in {"h1", "h2", "h3", "h4", "h5", "h6"} and _text(n)), None)
        title = _text(heading) if heading else ""
        if not title:  # pas de titre balisé : le texte de lien le plus long qui n'est pas « Voir Plus »
            link_texts = [_text(n) for n in _elements(card, "a") if _text(n) and not _MORE_LINK.match(_text(n))]
            title = max(link_texts, key=len, default="")
        title = _sentence_case(re.sub(r"\s+", " ", title).strip())
        if not title:
            continue
        card_text = _text(card)
        published_at = _french_date(card_text)
        summary_candidates = [
            _text(n) for n in _elements(card)
            if n.tag in {"p", "div", "span"} and not any(isinstance(c, _Node) and c.tag in {"p", "div", "h1", "h2", "h3", "h4", "h5", "h6"} for c in n.children)
        ]
        raw_title = _text(heading) if heading else title
        summary = max(
            (t for t in summary_candidates
             if t and t.casefold() != raw_title.casefold() and t.casefold() != title.casefold()
             and not _MORE_LINK.match(t) and not (_FR_DATE.fullmatch(t.strip()))),
            key=len, default="",
        )
        image_node = next((n for n in _elements(card, "img") if n.attrs.get("src") or n.attrs.get("data-src")), None)
        image = (_safe_url(image_node.attrs.get("src") or image_node.attrs.get("data-src", ""), _MSANP_BASE, _MSANP_HOST)
                 if image_node else None)
        articles.setdefault(url, _article(
            title=title, url=url, summary=summary, source="Ministère de la Santé Publique",
            published_at=published_at, category="breaking", image=image,
        ))
    return list(articles.values())
