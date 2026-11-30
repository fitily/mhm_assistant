"""Client HTTP minimal pour l'API de Superset : uniquement ce dont on a besoin (jeton invité).

Fonctionnement : le backend se connecte à Superset avec un compte technique (moindre privilège),
puis demande un « guest token » limité à UN dashboard et de courte durée (réglé côté Superset,
GUEST_TOKEN_JWT_EXP_SECONDS). C'est ce jeton, et lui seul, qui part vers le navigateur.

Sécurité : ni mot de passe ni jeton n'apparaissent dans les messages d'erreur ou les journaux.
"""
from __future__ import annotations

import threading
import time
from collections.abc import Iterable

import httpx

from app.core.errors import (
    ConfigurationError,
    SupersetAuthError,
    SupersetRejected,
    SupersetUnavailable,
)

PAGE_SIZE = 100
# colonnes demandées à Superset, de la plus riche à la plus sobre (selon la version et les options activées)
COLUMN_SETS = (
    "id,dashboard_title,published,changed_on_utc,tags.name",
    "id,dashboard_title,published,changed_on_utc",
    "id,dashboard_title",
)
MAX_PAGES = 20  # garde-fou : 2000 dashboards au plus
ACCESS_TOKEN_TTL = 600.0  # on réutilise la connexion ~10 min (le jeton d'accès Superset dure 15 min)


class _Unauthorized(Exception):
    """Jeton d'accès expiré ou invalide : une nouvelle connexion peut régler le problème."""


class SupersetClient:
    def __init__(self, base_url: str, username: str, password: str, *, timeout: float = 10.0,
                 transport: httpx.BaseTransport | None = None):
        if not (base_url and username and password):
            raise ConfigurationError(
                "Superset n'est pas configuré : renseigner SUPERSET_URL, SUPERSET_USERNAME "
                "et SUPERSET_PASSWORD dans le fichier .env."
            )
        self._base_url = base_url.rstrip("/")
        self._username = username
        self._password = password
        self._timeout = timeout
        self._transport = transport
        self._access_token: str | None = None
        self._access_at = 0.0
        self._lock = threading.Lock()

    # ----- API publique -----------------------------------------------------------------------
    def guest_token(self, dashboard_uuid: str, *, username: str, first_name: str = "",
                    last_name: str = "") -> str:
        """Jeton invité valable pour ce seul dashboard. Une reconnexion automatique est tentée une fois."""
        for attempt in (1, 2):
            access = self._access(force=attempt == 2)
            try:
                return self._request_guest_token(access, dashboard_uuid, username, first_name, last_name)
            except _Unauthorized:
                self._forget()
        raise SupersetAuthError("Superset refuse la connexion du compte technique du backend.")

    def list_embedded_dashboards(self) -> list[dict]:
        """Tous les dashboards visibles par le compte technique ET intégrables (« Embed dashboard »).

        Chaque élément : {id, uuid (intégration, minuscules), title, published (bool|None), changed_on, tags}.
        Une reconnexion automatique est tentée une fois.
        """
        for attempt in (1, 2):
            access = self._access(force=attempt == 2)
            try:
                return self._request_dashboards(access)
            except _Unauthorized:
                self._forget()
        raise SupersetAuthError("Superset refuse la connexion du compte technique du backend.")

    def chart_names(self, dashboard_id: int) -> list[str]:
        """Noms des graphiques d'un dashboard (son « contenu »)."""
        for attempt in (1, 2):
            access = self._access(force=attempt == 2)
            try:
                return self._request_chart_names(access, dashboard_id)
            except _Unauthorized:
                self._forget()
        raise SupersetAuthError("Superset refuse la connexion du compte technique du backend.")

    def dashboard_titles(self, embedded_uuids: Iterable[str]) -> dict[str, str]:
        """{uuid d'intégration en minuscules: nom actuel} pour les UUID demandés (absent : non visible)."""
        wanted = {str(u).lower() for u in embedded_uuids}
        return {d["uuid"]: d["title"] for d in self.list_embedded_dashboards() if d["uuid"] in wanted}

    # ----- Connexion --------------------------------------------------------------------------
    def _access(self, *, force: bool = False) -> str:
        with self._lock:
            fresh = self._access_token and (time.monotonic() - self._access_at) < ACCESS_TOKEN_TTL
            if force or not fresh:
                self._access_token = self._login()
                self._access_at = time.monotonic()
            return self._access_token

    def _forget(self) -> None:
        with self._lock:
            self._access_token = None

    def _client(self) -> httpx.Client:
        return httpx.Client(base_url=self._base_url, timeout=self._timeout, transport=self._transport)

    def _login(self) -> str:
        body = {"username": self._username, "password": self._password, "provider": "db", "refresh": False}
        with self._client() as http:
            resp = self._send(http, "POST", "/api/v1/security/login", json=body)
        if resp.status_code in (400, 401, 403, 422):
            raise SupersetAuthError("Superset refuse les identifiants du compte technique du backend.")
        self._raise_for_server(resp)
        token = _json(resp).get("access_token")
        if not token:
            raise SupersetUnavailable("Réponse de connexion Superset inattendue.")
        return token

    # ----- Jeton invité -----------------------------------------------------------------------
    def _request_guest_token(self, access: str, dashboard_uuid: str, username: str,
                             first_name: str, last_name: str) -> str:
        auth = {"Authorization": f"Bearer {access}"}
        with self._client() as http:  # même session pour le jeton CSRF et la demande qui suit
            csrf_resp = self._send(http, "GET", "/api/v1/security/csrf_token/", headers=auth)
            self._check(csrf_resp, "obtenir le jeton CSRF")
            csrf = _json(csrf_resp).get("result")
            if not csrf:
                raise SupersetUnavailable("Réponse CSRF Superset inattendue.")

            payload = {
                "user": {"username": username, "first_name": first_name, "last_name": last_name},
                "resources": [{"type": "dashboard", "id": dashboard_uuid}],
                "rls": [],
            }
            headers = {**auth, "X-CSRFToken": csrf, "Referer": self._base_url}
            resp = self._send(http, "POST", "/api/v1/security/guest_token/", json=payload, headers=headers)
            self._check(resp, "créer le jeton invité")

        token = _json(resp).get("token")
        if not token:
            raise SupersetUnavailable("Réponse de jeton invité Superset inattendue.")
        return token

    # ----- Liste des dashboards ---------------------------------------------------------------
    def _request_dashboards(self, access: str) -> list[dict]:
        """Liste les dashboards (id, titre, ...), puis lit l'UUID d'intégration de chacun pour faire le lien."""
        auth = {"Authorization": f"Bearer {access}"}
        found: list[dict] = []
        level = 0  # colonnes demandées ; on en demande moins si cette version de Superset les refuse
        with self._client() as http:
            for page in range(MAX_PAGES):
                while True:
                    rison = f"(columns:!({COLUMN_SETS[level]}),page:{page},page_size:{PAGE_SIZE})"
                    resp = self._send(http, "GET", "/api/v1/dashboard/", params={"q": rison}, headers=auth)
                    if resp.status_code in (400, 422) and level < len(COLUMN_SETS) - 1:
                        level += 1
                        continue
                    break
                self._check(resp, "lister les dashboards")
                rows = _json(resp).get("result") or []
                for row in rows:
                    if not isinstance(row, dict) or row.get("id") is None:
                        continue
                    emb = self._send(http, "GET", f"/api/v1/dashboard/{row['id']}/embedded", headers=auth)
                    if emb.status_code == 404:  # dashboard sans intégration : inutilisable ici
                        continue
                    self._check(emb, "lire l'intégration d'un dashboard")
                    result = _json(emb).get("result")
                    uuid = str(result.get("uuid", "")).lower() if isinstance(result, dict) else ""
                    title = str(row.get("dashboard_title") or "").strip()
                    if not (uuid and title):
                        continue
                    tags = [t.get("name") for t in (row.get("tags") or []) if isinstance(t, dict)]
                    found.append({
                        "id": row["id"], "uuid": uuid, "title": title,
                        "published": row.get("published") if isinstance(row.get("published"), bool) else None,
                        "changed_on": str(row.get("changed_on_utc") or ""),
                        # les étiquettes automatiques de Superset (« type:dashboard », « owner:1 »...) contiennent « : »
                        "tags": [str(t).strip() for t in tags if t and ":" not in str(t)],
                    })
                if len(rows) < PAGE_SIZE:
                    break
        return found

    def _request_chart_names(self, access: str, dashboard_id: int) -> list[str]:
        with self._client() as http:
            resp = self._send(http, "GET", f"/api/v1/dashboard/{dashboard_id}/charts",
                              headers={"Authorization": f"Bearer {access}"})
        self._check(resp, "lister les graphiques d'un dashboard")
        names: list[str] = []
        for chart in _json(resp).get("result") or []:
            name = str(chart.get("slice_name") or "").strip() if isinstance(chart, dict) else ""
            if name and name not in names:
                names.append(name)
        return names

    # ----- Utilitaires ------------------------------------------------------------------------
    @staticmethod
    def _send(http: httpx.Client, method: str, url: str, **kwargs) -> httpx.Response:
        try:
            return http.request(method, url, **kwargs)
        except httpx.TimeoutException:
            raise SupersetUnavailable("Superset ne répond pas (délai dépassé).") from None
        except httpx.HTTPError:
            raise SupersetUnavailable("Superset est injoignable.") from None

    @staticmethod
    def _raise_for_server(resp: httpx.Response) -> None:
        if resp.status_code >= 500:
            raise SupersetUnavailable(f"Superset a renvoyé une erreur serveur ({resp.status_code}).")

    def _check(self, resp: httpx.Response, action: str) -> None:
        if resp.status_code == 401:
            raise _Unauthorized
        if resp.status_code == 403:
            raise SupersetAuthError(f"Le compte technique n'a pas le droit de {action}.")
        if resp.status_code in (400, 404, 422):
            raise SupersetRejected(f"Superset a refusé de {action} (code {resp.status_code}).")
        self._raise_for_server(resp)
        if resp.status_code >= 400:
            raise SupersetRejected(f"Superset a refusé de {action} (code {resp.status_code}).")


def _json(resp: httpx.Response) -> dict:
    try:
        data = resp.json()
    except ValueError:
        return {}
    return data if isinstance(data, dict) else {}
