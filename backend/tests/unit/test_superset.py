"""Tests du catalogue de dashboards, du client Superset (faux serveur HTTP) et du service."""
import json
import time

import httpx
import jwt
import pytest
from superset_helpers import (  # noqa: F401
    BASE,
    UUID_A,
    UUID_B,
    FakeSuperset,
    make_client,
    write_yaml,
)

from app.core.errors import (
    ConfigurationError,
    SupersetAuthError,
    SupersetRejected,
    SupersetUnavailable,
)
from app.core.security import Principal
from app.domain.dashboard_catalog import (
    DashboardCatalog,
    UnknownDashboard,
)
from app.infrastructure.superset.client import SupersetClient
from app.services import superset_service

# ----- Catalogue ----------------------------------------------------------------------------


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
