"""Modèles Pydantic des routes Superset (entrée / sortie)."""
from __future__ import annotations

from pydantic import BaseModel, Field


class DashboardOut(BaseModel):
    key: str
    title: str
    changed_on: str = ""
    description: str = ""
    available: bool = True
    tags: list[str] = []      # catégories (tags Superset)
    charts: list[str] = []    # contenu : graphiques du dashboard
    is_new: bool = False      # ajouté récemment dans Superset


class DashboardSyncOut(BaseModel):
    """État de la synchronisation avec Superset (la page Analytics avertit si la liste peut être périmée)."""
    source: str               # "superset" | "catalog" (repli : Superset n'a jamais répondu)
    synced_at: int | None = None  # dernière synchronisation réussie (horodatage Unix)
    stale: bool = False
    count: int = 0


class GuestTokenRequest(BaseModel):
    dashboard: str = Field(min_length=1, max_length=64)  # une CLÉ du catalogue, jamais un UUID ni une URL


class GuestTokenResponse(BaseModel):
    dashboard_key: str
    dashboard_id: str          # UUID d'intégration : demandé par le SDK Superset côté navigateur
    token: str                 # jeton invité : limité à ce dashboard, courte durée
    expires_at: int | None = None  # horodatage Unix : le navigateur renouvelle avant cette date
    superset_domain: str       # adresse de Superset vue par le navigateur
