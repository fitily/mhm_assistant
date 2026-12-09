"""Tests du catalogue de dashboards, du client Superset (faux serveur HTTP) et du service."""
import json
import time

import httpx
import jwt
import pytest

from app.core.errors import (
    ConfigurationError,
    SupersetAuthError,
    SupersetRejected,
    SupersetUnavailable,
)
from app.core.security import Principal
from app.domain.dashboard_catalog import Dashboard, DashboardCatalog, UnknownDashboard, clear_catalog_cache, get_catalog
from app.infrastructure.superset.client import SupersetClient
from app.services import dashboard_sync, superset_service

UUID_A = "b973604e-c78d-47ce-8fdf-876722c1aaed"
UUID_B = "7893e593-7f0c-481f-8326-8e2843abe736"
BASE = "http://superset.test"


# ----- Catalogue ----------------------------------------------------------------------------
def write_yaml(tmp_path, body):
    p = tmp_path / "dashboards.yaml"
    p.write_text(body, encoding="utf-8")
    return p


def test_catalog_loads_and_looks_up_by_key(tmp_path):
    cat = DashboardCatalog.from_file(write_yaml(tmp_path, f"""
dashboards:
  - {{key: visite, title: Visites, uuid: "{UUID_A.upper()}"}}
  - {{key: medicale, title: Médical, uuid: {UUID_B}}}
"""))
    assert [d.key for d in cat.all()] == ["visite", "medicale"]
    assert cat.get("visite").uuid == UUID_A  # UUID normalisé en minuscules


def test_catalog_rejects_unknown_key(tmp_path):
    cat = DashboardCatalog.from_file(write_yaml(tmp_path, f"dashboards:\n  - {{key: visite, title: V, uuid: {UUID_A}}}\n"))
    with pytest.raises(UnknownDashboard):
        cat.get("../etc/passwd")


@pytest.mark.parametrize("entry", [
    "{key: Visite, title: V, uuid: %s}" % UUID_A,        # majuscule interdite
    "{key: visite, title: V, uuid: pas-un-uuid}",        # UUID invalide
])
def test_catalog_rejects_invalid_entries(tmp_path, entry):
    with pytest.raises(ConfigurationError):
        DashboardCatalog.from_file(write_yaml(tmp_path, f"dashboards:\n  - {entry}\n"))


def test_catalog_rejects_duplicates(tmp_path):
    body = f"dashboards:\n  - {{key: a1, title: A, uuid: {UUID_A}}}\n  - {{key: a1, title: B, uuid: {UUID_B}}}\n"
    with pytest.raises(ConfigurationError):
        DashboardCatalog.from_file(write_yaml(tmp_path, body))


def test_catalog_missing_file(tmp_path):
    with pytest.raises(ConfigurationError):
        DashboardCatalog.from_file(tmp_path / "absent.yaml")


def test_shipped_catalog_is_valid():
    from app.core.config import get_settings
    cat = DashboardCatalog.from_file(get_settings().dashboards_path)
    assert {"visite", "medicale"} <= {d.key for d in cat.all()}


# ----- Client -------------------------------------------------------------------------------
class FakeSuperset:
    """Imite les 3 appels de Superset et garde une trace des requêtes reçues."""

    def __init__(self, *, login=200, csrf=200, guest=200, valid_token="ACCESS"):
        self.codes = {"login": login, "csrf": csrf, "guest": guest}
        self.valid_token = valid_token
        self.calls: list[httpx.Request] = []
        self.logins = 0

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.calls.append(request)
        path = request.url.path
        if path.endswith("/security/login"):
            self.logins += 1
            code = self.codes["login"]
            return httpx.Response(code, json={"access_token": self.valid_token} if code == 200 else {"message": "x"})
        if request.headers.get("authorization") != f"Bearer {self.valid_token}":
            return httpx.Response(401, json={"msg": "expired"})
        if path.endswith("/csrf_token/"):
            code = self.codes["csrf"]
            return httpx.Response(code, json={"result": "CSRF"} if code == 200 else {})
        if path.endswith("/guest_token/"):
            code = self.codes["guest"]
            return httpx.Response(code, json={"token": "GUEST"} if code == 200 else {"message": "nope"})
        return httpx.Response(404)


def make_client(fake, **kw):
    return SupersetClient(BASE, "svc", "secret-pw", transport=httpx.MockTransport(fake), **kw)


def test_guest_token_happy_path_and_request_shape():
    fake = FakeSuperset()
    token = make_client(fake).guest_token(UUID_A, username="admin@mhm.org", first_name="Fitily")
    assert token == "GUEST"
    login, _, post = fake.calls
    assert json.loads(login.content)["provider"] == "db"
    body = json.loads(post.content)
    assert body["resources"] == [{"type": "dashboard", "id": UUID_A}]  # un seul dashboard
    assert body["rls"] == []
    assert body["user"]["username"] == "admin@mhm.org"
    assert post.headers["x-csrftoken"] == "CSRF"


def test_access_token_is_reused_between_calls():
    fake = FakeSuperset()
    client = make_client(fake)
    client.guest_token(UUID_A, username="u")
    client.guest_token(UUID_B, username="u")
    assert fake.logins == 1


def test_relogin_once_when_access_token_expired():
    fake = FakeSuperset()
    client = make_client(fake)
    client._access_token, client._access_at = "OLD", time.monotonic()  # jeton périmé côté Superset
    assert client.guest_token(UUID_A, username="u") == "GUEST"
    assert fake.logins == 1


def test_wrong_backend_credentials():
    with pytest.raises(SupersetAuthError):
        make_client(FakeSuperset(login=401)).guest_token(UUID_A, username="u")


def test_insufficient_rights_on_guest_token():
    with pytest.raises(SupersetAuthError):
        make_client(FakeSuperset(guest=403)).guest_token(UUID_A, username="u")


def test_unknown_dashboard_is_rejected():
    with pytest.raises(SupersetRejected):
        make_client(FakeSuperset(guest=400)).guest_token(UUID_A, username="u")


def test_server_error_means_unavailable():
    with pytest.raises(SupersetUnavailable):
        make_client(FakeSuperset(login=503)).guest_token(UUID_A, username="u")


def test_network_failure_means_unavailable_and_leaks_nothing():
    def boom(request):
        raise httpx.ConnectError("refused on http://superset.test with secret-pw")

    with pytest.raises(SupersetUnavailable) as exc:
        SupersetClient(BASE, "svc", "secret-pw", transport=httpx.MockTransport(boom)).guest_token(UUID_A, username="u")
    assert "secret-pw" not in str(exc.value)


def test_timeout_means_unavailable():
    def slow(request):
        raise httpx.ReadTimeout("slow")

    with pytest.raises(SupersetUnavailable):
        SupersetClient(BASE, "svc", "pw", transport=httpx.MockTransport(slow)).guest_token(UUID_A, username="u")


@pytest.mark.parametrize("args", [("", "svc", "pw"), (BASE, "", "pw"), (BASE, "svc", "")])
def test_client_requires_configuration(args):
    with pytest.raises(ConfigurationError):
        SupersetClient(*args)


# ----- Service ------------------------------------------------------------------------------
class StubClient:
    def __init__(self, token):
        self.token, self.seen = token, None

    def guest_token(self, uuid, **kw):
        self.seen = (uuid, kw)
        return self.token

    def list_embedded_dashboards(self):
        raise SupersetUnavailable("pas de synchronisation dans ce test")


def test_service_returns_dashboard_token_and_expiry():
    exp = int(time.time()) + 300
    stub = StubClient(jwt.encode({"exp": exp}, "k" * 40, algorithm="HS256"))
    access = superset_service.create_guest_access("visite", Principal("a@mhm.org", "admin", "Ada"), client=stub)
    assert access.dashboard.key == "visite"
    assert access.expires_at == exp
    assert stub.seen[0] == UUID_A
    assert stub.seen[1]["username"] == "a@mhm.org"


def test_service_tolerates_opaque_token():
    access = superset_service.create_guest_access("medicale", Principal("a@mhm.org", "admin"), client=StubClient("opaque"))
    assert access.expires_at is None


def test_service_refuses_key_outside_catalog_without_calling_superset():
    stub = StubClient("x")
    with pytest.raises(UnknownDashboard):
        superset_service.create_guest_access("inconnu", Principal("a@mhm.org", "admin"), client=stub)
    assert stub.seen is None


# ----- Synchronisation automatique avec Superset ---------------------------------------------
class FakeSupersetDashboards:
    """Faux Superset : liste des dashboards + UUID d'intégration + graphiques de chacun."""

    def __init__(self, dashboards, *, list_code=200, rich_columns=True):
        # {id: (titre, uuid d'intégration ou None, publié, [graphiques], [tags])}
        self.dashboards = dashboards
        self.list_code = list_code
        self.rich_columns = rich_columns
        self.calls: list[httpx.Request] = []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.calls.append(request)
        path = request.url.path
        if path.endswith("/security/login"):
            return httpx.Response(200, json={"access_token": "ACCESS"})
        if path == "/api/v1/dashboard/":
            if self.list_code != 200:
                return httpx.Response(self.list_code, json={})
            if not self.rich_columns and "tags.name" in request.url.params["q"]:
                return httpx.Response(400, json={"message": "unknown column"})
            rows = [{"id": i, "dashboard_title": d[0], "published": d[2], "changed_on_utc": "2026-11-27T10:00:00",
                     "tags": [{"name": t} for t in d[4]]} for i, d in self.dashboards.items()]
            return httpx.Response(200, json={"result": rows, "count": len(rows)})
        if path.endswith("/embedded"):
            emb = self.dashboards[int(path.split("/")[-2])][1]
            return httpx.Response(200, json={"result": {"uuid": emb}}) if emb else httpx.Response(404, json={})
        if path.endswith("/charts"):
            charts = self.dashboards[int(path.split("/")[-2])][3]
            return httpx.Response(200, json={"result": [{"slice_name": c} for c in charts]})
        return httpx.Response(404)


def test_client_lists_embedded_dashboards_with_tags_and_ignores_the_rest():
    fake = FakeSupersetDashboards({
        1: ("AI-assistant-dashboard", UUID_A.upper(), True, [], ["Visites", "type:dashboard"]),
        2: ("Pas intégré", None, True, [], []),
        3: ("HMH_Medical_Dashboard", UUID_B, True, [], [])})
    rows = make_client(fake).list_embedded_dashboards()
    assert [(r["title"], r["uuid"], r["tags"]) for r in rows] == [
        ("AI-assistant-dashboard", UUID_A, ["Visites"]),   # UUID normalisé, tag automatique ignoré
        ("HMH_Medical_Dashboard", UUID_B, [])]
    assert rows[0]["changed_on"] == "2026-11-27T10:00:00"


def test_client_falls_back_to_fewer_columns_on_older_superset():
    fake = FakeSupersetDashboards({1: ("A", UUID_A, True, [], [])}, rich_columns=False)
    assert [r["title"] for r in make_client(fake).list_embedded_dashboards()] == ["A"]


def test_client_titles_rights_error():
    with pytest.raises(SupersetAuthError):
        make_client(FakeSupersetDashboards({}, list_code=403)).list_embedded_dashboards()


@pytest.fixture
def fresh_cache(monkeypatch, tmp_path):
    from app.core.config import get_settings
    monkeypatch.setenv("DASHBOARDS_STATE_FILE", str(tmp_path / "state.json"))
    monkeypatch.setattr(dashboard_sync, "FORCE_GAP", 0.0)  # les tests enchaînent les synchronisations forcées
    get_settings.cache_clear()
    superset_service.clear_sync_cache()
    clear_catalog_cache()
    yield
    superset_service.clear_sync_cache()
    get_settings.cache_clear()


class FakeSource:
    """Client de service : ce que Superset répond « maintenant » (on le modifie entre deux synchronisations)."""

    def __init__(self, rows=None, error=None):
        self.rows, self.error = rows or [], error

    def list_embedded_dashboards(self):
        if self.error:
            raise self.error
        return self.rows

    def chart_names(self, dashboard_id):
        return [f"Graphique {dashboard_id}"]


def row(i, title, uuid, **kw):
    return {"id": i, "uuid": uuid, "title": title, "published": True, "changed_on": "t1", "tags": [], **kw}


def sync(source, **kw):
    return superset_service.list_dashboards(client=source, force=True, **kw)


def test_new_dashboard_published_in_superset_appears_without_any_config(fresh_cache, monkeypatch):
    monkeypatch.setattr(superset_service, "get_catalog", lambda: DashboardCatalog([]))  # aucun YAML
    source = FakeSource([row(1, "Premier", UUID_A, tags=["Visites"])])
    first = sync(source)
    assert [d.title for d in first] == ["Premier"] and first[0].tags == ("Visites",)
    assert first[0].charts == ("Graphique 1",) and first[0].key.startswith("d-")
    source.rows.append(row(2, "Second", UUID_B))                       # le data analyste publie un dashboard
    assert [d.title for d in sync(source)] == ["Premier", "Second"]
    new = {d.title: d.first_seen for d in sync(source)}
    assert new["Premier"] is None and new["Second"] is not None        # « nouveau » : seulement le second
    assert [(c.kind, c.title) for c in superset_service.sync_info().changes] == [("added", "Second")]


def test_rename_and_delete_in_superset_are_followed(fresh_cache, monkeypatch):
    monkeypatch.setattr(superset_service, "get_catalog", lambda: DashboardCatalog([]))
    source = FakeSource([row(1, "Ancien nom", UUID_A), row(2, "Autre", UUID_B)])
    key = sync(source)[0].key
    source.rows = [row(1, "Nouveau nom", UUID_A, changed_on="t2")]     # renommé + l'autre supprimé
    result = sync(source)
    assert [(d.key, d.title) for d in result] == [(key, "Nouveau nom")]  # la clé ne change pas au renommage
    assert result[0].changed_on == "t2"
    assert {(c.kind, c.title) for c in superset_service.sync_info().changes} == {
        ("renamed", "Nouveau nom"), ("removed", "Autre")}


def test_unpublished_dashboards_are_not_shown(fresh_cache, monkeypatch):
    monkeypatch.setattr(superset_service, "get_catalog", lambda: DashboardCatalog([]))
    assert sync(FakeSource([row(1, "Brouillon", UUID_A, published=False)])) == []


def test_yaml_is_an_optional_override_matched_by_uuid(fresh_cache, monkeypatch):
    monkeypatch.setattr(superset_service, "get_catalog", lambda: DashboardCatalog([
        Dashboard("visite", "Mon titre", UUID_A, "Desc", ("visites",), fixed_title=True),
        Dashboard("fantome", "Supprimé de Superset", UUID_B, fixed_title=True)]))
    result = sync(FakeSource([row(1, "Nom Superset", UUID_A)]))
    assert [(d.key, d.title, d.description, d.keywords) for d in result] == [
        ("visite", "Mon titre", "Desc", ("visites",))]                 # surcharge ; le fantôme disparaît


def test_superset_down_keeps_last_known_list_and_flags_it(fresh_cache, monkeypatch):
    monkeypatch.setattr(superset_service, "get_catalog", lambda: DashboardCatalog([]))
    source = FakeSource([row(1, "Premier", UUID_A)])
    sync(source)
    source.error = SupersetUnavailable("down")
    assert [d.title for d in sync(source)] == ["Premier"]              # pas de liste vide ni inventée
    info = superset_service.sync_info()
    assert info.source == "superset" and info.stale and info.synced_at is not None
    source.error = None
    sync(source)
    assert not superset_service.sync_info().stale                       # rétabli dès que Superset répond


def test_never_synced_falls_back_to_yaml_catalog(fresh_cache):
    result = sync(FakeSource(error=SupersetUnavailable("down")))
    assert [d.key for d in result] == ["visite", "medicale"]
    assert superset_service.sync_info().source == "catalog"


def test_live_only_list_does_not_depend_on_yaml_fallback(fresh_cache):
    with pytest.raises(SupersetUnavailable):
        superset_service.list_dashboards(
            client=FakeSource(error=SupersetUnavailable("down")), fallback=False, respect_title_overrides=False,
        )


def test_first_seen_survives_a_restart(fresh_cache, monkeypatch):
    monkeypatch.setattr(superset_service, "get_catalog", lambda: DashboardCatalog([]))
    source = FakeSource([row(1, "Premier", UUID_A)])
    sync(source)
    source.rows.append(row(2, "Second", UUID_B))
    stamp = sync(source)[1].first_seen
    superset_service.clear_sync_cache()                                 # « redémarrage » : fichier d'état conservé
    assert sync(source)[1].first_seen == stamp


def test_guest_token_works_for_a_dashboard_discovered_in_superset(fresh_cache, monkeypatch):
    monkeypatch.setattr(superset_service, "get_catalog", lambda: DashboardCatalog([]))
    source = FakeSource([row(1, "Premier", UUID_A)])
    source.guest_token = lambda uuid, **kw: "GUEST"
    key = sync(source)[0].key
    access = superset_service.create_guest_access(key, Principal("a@mhm.org", "admin"), client=source)
    assert access.dashboard.uuid == UUID_A and access.token == "GUEST"
    with pytest.raises(UnknownDashboard):
        superset_service.create_guest_access("d-inconnu", Principal("a@mhm.org", "admin"), client=source)


def test_missing_superset_configuration_is_logged_as_a_warning_once(fresh_cache, caplog):
    """Le chat n'affiche plus de note : l'exploitation voit l'absence de configuration dans les journaux, une seule fois."""
    import logging

    def not_configured():
        raise ConfigurationError("Superset n'est pas configuré")

    with caplog.at_level(logging.DEBUG, logger="mhm.superset"):
        for _ in range(3):
            dashboard_sync.current(not_configured, force=True)

    records = [r for r in caplog.records if "Synchronisation des dashboards impossible" in r.getMessage()]
    assert [r.levelno for r in records] == [logging.WARNING, logging.DEBUG, logging.DEBUG]


def test_without_sync_never_calls_superset(fresh_cache):
    source = FakeSource([row(1, "X", UUID_A)])
    assert [d.key for d in superset_service.list_dashboards(sync=False, client=source)] == ["visite", "medicale"]


# ----- dashboards.yaml : relu quand le fichier change ----------------------------------------
def test_catalog_reloads_when_yaml_changes(tmp_path, monkeypatch):
    from app.core.config import get_settings
    path = write_yaml(tmp_path, f"dashboards:\n  - {{key: visite, title: Ancien, uuid: {UUID_A}}}\n")
    monkeypatch.setenv("DASHBOARDS_FILE", str(path))
    get_settings.cache_clear()
    clear_catalog_cache()
    try:
        assert get_catalog().get("visite").title == "Ancien"
        path.write_text(f"dashboards:\n  - {{key: visite, title: Nouveau, uuid: {UUID_A}}}\n", encoding="utf-8")
        import os
        st = path.stat()
        os.utime(path, ns=(st.st_atime_ns, st.st_mtime_ns + 5_000_000_000))
        assert get_catalog().get("visite").title == "Nouveau"          # sans redémarrage
        path.write_text("dashboards: [oups", encoding="utf-8")
        os.utime(path, ns=(st.st_atime_ns, st.st_mtime_ns + 10_000_000_000))
        assert get_catalog().get("visite").title == "Nouveau"          # fichier cassé : dernier catalogue valide
    finally:
        get_settings.cache_clear()
        clear_catalog_cache()
