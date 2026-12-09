"""Accès aux dashboards Superset : catalogue + jeton invité limité à un seul dashboard.

Ce service ne vérifie PAS le rôle de l'utilisateur : c'est le travail de la route
(`require_role("admin")`, étape suivante). Il vérifie en revanche que la clé existe dans le catalogue.
"""
from __future__ import annotations

from dataclasses import dataclass, replace
from functools import lru_cache

import jwt

from app.core.config import get_settings
from app.core.errors import ConfigurationError, SupersetUnavailable
from app.core.security import Principal
from app.domain.dashboard_catalog import Dashboard, SyncInfo, UnknownDashboard, get_catalog
from app.infrastructure.superset.client import SupersetClient
from app.services import dashboard_sync

__all__ = ["GuestAccess", "UnknownDashboard", "clear_sync_cache", "create_guest_access", "list_dashboards",
           "sync_info"]


@dataclass(frozen=True)
class GuestAccess:
    dashboard: Dashboard
    token: str
    expires_at: int | None  # horodatage Unix lu dans le jeton (pour que le navigateur le renouvelle)


@lru_cache(maxsize=1)
def get_client() -> SupersetClient:
    s = get_settings()
    return SupersetClient(s.superset_url, s.superset_username, s.superset_password, timeout=s.superset_timeout)


def clear_sync_cache() -> None:
    dashboard_sync.clear()


def sync_info() -> SyncInfo:
    """État de la synchronisation (sans appel à Superset) : source, dernière synchro, liste périmée ?"""
    return dashboard_sync.info()


def list_dashboards(*, sync: bool = True, client: SupersetClient | None = None,
                    force: bool = False, fallback: bool = True,
                    respect_title_overrides: bool = True) -> list[Dashboard]:
    """Dashboards disponibles = ceux de Superset (publiés et intégrables), détectés automatiquement.

    config/dashboards.yaml n'est qu'une SURCHARGE facultative, associée par UUID : clé lisible, titre, description
    et mots-clés du chat. Un dashboard supprimé dans Superset disparaît, même s'il est dans le YAML.
    Le repli YAML et les titres imposés peuvent être désactivés pour refléter strictement la source Superset.
    """
    overrides, error = None, None
    try:
        overrides = get_catalog().all()
    except ConfigurationError as exc:
        error = exc
    live = dashboard_sync.current(lambda: client or get_client(), force=force) if sync else None
    if live is None:
        if fallback and overrides is not None:
            return overrides
        if error is not None and fallback:
            raise error
        raise SupersetUnavailable("La liste des dashboards Superset n'est pas encore disponible.")

    by_uuid = {o.uuid: o for o in overrides or []}
    order = {o.uuid: i for i, o in enumerate(overrides or [])}
    merged: list[Dashboard] = []
    for d in live:
        o = by_uuid.get(d.uuid)
        if o is not None:
            d = replace(d, key=o.key, description=o.description, keywords=o.keywords, fixed_title=o.fixed_title,
                        title=o.title if o.fixed_title and respect_title_overrides else d.title)
        merged.append(d)
    merged.sort(key=lambda d: (order.get(d.uuid, len(order)), d.title.casefold()))
    seen: set[str] = set()
    return [d for d in merged if not (d.key in seen or seen.add(d.key))]  # clés uniques


def _expiry(token: str) -> int | None:
    """Lit la date d'expiration du jeton SANS vérifier sa signature (information d'affichage seulement)."""
    try:
        exp = jwt.decode(token, options={"verify_signature": False}).get("exp")
        return int(exp) if exp is not None else None
    except (jwt.PyJWTError, ValueError, TypeError):
        return None


def create_guest_access(key: str, principal: Principal, *, client: SupersetClient | None = None) -> GuestAccess:
    """Jeton invité pour le dashboard `key`. Lève UnknownDashboard si la clé n'est pas au catalogue."""
    dashboard = _find(key, client)
    token = (client or get_client()).guest_token(
        dashboard.uuid, username=principal.user, first_name=principal.name or "", last_name="",
    )
    return GuestAccess(dashboard=dashboard, token=token, expires_at=_expiry(token))


def _find(key: str, client: SupersetClient | None) -> Dashboard:
    for forced in (False, True):  # la liste est peut-être en retard (dashboard tout juste publié) : un essai de plus
        for d in list_dashboards(client=client, force=forced):
            if d.key == key:
                return d
    raise UnknownDashboard(key)
