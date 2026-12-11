"""Parsers for the public WHO and journal news feeds (le parseur msanp.gov.mg est dans msanp.py)."""
from __future__ import annotations

import json
from urllib.parse import urlsplit
from xml.etree import ElementTree

from app.domain.feeds.html_tree import (  # noqa: F401
    _article,
    _date,
    _elements,
    _has_class,
    _Node,
    _plain_html,
    _PlainTextParser,
    _safe_url,
    _text,
    _TreeParser,
)
from app.domain.feeds.msanp import _french_date, parse_msanp_news  # noqa: E402,F401

WHO_NEWS_API = (
    "https://www.who.int/api/hubs/newsitems?sf_site=15210d59-ad60-47ff-a542-7ed76645f0c7"
    "&sf_provider=OpenAccessDataProvider&sf_culture=en&$orderby=PublicationDateAndTime%20desc"
    "&$select=Title,ItemDefaultUrl,FormatedDate,Tag,ThumbnailUrl&$top=60"
)


def parse_who_news(content: str) -> list[dict]:
    """Actualités de l'OMS, lues dans l'API JSON qui alimente https://www.who.int/news.

    La page HTML est construite par JavaScript (la liste n'y figure pas) et le flux RSS n'est ni trié ni à jour.
    Chaque élément : {Title, ItemDefaultUrl, FormatedDate, Tag, ThumbnailUrl}.
    """
    try:
        items = json.loads(content).get("value")
    except (ValueError, AttributeError):
        raise ValueError("WHO news API: invalid JSON") from None
    if not isinstance(items, list):
        raise ValueError("WHO news API: unexpected format")
    articles = []
    for item in items:
        if not isinstance(item, dict):
            continue
        title = str(item.get("Title") or "").strip()
        path = str(item.get("ItemDefaultUrl") or "").strip()
        if not title or not path.startswith("/") or str(item.get("Tag") or "").casefold() == "employment":
            continue
        url = _safe_url("https://www.who.int/news/item" + path, "https://www.who.int", ".who.int")
        if not url:
            continue
        thumbnail = str(item.get("ThumbnailUrl") or "")
        articles.append(
            _article(
                title=title,
                url=url,
                summary="",
                source="WHO",
                published_at=_date(str(item.get("FormatedDate") or "")),
                category="update",
                image=_safe_url(thumbnail, "https://www.who.int", ".who.int") if thumbnail else None,
            )
        )
    return articles


def parse_who_afro_updates(html: str) -> list[dict]:
    parser = _TreeParser()
    parser.feed(html)
    articles = []
    for card in _elements(parser.root, "article"):
        link = next(
            (
                node for node in _elements(card, "a")
                if "/news/" in urlsplit(node.attrs.get("href", "")).path
            ),
            None,
        )
        if link is None:
            continue
        url = _safe_url(link.attrs.get("href", ""), "https://www.afro.who.int", ".who.int")
        heading = next((node for node in _elements(card) if node.tag in {"h2", "h3"}), None)
        title = _text(heading) if heading else link.attrs.get("aria-label", "").strip()
        if not url or not title:
            continue
        date_node = next(
            (node for node in _elements(card) if node.tag == "time" and node.attrs.get("datetime")),
            None,
        )
        date_value = date_node.attrs["datetime"] if date_node else _text(card)
        summary_node = next(
            (node for node in _elements(card, "p") if _text(node) and _text(node) != title),
            None,
        )
        image_node = next((node for node in _elements(card, "img") if node.attrs.get("src")), None)
        image = (
            _safe_url(image_node.attrs["src"], "https://www.afro.who.int", ".who.int")
            if image_node else None
        )
        articles.append(
            _article(
                title=title,
                url=url,
                summary=_text(summary_node) if summary_node else "",
                source="WHO Africa",
                published_at=_date(date_value),
                category="breaking",
                image=image,
            )
        )
    return articles


def _local_name(tag: str) -> str:
    return tag.rsplit("}", 1)[-1].casefold()


def _child_text(node: ElementTree.Element, names: set[str]) -> str:
    for child in node:
        if _local_name(child.tag) in names and child.text:
            return child.text.strip()
    return ""


def parse_journal_feed(xml: str, *, source: str, host: str) -> list[dict]:
    root = ElementTree.fromstring(xml)
    fallback_date = next(
        (
            child.text.strip()
            for node in root.iter()
            if _local_name(node.tag) == "channel"
            for child in node
            if _local_name(child.tag) == "publicationdate" and child.text
        ),
        "",
    )
    articles = []
    for item in (node for node in root.iter() if _local_name(node.tag) == "item"):
        title = _child_text(item, {"title"})
        link = _child_text(item, {"link"}) or next(
            (value for key, value in item.attrib.items() if _local_name(key) == "about"),
            "",
        )
        url = _safe_url(link, f"https://{host}", f".{host}")
        if not title or not url:
            continue
        summary = ""
        date_value = ""
        for node in item.iter():
            name = _local_name(node.tag)
            if not summary and name in {"description", "encoded", "summary", "abstract"} and node.text:
                summary = _plain_html(node.text)
            if not date_value and name in {
                "date", "issued", "published", "pubdate", "publicationdate",
                "coverdate", "dateissued",
            } and node.text:
                date_value = node.text.strip()
        articles.append(
            _article(
                title=title,
                url=url,
                summary=summary,
                source=source,
                published_at=_date(date_value or fallback_date),
                category="research",
            )
        )
    articles.sort(key=lambda article: article["published_at"] or "", reverse=True)
    return articles


# --- Ministère de la Santé Publique de Madagascar (https://www.msanp.gov.mg/index.php/listActualites) ----------------
# Structure observée sur la page : chaque actualité = date (« 20 nov. 2026 »), titre en MAJUSCULES, image de couverture
# (/upload/Article/Cover/…), extrait tronqué, lien « Voir Plus » vers /index.php/article?id=N.
# Le HTML exact n'est pas figé : on retrouve chaque carte par son lien article?id=N (plus grand bloc ne contenant qu'un
