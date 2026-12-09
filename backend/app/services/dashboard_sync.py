"""Synchronisation permanente de la liste des dashboards avec Apache Superset.

Superset est la source de vérité : tout dashboard publié ET intégrable (« Embed dashboard ») est détecté
automatiquement, avec son nom, ses catégories (tags) et son contenu (graphiques). Un ajout, un renommage ou
une suppression dans Superset est repris au plus tard après SYNC_TTL secondes, sans intervention ni redémarrage.

Fiabilité :
 - la liste est mise en cache SYNC_TTL secondes (les appels fréquents du chat et de la page ne chargent pas Superset) ;
 - si Superset est injoignable, on garde la DERNIÈRE liste connue, marquée « stale » (l'interface et le chat le disent) ;
   tant qu'aucune synchronisation n'a réussi, l'appelant se rabat sur config/dashboards.yaml ;
 - la date de première détection de chaque dashboard est conservée dans un petit fichier d'état
   (logs/dashboards_state.json) : « y a-t-il de nouveaux dashboards ? » reste juste après un redémarrage.
"""
from __future__ import annotations

import json
import logging
import os
import threading
import time
from collections import deque
from collections.abc import Callable
from dataclasses import replace

from app.core.config import get_settings
from app.core.errors import ConfigurationError, SupersetError
from app.domain.dashboard_catalog import Change, Dashboard, SyncInfo
from app.infrastructure.superset.client import SupersetClient

log = logging.getLogger("mhm.superset")

SYNC_TTL = 30.0    # secondes entre deux lectures de Superset (succès comme échec)
FORCE_GAP = 2.0    # garde-fou : une clé inconnue répétée ne doit pas saturer Superset
CHART_TTL = 600.0  # le contenu d'un dashboard sans date de modification connue est relu toutes les 10 min

_lock = threading.RLock()
_dashboards: list[Dashboard] | None = None  # dernière liste lue dans Superset (None : jamais réussi)
_synced_at: float | None = None
_attempt_at: float | None = None
_ok = False
_warned_not_configured = False  # l'absence de configuration n'est signalée qu'une fois (évite un message par minute)
_changes: deque[Change] = deque(maxlen=50)
_first_seen: dict[str, float | None] | None = None  # None : fichier d'état pas encore chargé / inexistant
_state_loaded = False
_charts: dict[str, tuple[str, float, tuple[str, ...]]] = {}  # uuid -> (changed_on, lu à, graphiques)


def auto_key(uuid: str) -> str:
    """Clé stable (ne change pas si le dashboard est renommé) pour un dashboard découvert dans Superset."""
    return "d-" + uuid.replace("-", "")[:12]


def clear() -> None:
    """Remet tout à zéro (tests)."""
    global _dashboards, _synced_at, _attempt_at, _ok, _first_seen, _state_loaded, _warned_not_configured
    with _lock:
        _dashboards, _synced_at, _attempt_at, _ok = None, None, None, False
        _warned_not_configured = False
        _first_seen, _state_loaded = None, False
        _changes.clear()
        _charts.clear()


def info() -> SyncInfo:
    with _lock:
        if _dashboards is None:
            return SyncInfo(source="catalog")
        return SyncInfo(source="superset", synced_at=_synced_at, stale=not _ok, changes=tuple(_changes))


def current(make_client: Callable[[], SupersetClient], *, force: bool = False) -> list[Dashboard] | None:
    """Dashboards actuels de Superset (liste en cache, relue si elle a plus de SYNC_TTL secondes).

    Retourne None tant qu'aucune synchronisation n'a réussi ; sinon la dernière liste connue.
    """
    global _dashboards, _synced_at, _attempt_at, _ok, _warned_not_configured
    with _lock:
        now = time.monotonic()
        # `force` (clé inconnue demandée) saute le cache, mais pas plus d'une lecture toutes les FORCE_GAP secondes
        gap = FORCE_GAP if force else SYNC_TTL
        if _attempt_at is not None and now - _attempt_at < gap:
            return _dashboards
        _attempt_at = now
        try:
            client = make_client()
            fresh = _build(client, client.list_embedded_dashboards(), now)
        except ConfigurationError as exc:
            _ok = False
            # WARNING la première fois (le chat n'affiche plus de note : c'est ici que l'exploitation le voit), puis DEBUG
            level = logging.DEBUG if _warned_not_configured else logging.WARNING
            _warned_not_configured = True
            log.log(level, "Synchronisation des dashboards impossible : %s "
                           "(la liste vient du catalogue local config/dashboards.yaml)", exc)
            return _dashboards
        except SupersetError as exc:
            _ok = False
            log.warning("Synchronisation des dashboards avec Superset échouée (%s) : %s",
                        type(exc).__name__, exc)
            return _dashboards
        _apply(fresh)
        _synced_at, _ok = time.time(), True
        return _dashboards


# ----- construction de la liste -------------------------------------------------------------
def _build(client: SupersetClient, rows: list[dict], now: float) -> list[Dashboard]:
    fresh: list[Dashboard] = []
    for row in rows:
        if row.get("published") is False:  # brouillon : pas encore publié par le data analyste
            continue
        uuid = row["uuid"]
        fresh.append(Dashboard(
            key=auto_key(uuid), title=row["title"], uuid=uuid,
            tags=tuple(row.get("tags") or ()), charts=_charts_of(client, row, now),
            changed_on=str(row.get("changed_on") or ""),
        ))
    return fresh


def _charts_of(client: SupersetClient, row: dict, now: float) -> tuple[str, ...]:
    uuid, changed_on = row["uuid"], row.get("changed_on", "")
    cached = _charts.get(uuid)
    if cached and cached[0] == changed_on and (changed_on or now - cached[1] < CHART_TTL):
        return cached[2]
    try:
        names = tuple(client.chart_names(row["id"]))
    except SupersetError as exc:  # le contenu est un « plus » : sa panne ne bloque pas la liste
        log.warning("Contenu du dashboard %s non lu (%s)", row.get("id"), type(exc).__name__)
        return cached[2] if cached else ()
    _charts[uuid] = (changed_on, now, names)
    return names


# ----- détection des changements ------------------------------------------------------------
def _apply(fresh: list[Dashboard]) -> None:
    """Compare avec la liste précédente, note les changements et la date de première détection."""
    global _dashboards, _first_seen
    wall = time.time()
    _load_state()
    previous = {d.uuid: d for d in _dashboards} if _dashboards is not None else None

    if previous is not None:  # pas à la toute première lecture : tout serait « ajouté »
        for d in fresh:
            old = previous.get(d.uuid)
            if old is None:
                _changes.append(Change("added", d.title, wall))
            elif old.title != d.title:
                _changes.append(Change("renamed", d.title, wall))
        live = {d.uuid for d in fresh}
        for uuid, old in previous.items():
            if uuid not in live:
                _changes.append(Change("removed", old.title, wall))

    known = _first_seen
    seen: dict[str, float | None] = {}
    stamped: list[Dashboard] = []
    for d in fresh:
        if known is None:            # tout premier lancement : situation de départ, rien n'est « nouveau »
            first = None
        elif d.uuid in known:
            first = known[d.uuid]
        else:                        # inconnu du fichier d'état : ajouté depuis la dernière fois
            first = wall
        seen[d.uuid] = first
        stamped.append(d if first is None else replace(d, first_seen=first))
    if seen != known:
        _first_seen = seen
        _save_state(seen)
    _dashboards = stamped


# ----- fichier d'état -----------------------------------------------------------------------
def _load_state() -> None:
    global _first_seen, _state_loaded
    if _state_loaded:
        return
    _state_loaded = True
    path = get_settings().dashboards_state_path
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
        _first_seen = {str(k): (float(v) if v is not None else None) for k, v in raw.items()}
    except FileNotFoundError:
        _first_seen = None
    except (OSError, ValueError, AttributeError, TypeError) as exc:
        log.warning("Fichier d'état des dashboards illisible (%s) : suivi des nouveautés repart de zéro.", exc)
        _first_seen = None


def _save_state(state: dict[str, float | None]) -> None:
    path = get_settings().dashboards_state_path
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(".tmp")
        tmp.write_text(json.dumps(state), encoding="utf-8")
        os.replace(tmp, path)
    except OSError as exc:
        log.warning("Impossible d'écrire le fichier d'état des dashboards : %s", exc)
