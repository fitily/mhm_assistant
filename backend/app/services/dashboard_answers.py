"""Réponses du chat aux commandes de tableau de bord (voir domain/dashboard_intent.py).

Le backend ne garde aucun état : il renvoie un texte et une « action » que l'interface exécute.
  {"type": "open_dashboard", "dashboard": "<clé du catalogue>", "title": "..."}
  {"type": "close_dashboard"}
  {"type": "previous_dashboard"}
L'action ne contient jamais d'UUID ni d'URL : l'interface passe par /v1/superset/guest-token (admin).
"""
from __future__ import annotations

import time
from datetime import datetime

from app.domain.dashboard_catalog import Dashboard, SyncInfo, NEW_WINDOW_DAYS, is_new
from app.domain.dashboard_intent import DashboardCommand
from app.domain.models import AnswerResult

MODE = "DASHBOARD"

OPENING = {
    "fr": "J'ouvre le tableau de bord « {title} ».",
    "en": "Opening the “{title}” dashboard.",
    "mg": "Sokafako ny dashboard « {title} ».",
}
CLOSING = {
    "fr": "Je ferme le tableau de bord.",
    "en": "Closing the dashboard.",
    "mg": "Akatoko ny dashboard.",
}
PREVIOUS = {
    "fr": "Je reviens au tableau de bord précédent.",
    "en": "Going back to the previous dashboard.",
    "mg": "Miverina amin'ny dashboard teo aloha aho.",
}
ASK_WHICH = {
    "fr": "Quel tableau de bord souhaitez-vous voir ? Disponibles : {titles}.",
    "en": "Which dashboard would you like to see? Available: {titles}.",
    "mg": "Dashboard iza no tianao jerena? Misy: {titles}.",
}
NONE_AVAILABLE = {
    "fr": "Aucun tableau de bord n'est disponible pour le moment.",
    "en": "No dashboard is available at the moment.",
    "mg": "Tsy misy dashboard azo jerena amin'izao fotoana izao.",
}


LISTING = {
    "fr": "Tableaux de bord disponibles ({n}) :\n{items}\nDites par exemple « ouvre le tableau de bord {key} ».",
    "en": "Available dashboards ({n}):\n{items}\nFor example, say “open the dashboard {key}”.",
    "mg": "Dashboard azo jerena ({n}):\n{items}\nOhatra: « sokafy ny dashboard {key} ».",
}
CANNOT_CREATE = {
    "fr": ("Je ne peux pas créer de nouveau tableau de bord : je peux seulement ouvrir ceux qui existent déjà.\n"
           "{listing}\nPour obtenir des chiffres, posez directement votre question statistique."),
    "en": ("I can't create a new dashboard: I can only open the existing ones.\n"
           "{listing}\nFor figures, just ask your statistics question directly."),
    "mg": ("Tsy afaka mamorona dashboard vaovao aho: ny efa misy ihany no azoko sokafana.\n"
           "{listing}\nRaha mila tarehimarika ianao, apetraho mivantana ny fanontanianao."),
}


CATEGORIES = {"fr": "catégories", "en": "categories", "mg": "sokajy"}
CONTENT = {"fr": "contenu", "en": "contents", "mg": "votoatiny"}
MAX_CHARTS = 6
NEW_HEAD = {
    "fr": "Nouveaux tableaux de bord (ajoutés ces {days} derniers jours) :",
    "en": "New dashboards (added in the last {days} days):",
    "mg": "Dashboard vaovao (nitsofina tao anatin'ny {days} andro farany):",
}
NO_NEW = {
    "fr": "Aucun nouveau tableau de bord ces {days} derniers jours. {n} tableau(x) de bord disponible(s) au total.",
    "en": "No new dashboard in the last {days} days. {n} dashboard(s) available in total.",
    "mg": "Tsy misy dashboard vaovao tao anatin'ny {days} andro farany. {n} dashboard no misy ankapobeny.",
}
CHANGES_HEAD = {
    "fr": "Modifications détectées récemment :",
    "en": "Recently detected changes:",
    "mg": "Fanovana hita vao haingana:",
}
CHANGE_KIND = {
    "fr": {"added": "ajouté", "renamed": "renommé", "removed": "supprimé"},
    "en": {"added": "added", "renamed": "renamed", "removed": "removed"},
    "mg": {"added": "nampiana", "renamed": "novana anarana", "removed": "voafafa"},
}
NO_DETAIL = {
    "fr": "Je n'ai pas le détail du contenu de « {title} ».",
    "en": "I don't have the contents of “{title}”.",
    "mg": "Tsy manana ny votoatin'ny « {title} » aho.",
}
STALE = {
    "fr": "⚠️ La liste n'a pas pu être actualisée depuis Superset (dernière synchronisation : {when}) : elle peut être obsolète.",
    "en": "⚠️ The list could not be refreshed from Superset (last sync: {when}): it may be out of date.",
    "mg": "⚠️ Tsy afaka nohavaozina avy ao amin'ny Superset ny lisitra (fanamarihana farany: {when}): mety efa lany andro izy.",
}
NOT_SYNCED = {
    "fr": "⚠️ Superset n'a pas pu être consulté : cette liste vient du catalogue local et peut être incomplète.",
    "en": "⚠️ Superset could not be reached: this list comes from the local catalogue and may be incomplete.",
    "mg": "⚠️ Tsy azo ny Superset: avy amin'ny katalaogy eto an-toerana ity lisitra ity ary mety tsy feno.",
}


def _when(ts: float | None) -> str:
    return datetime.fromtimestamp(ts).strftime("%d/%m/%Y %H:%M") if ts else "?"


def _note(info: SyncInfo | None, language: str) -> str:
    """Avertissement si la liste n'est pas garantie à jour (jamais d'information obsolète présentée comme fiable)."""
    if info is None:
        return ""
    if info.source != "superset":
        return "\n" + NOT_SYNCED[language]
    if info.stale:
        return "\n" + STALE[language].format(when=_when(info.synced_at))
    return ""


def _item(d: Dashboard, language: str) -> str:
    line = f"- « {d.title} »" + (f" : {d.description}" if d.description else "")
    if d.tags:
        line += f" [{CATEGORIES[language]} : {', '.join(d.tags)}]"
    if d.charts:
        shown = ", ".join(d.charts[:MAX_CHARTS])
        more = len(d.charts) - MAX_CHARTS
        line += f" — {CONTENT[language]} : {shown}" + (f" (+{more})" if more > 0 else "")
    return line


def _listing(command: DashboardCommand, language: str, info: SyncInfo | None = None) -> AnswerResult:
    dashboards = command.listing
    if not dashboards:
        return AnswerResult(NONE_AVAILABLE[language] + _note(info, language), MODE, audit_stage="dashboard_none")
    items = "\n".join(_item(d, language) for d in dashboards)
    text = LISTING[language].format(n=len(dashboards), items=items, key=dashboards[0].key)
    if command.intent == "create_dashboard":
        return AnswerResult(CANNOT_CREATE[language].format(listing=text.split("\n", 1)[1].rsplit("\n", 1)[0]),
                            MODE, audit_stage="dashboard_create_refused")
    return AnswerResult(text + _note(info, language), MODE, audit_stage="dashboard_list")


def _new(command: DashboardCommand, language: str, info: SyncInfo | None) -> AnswerResult:
    now = time.time()
    fresh = [d for d in command.listing if is_new(d, now)]
    if fresh:
        lines = [NEW_HEAD[language].format(days=NEW_WINDOW_DAYS)]
        lines += [_item(d, language) + f" ({_when(d.first_seen)})" for d in fresh]
    else:
        lines = [NO_NEW[language].format(days=NEW_WINDOW_DAYS, n=len(command.listing))]
    others = [c for c in (info.changes if info else ()) if c.kind != "added"]
    if others:  # renommages / suppressions : l'ajout figure déjà ci-dessus
        lines.append(CHANGES_HEAD[language])
        lines += [f"- « {c.title} » : {CHANGE_KIND[language][c.kind]} ({_when(c.at)})" for c in others[-5:]]
    return AnswerResult("\n".join(lines) + _note(info, language), MODE, audit_stage="dashboard_new")


def _describe(d: Dashboard, language: str, info: SyncInfo | None) -> AnswerResult:
    text = _item(d, language) if (d.tags or d.charts) else NO_DETAIL[language].format(title=d.title)
    return AnswerResult(text + _note(info, language), MODE, audit_stage=f"dashboard_describe:{d.key}")


def build(command: DashboardCommand, language: str, info: SyncInfo | None = None) -> AnswerResult:
    if command.intent in ("list_dashboards", "create_dashboard"):
        return _listing(command, language, info)
    if command.intent == "new_dashboards":
        return _new(command, language, info)
    if command.intent == "describe_dashboard" and command.dashboard is not None:
        return _describe(command.dashboard, language, info)
    if command.intent == "close_dashboard":
        return AnswerResult(CLOSING[language], MODE, audit_stage="dashboard_close",
                            action={"type": "close_dashboard"})
    if command.previous:
        return AnswerResult(PREVIOUS[language], MODE, audit_stage="dashboard_previous",
                            action={"type": "previous_dashboard"})
    if command.dashboard is not None:
        d = command.dashboard
        return AnswerResult(OPENING[language].format(title=d.title), MODE,
                            audit_stage=f"dashboard_open:{d.key}",
                            action={"type": "open_dashboard", "dashboard": d.key, "title": d.title})
    if command.choices:
        titles = ", ".join(f"« {d.title} »" for d in command.choices)
        return AnswerResult(ASK_WHICH[language].format(titles=titles), MODE, audit_stage="dashboard_ask")
    return AnswerResult(NONE_AVAILABLE[language], MODE, audit_stage="dashboard_none")
