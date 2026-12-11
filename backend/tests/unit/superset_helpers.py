"""Outils partagés par les tests Superset : faux serveur HTTP, client de test, écriture de dashboards.yaml."""
import httpx

from app.infrastructure.superset.client import SupersetClient

UUID_A = "b973604e-c78d-47ce-8fdf-876722c1aaed"
UUID_B = "7893e593-7f0c-481f-8326-8e2843abe736"
BASE = "http://superset.test"


def write_yaml(tmp_path, body):
    p = tmp_path / "dashboards.yaml"
    p.write_text(body, encoding="utf-8")
    return p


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
