"""Outils HTML partagés par les parseurs de fil d'actualités (arbre léger, dates, URL sûres)."""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from html.parser import HTMLParser
from urllib.parse import quote, urljoin, urlsplit, urlunsplit


@dataclass(slots=True)
class _Node:
    tag: str
    attrs: dict[str, str]
    children: list[_Node | str] = field(default_factory=list)

    def descendants(self):
        for child in self.children:
            if isinstance(child, _Node):
                yield child
                yield from child.descendants()

    def text(self) -> str:
        return " ".join(
            part for child in self.children
            for part in ([child] if isinstance(child, str) else [child.text()])
            if part
        )


class _TreeParser(HTMLParser):
    _VOID_TAGS = frozenset({
        "area", "base", "br", "col", "embed", "hr", "img", "input", "link",
        "meta", "param", "source", "track", "wbr",
    })

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.root = _Node("document", {})
        self.stack = [self.root]

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        node = _Node(tag, {key: value or "" for key, value in attrs})
        self.stack[-1].children.append(node)
        if tag not in self._VOID_TAGS:
            self.stack.append(node)

    def handle_startendtag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        self.stack[-1].children.append(_Node(tag, {key: value or "" for key, value in attrs}))

    def handle_endtag(self, tag: str) -> None:
        for index in range(len(self.stack) - 1, 0, -1):
            if self.stack[index].tag == tag:
                del self.stack[index:]
                return

    def handle_data(self, data: str) -> None:
        if data.strip():
            self.stack[-1].children.append(data)


class _PlainTextParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.parts: list[str] = []

    def handle_data(self, data: str) -> None:
        self.parts.append(data)


def _elements(node: _Node, tag: str | None = None):
    return (child for child in node.descendants() if tag is None or child.tag == tag)


def _has_class(node: _Node, class_name: str) -> bool:
    return class_name in node.attrs.get("class", "").split()


def _text(node: _Node) -> str:
    return re.sub(r"\s+", " ", node.text()).strip()


def _date(value: str) -> str | None:
    value = value.strip()
    if not value:
        return None
    normalized = value.replace("Z", "+00:00")
    try:
        parsed = datetime.fromisoformat(normalized)
    except ValueError:
        try:
            parsed = parsedate_to_datetime(value)
        except (TypeError, ValueError, OverflowError):
            parsed = None
            for date_format in ("%Y-%m-%d-%H:%M", "%d %B %Y"):
                try:
                    parsed = datetime.strptime(value, date_format)
                    break
                except ValueError:
                    continue
            if parsed is None:
                match = re.search(r"\b\d{1,2}\s+[A-Za-z]+\s+\d{4}\b", value)
                if not match:
                    return None
                try:
                    parsed = datetime.strptime(match.group(), "%d %B %Y")
                except ValueError:
                    return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc).isoformat()


def _safe_url(value: str, base: str, allowed_host: str) -> str | None:
    url = urljoin(base, value.strip())
    parsed = urlsplit(url)
    if parsed.scheme != "https" or not (parsed.hostname or "").casefold().endswith(allowed_host):
        return None
    # « % » est conservé : une URL déjà encodée (%20) ne l'est pas deux fois ; un espace littéral devient %20.
    return urlunsplit(parsed._replace(path=quote(parsed.path, safe="/%:@+,;=-._~!$&'()*"), query=quote(parsed.query, safe="=&%:/?+,;@-._~!$'()*")))


def _plain_html(value: str) -> str:
    parser = _PlainTextParser()
    parser.feed(value)
    return re.sub(r"\s+", " ", " ".join(parser.parts)).strip()


def _article(
    *,
    title: str,
    url: str,
    summary: str,
    source: str,
    published_at: str | None,
    category: str,
    image: str | None = None,
) -> dict:
    return {
        "id": url,
        "title": title,
        "summary": summary[:360].rstrip() + ("…" if len(summary) > 360 else ""),
        "source": source,
        "url": url,
        "published_at": published_at,
        "category": category,
        "image": image,
    }
