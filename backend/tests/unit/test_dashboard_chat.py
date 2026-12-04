"""Commandes de tableau de bord dans le chat : réservées à l'admin, sans IA, avec une action pour l'interface."""
import pytest
from fastapi.testclient import TestClient

from app.api.deps import current_principal
from app.core.config import get_settings
from app.core.errors import ConfigurationError
from app.core.security import Principal
from app.domain.models import AnswerResult
from app.main import create_app
from app.domain.dashboard_catalog import Dashboard
from app.services import chat_service, dashboard_sync, superset_service

UUID_A = "b973604e-c78d-47ce-8fdf-876722c1aaed"


@pytest.fixture(autouse=True)
def isolated(monkeypatch):
    """Ni LLM, ni base : si une commande de dashboard atteignait le routage normal, le test échouerait."""
    calls = {"audit": []}

    def boom(*a, **k):
        raise AssertionError("le routage normal ne doit pas être appelé pour une commande de dashboard")

    monkeypatch.setattr(chat_service, "audit", lambda *args: calls["audit"].append(args))
    superset_service.clear_sync_cache()
    # Pas d'appel à Superset : la liste vient du catalogue de repli (config/dashboards.yaml)
    monkeypatch.setattr(dashboard_sync, "current", lambda make_client, force=False: None)
    monkeypatch.setattr(chat_service.router, "route", boom)
    monkeypatch.setattr(chat_service.router, "rewrite_followup", boom)
    get_settings.cache_clear()
    yield calls
    get_settings.cache_clear()


def test_admin_opens_a_dashboard(isolated):
    result = chat_service.answer("Montre-moi le tableau de bord des visites", role="admin", user="a@mhm.org")
    assert result.mode == "DASHBOARD"
    assert result.action == {"type": "open_dashboard", "dashboard": "visite", "title": "Admission (visit) dashboard"}
    assert "Admission (visit) dashboard" in result.text
    assert UUID_A not in str(result.action)  # jamais d'UUID dans l'ordre envoyé à l'interface
    assert isolated["audit"][0][3] == "dashboard_open:visite"


def test_admin_switch_close_previous(isolated):
    assert chat_service.answer("Passe au dashboard médical", role="admin").action["dashboard"] == "medicale"
    assert chat_service.answer("Close the dashboard", role="admin").action == {"type": "close_dashboard"}
    assert chat_service.answer("Go back to the previous dashboard", role="admin").action == {"type": "previous_dashboard"}


def test_answer_follows_the_language_of_the_question():
    assert chat_service.answer("Show me the visits dashboard", role="admin").text.startswith("Opening")
    assert chat_service.answer("Ouvre le tableau de bord des visites", role="admin").text.startswith("J'ouvre")


def test_ambiguous_request_asks_without_action():
    result = chat_service.answer("Montre-moi un tableau de bord", role="admin")
    assert result.action is None
    assert "Admission (visit) dashboard" in result.text and "Medical dashboard" in result.text


def test_doctor_is_refused_and_gets_no_action(isolated):
    result = chat_service.answer("Ouvre le tableau de bord des visites", role="doctor", user="m@mhm.org")
    assert result.action is None
    assert "médecin" in result.text
    assert isolated["audit"][0][3] == "forbidden:DASHBOARD"


def test_unknown_role_is_refused():
    assert chat_service.answer("Open the visits dashboard", role="root").action is None


def test_statistical_question_about_dashboard_is_not_hijacked(monkeypatch):
    seen = {}
    monkeypatch.undo()  # retire les pièges : ici le routage normal DOIT être utilisé
    monkeypatch.setattr(chat_service, "audit", lambda *a: None)
    monkeypatch.setattr(chat_service.router, "route", lambda q, h=None: seen.setdefault("routed", q) and chat_service.router.Route("sql", q))
    monkeypatch.setattr(chat_service, "_tabular", lambda *a, **k: AnswerResult("Il y a 3 visites.", "SQL"))
    result = chat_service.answer("Combien de visites y a-t-il dans le tableau de bord ?", role="admin")
    assert "routed" in seen and result.mode == "SQL" and result.action is None


def test_forced_mode_skips_dashboard_detection(monkeypatch):
    monkeypatch.undo()
    monkeypatch.setattr(chat_service, "audit", lambda *a: None)
    monkeypatch.setattr(chat_service.router, "rewrite_followup", lambda q, h=None: q)
    monkeypatch.setattr(chat_service, "_tabular", lambda *a, **k: AnswerResult("Voici.", "SQL"))
    result = chat_service.answer("Ouvre le tableau de bord des visites", forced="SQL", role="admin")
    assert result.mode == "SQL" and result.action is None


def test_broken_catalog_never_breaks_the_chat(monkeypatch):
    def broken():
        raise ConfigurationError("illisible")
    monkeypatch.setattr(superset_service, "get_catalog", broken)
    assert chat_service._dashboard_command("Ouvre le dashboard", "fr", "admin") is None


# ----- API : l'action arrive bien dans la réponse JSON --------------------------------------
@pytest.mark.parametrize("role,has_action", [("admin", True), ("doctor", False)])
def test_api_returns_action_only_for_admin(role, has_action):
    app = create_app()
    app.dependency_overrides[current_principal] = lambda: Principal("u@mhm.org", role)
    r = TestClient(app).post("/v1/chat", json={"question": "Open the visits dashboard"})
    assert r.status_code == 200
    body = r.json()
    assert (body["action"] is not None) is has_action
    if has_action:
        assert body["action"]["dashboard"] == "visite" and body["mode"] == "DASHBOARD"


def test_how_many_dashboards_is_answered_from_the_catalog_not_sql():
    result = chat_service.answer("how many dashboard do you have there to show?", role="admin")
    assert result.mode == "DASHBOARD" and result.action is None
    assert "(2)" in result.text
    assert "Admission (visit) dashboard" in result.text and "Medical dashboard" in result.text


def test_short_phrase_uses_the_conversation_history():
    history = [("open the dashboard of medical", "Opening the “Medical dashboard” dashboard.")]
    result = chat_service.answer("go back to the previous one", role="admin", history=history)
    assert result.action == {"type": "previous_dashboard"}
    result = chat_service.answer("close it", role="admin", history=history)
    assert result.action == {"type": "close_dashboard"}


def test_short_phrase_without_dashboard_context_goes_to_normal_routing():
    with pytest.raises(AssertionError):  # le routage normal est appelé (boom du fixture)
        chat_service.answer("go back to the previous one", role="admin", history=[("Hello", "Hi")])


def test_who_are_you_has_a_fixed_correct_answer(isolated):
    admin = chat_service.answer("Who are you?", role="admin")
    assert admin.mode == "CHAT" and "iA'mbovo" in admin.text and "Boivo" not in admin.text
    assert "dashboard" in admin.text.lower() and "numerical" in admin.text
    doctor = chat_service.answer("Qui es-tu ?", role="doctor")
    assert "iA'mbovo" in doctor.text and "documents" in doctor.text and "tableau" not in doctor.text.lower()
    assert isolated["audit"][-1][3] == "identity"


def test_what_can_you_do_lists_only_the_rights_of_the_role():
    doctor = chat_service.answer("What can you do?", role="doctor")
    assert "documents" in doctor.text and "dashboard" not in doctor.text.lower()


def test_creating_a_dashboard_is_refused_honestly_and_lists_the_real_ones():
    q = "can you retrieve information from the database and generate for me a dashboard about the repartition of the patients by district"
    result = chat_service.answer(q, role="admin")
    assert result.mode == "DASHBOARD" and result.action is None
    assert result.text.startswith("I can't create a new dashboard")
    assert "Medical dashboard" in result.text and "HMH_Patients_Dashboard" not in result.text
    assert "Génère" not in result.text
    assert chat_service.answer("Crée un tableau de bord des patients", role="admin").text.startswith("Je ne peux pas créer")


@pytest.mark.parametrize("text", ["yes please", "Oui", "ok", "D'accord !", "Eny"])
def test_bare_confirmation_never_reaches_sql(text, isolated):
    history = [("How many female patients at MHM?", "29 695")]
    result = chat_service.answer(text, role="admin", history=history)
    assert result.mode == "CHAT" and result.sql is None
    assert isolated["audit"][-1][3] == "bare_confirmation"


@pytest.mark.parametrize("question", [
    "how to use you", "How do I use you?", "How can I use iA'mbovo?", "Comment t'utiliser ?",
    "Comment utiliser iA'mbovo ?", "Comment je peux vous utiliser", "mode d'emploi", "User guide",
])
def test_usage_guide_is_fixed_and_follows_the_role(question, isolated):
    admin = chat_service.answer(question, role="admin")
    assert admin.mode == "CHAT" and isolated["audit"][-1][3] == "usage_guide"
    assert "1." in admin.text and "dashboard" in admin.text.lower() or "tableau" in admin.text.lower()
    assert "source" in admin.text.lower()  # l'administrateur a aussi les documents (RAG), avec leurs sources
    doctor = chat_service.answer(question, role="doctor")
    assert "source" in doctor.text.lower() and "dashboard" not in doctor.text.lower() \
        and "tableau" not in doctor.text.lower()
    assert "clinical" in doctor.text or "clinique" in doctor.text


def test_usage_guide_language_and_numbering():
    fr = chat_service.answer("Comment t'utiliser ?", role="admin").text
    assert fr.startswith("Voici un petit guide") and "\n1. " in fr and "\n3. " in fr
    en = chat_service.answer("how to use you", role="doctor").text
    assert en.startswith("Here is a quick step-by-step guide") and "\n1. " in en and "\n3. " in en


@pytest.mark.parametrize("question", ["How to use SQL joins?", "Comment utiliser un garrot ?", "What are the symptoms of HIV?"])
def test_usage_guide_does_not_hijack_other_questions(question):
    with pytest.raises(AssertionError):
        chat_service.answer(question, role="doctor")


# ----- Liste synchronisée avec Superset : le chat répond d'après les données réellement synchronisées ------
def _synced(monkeypatch, dashboards, info):
    monkeypatch.setattr(dashboard_sync, "current", lambda make_client, force=False: dashboards)
    monkeypatch.setattr(dashboard_sync, "info", lambda: info)


def test_chat_counts_and_names_the_synced_dashboards_with_categories_and_content(monkeypatch):
    from app.domain.dashboard_catalog import SyncInfo
    _synced(monkeypatch, [
        Dashboard("d-aaa", "Tableau Paludisme", "11111111-1111-1111-1111-111111111111",
                  tags=("Santé publique",), charts=("Cas par district", "Tendance mensuelle")),
        Dashboard("d-bbb", "Tableau VIH", "22222222-2222-2222-2222-222222222222"),
        Dashboard("d-ccc", "Tableau Nutrition", "33333333-3333-3333-3333-333333333333")],
        SyncInfo("superset", synced_at=1.0))
    text = chat_service.answer("Combien de dashboards sont disponibles dans la page Analytics ?", role="admin").text
    assert "(3)" in text and "Tableau Paludisme" in text and "Tableau VIH" in text
    assert "Santé publique" in text and "Cas par district" in text      # catégories et contenu
    assert "Admission (visit) dashboard" not in text and "⚠️" not in text      # rien de codé en dur, liste à jour


def test_chat_warns_when_the_list_may_be_outdated(monkeypatch):
    from app.domain.dashboard_catalog import SyncInfo
    _synced(monkeypatch, [Dashboard("d-aaa", "Tableau VIH", "22222222-2222-2222-2222-222222222222")],
            SyncInfo("superset", synced_at=1.0, stale=True))
    assert "⚠️" in chat_service.answer("Quels sont les dashboards disponibles ?", role="admin").text


def test_chat_answers_new_dashboards_from_first_detection(monkeypatch):
    import time
    from app.domain.dashboard_catalog import Change, SyncInfo
    now = time.time()
    _synced(monkeypatch, [
        Dashboard("d-aaa", "Ancien", "11111111-1111-1111-1111-111111111111", first_seen=now - 30 * 86400),
        Dashboard("d-bbb", "Tout neuf", "22222222-2222-2222-2222-222222222222", first_seen=now - 3600)],
        SyncInfo("superset", synced_at=now, changes=(Change("removed", "Disparu", now),)))
    text = chat_service.answer("Est-ce qu'il y a de nouveaux dashboards ?", role="admin").text
    assert "Tout neuf" in text and "Ancien" not in text.split("Modifications")[0]
    assert "Disparu" in text and "supprimé" in text
    _synced(monkeypatch, [Dashboard("d-aaa", "Ancien", "11111111-1111-1111-1111-111111111111")], SyncInfo("superset"))
    assert any(s in chat_service.answer("Y a-t-il de nouveaux tableaux de bord ?", role="admin").text
               for s in ("Aucun nouveau", "No new dashboard"))


def test_chat_describes_one_dashboard(monkeypatch):
    from app.domain.dashboard_catalog import SyncInfo
    _synced(monkeypatch, [Dashboard("d-aaa", "Tableau VIH", "22222222-2222-2222-2222-222222222222",
                                    tags=("VIH",), charts=("Nouveaux cas",))], SyncInfo("superset"))
    text = chat_service.answer("Que contient le dashboard Tableau VIH ?", role="admin").text
    assert "Nouveaux cas" in text and "VIH" in text


def test_opening_a_discovered_dashboard_by_its_superset_name(monkeypatch):
    from app.domain.dashboard_catalog import SyncInfo
    _synced(monkeypatch, [Dashboard("d-aaa", "Tableau VIH", "22222222-2222-2222-2222-222222222222")], SyncInfo("superset"))
    result = chat_service.answer("Ouvre le dashboard Tableau VIH", role="admin")
    assert result.action == {"type": "open_dashboard", "dashboard": "d-aaa", "title": "Tableau VIH"}


def test_chat_shows_no_superset_note_when_the_list_comes_from_the_local_catalogue(monkeypatch):
    """Superset non configuré / injoignable : plus de « ⚠️ Superset n'a pas pu être consulté » dans la réponse."""
    from app.domain.dashboard_catalog import SyncInfo
    _synced(monkeypatch, [Dashboard("d-aaa", "Tableau VIH", "22222222-2222-2222-2222-222222222222")],
            SyncInfo("catalog"))
    text = chat_service.answer("Quels sont les dashboards disponibles ?", role="admin").text
    assert "Tableau VIH" in text and "⚠️" not in text and "Superset" not in text
