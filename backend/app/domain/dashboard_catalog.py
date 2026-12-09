"""Catalogue contrôlé des dashboards Superset (config/dashboards.yaml).

Règle de sécurité : on ne manipule que des « clés » du catalogue. Une clé inconnue est refusée,
le chat et le navigateur ne peuvent donc jamais faire ouvrir un autre dashboard.
"""
from __future__ import annotations

import logging
import re
import threading
import uuid
from dataclasses import dataclass
from pathlib import Path

import yaml

from app.core.config import get_settings
from app.core.errors import ConfigurationError

log = logging.getLogger("mhm.superset")
_KEY = re.compile(r"^[a-z][a-z0-9_-]{1,30}$")


class UnknownDashboard(LookupError):
    """La clé demandée n'existe pas dans le catalogue."""


@dataclass(frozen=True)
class Dashboard:
    key: str
    title: str
    uuid: str
    description: str = ""
    keywords: tuple[str, ...] = ()  # mots par lesquels l'utilisateur peut désigner ce dashboard dans le chat
    fixed_title: bool = False  # True : `title` est écrit dans le YAML et s'impose ; False : le nom vient de Superset
    tags: tuple[str, ...] = ()    # catégories : étiquettes (tags) du dashboard dans Superset
    charts: tuple[str, ...] = ()  # contenu : noms des graphiques du dashboard dans Superset
    first_seen: float | None = None  # horodatage Unix de la première détection (None : présent avant le suivi)
    changed_on: str = ""  # horodatage de modification renvoyé par Superset


NEW_WINDOW_DAYS = 7  # un dashboard est « nouveau » pendant 7 jours après sa première détection


def is_new(dashboard: Dashboard, now: float) -> bool:
    return dashboard.first_seen is not None and now - dashboard.first_seen <= NEW_WINDOW_DAYS * 86400


@dataclass(frozen=True)
class Change:
    """Modification détectée entre deux synchronisations."""
    kind: str   # added | renamed | removed
    title: str
    at: float   # horodatage Unix


@dataclass(frozen=True)
class SyncInfo:
    """État de la synchronisation avec Superset (partagé par la page Analytics et le chat)."""
    source: str = "catalog"          # "superset" : liste lue dans Superset ; "catalog" : repli utilisé par le chat
    synced_at: float | None = None   # dernière synchronisation réussie
    stale: bool = False              # la dernière tentative a échoué : la liste peut être obsolète
    changes: tuple[Change, ...] = () # ajouts / renommages / suppressions détectés depuis le démarrage


class DashboardCatalog:
    def __init__(self, dashboards: list[Dashboard]):
        keys = [d.key for d in dashboards]
        uuids = [d.uuid for d in dashboards]
        if len(set(keys)) != len(keys):
            raise ConfigurationError("dashboards.yaml : deux dashboards ont la même clé.")
        if len(set(uuids)) != len(uuids):
            raise ConfigurationError("dashboards.yaml : deux dashboards ont le même UUID.")
        self._by_key = {d.key: d for d in dashboards}

    def all(self) -> list[Dashboard]:
        return list(self._by_key.values())

    def get(self, key: str) -> Dashboard:
        try:
            return self._by_key[key]
        except KeyError:
            raise UnknownDashboard(key) from None

    @classmethod
    def from_file(cls, path: Path) -> "DashboardCatalog":
        try:
            raw = yaml.safe_load(Path(path).read_text(encoding="utf-8")) or {}
        except FileNotFoundError:
            raise ConfigurationError(f"Catalogue de dashboards introuvable : {path}") from None
        except yaml.YAMLError as exc:
            raise ConfigurationError(f"dashboards.yaml illisible : {exc}") from None

        items = raw.get("dashboards") or []
        if not isinstance(items, list):
            raise ConfigurationError("dashboards.yaml : « dashboards » doit être une liste.")
        return cls([_parse(item, i) for i, item in enumerate(items, start=1)])


def _parse(item, position: int) -> Dashboard:
    if not isinstance(item, dict):
        raise ConfigurationError(f"dashboards.yaml : l'entrée n°{position} est invalide.")
    key = str(item.get("key", "")).strip()
    title = str(item.get("title", "")).strip()
    raw_uuid = str(item.get("uuid", "")).strip()
    if not _KEY.match(key):
        raise ConfigurationError(
            f"dashboards.yaml : clé invalide « {key} » (minuscules, chiffres, - ou _, 2 à 31 caractères)."
        )
    try:
        normalized = str(uuid.UUID(raw_uuid))
    except ValueError:
        raise ConfigurationError(f"dashboards.yaml : UUID invalide pour « {key} ».") from None
    raw_keywords = item.get("keywords") or []
    if not isinstance(raw_keywords, list):
        raise ConfigurationError(f"dashboards.yaml : « keywords » de « {key} » doit être une liste.")
    keywords = tuple(str(k).strip() for k in raw_keywords if str(k).strip())
    # Titre écrit dans le YAML : il s'impose. Sans titre : le nom est lu dans Superset (la clé sert de repli).
    return Dashboard(key=key, title=title or key, uuid=normalized, fixed_title=bool(title),
                     description=str(item.get("description", "")).strip(), keywords=keywords)


_cache_lock = threading.Lock()
_cached: tuple[Path, int, DashboardCatalog] | None = None  # (fichier, date de modification, catalogue)


def get_catalog() -> DashboardCatalog:
    """Catalogue lu dans le YAML, relu automatiquement dès que le fichier change (pas de redémarrage).

    Si le fichier modifié est invalide, on garde le dernier catalogue valide et l'erreur est journalisée.
    """
    global _cached
    path = Path(get_settings().dashboards_path)
    with _cache_lock:
        try:
            mtime = path.stat().st_mtime_ns
        except OSError:
            mtime = -1
        if _cached and _cached[0] == path and _cached[1] == mtime:
            return _cached[2]
        try:
            catalog = DashboardCatalog.from_file(path)
        except ConfigurationError as exc:
            if _cached and _cached[0] == path:
                log.error("%s : fichier invalide, ancien catalogue conservé.", exc)
                return _cached[2]
            raise
        _cached = (path, mtime, catalog)
        return catalog


def clear_catalog_cache() -> None:
    global _cached
    with _cache_lock:
        _cached = None
