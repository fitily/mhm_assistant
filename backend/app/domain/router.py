"""Réécriture des suivis et routage déterministe."""
from __future__ import annotations

import json
import re
import unicodedata
from dataclasses import dataclass

import httpx
from langdetect import DetectorFactory, LangDetectException, detect_langs

from app.core.config import ASSISTANT_NAME, debug_trace
from app.core.dictionary import undefined_terms
from app.domain import prompts
from app.domain.formatting import format_history, numbers_in
from app.domain.router_patterns import (  # noqa: F401
    _CORRECTION_OR_EXPLANATION,
    _DATA,
    _DOCS,
    _EN_WORDS,
    _FOLLOWUP,
    _FR_WORDS,
    _FRAGMENT,
    _GREETINGS,
    _IDENTITY,
    _MEDICAL,
    _MEDICAL_CONTENT,
    _MG_WORDS,
    _NO_ACCESS,
    _SQL,
    _SUMMARY,
    ACCESS_REPLY,
    EMERGENCY,
    EMERGENCY_TEXT,
    LANGUAGE_NAMES,
    MAX_FRAGMENT_WORDS,
    NO_DATA_TEXT,
    PATIENT_MESSAGE,
    PATIENT_RECORD,
)
from app.infrastructure.llm import ollama

DetectorFactory.seed = 0


@dataclass(frozen=True)
class Route:
    name: str
    question: str
    response: str | None = None


def detect_lang(text: str) -> str:
    """Detect the current message language; use English for short or uncertain input."""
    low = unicodedata.normalize("NFKC", text).casefold()
    words = set(re.findall(r"[a-zàâçéèêëîïôûùüÿœ']+", low))
    scores = {
        # Le malagasy porte aussi des accents (ô, è, ê…) : ils ne comptent pour le français que sans mot malagasy.
        "fr": len(words & _FR_WORDS) + 2 * bool(re.search(r"[àâçéèêëîïôûùüÿœ]", low) and not words & _MG_WORDS),
        "en": len(words & _EN_WORDS),
        "mg": len(words & _MG_WORDS),
    }
    strongest = max(scores, key=scores.get)
    unique_signals = {
        "fr": {"bonjour", "merci", "salut", "bonsoir", "oui", "êtes", "c'est", "ça",
               "d'accord", "le", "la", "les", "des", "une", "un", "du", "je", "tu",
               "vous", "quel", "quelle", "utiliser", "t'utiliser", "emploi", "d'emploi", "utilisation"},
        "en": {"hello", "hey", "thanks", "please", "who", "what"},
        "mg": {"salama", "misaotra", "ahoana", "ianao", "azafady", "eny", "tsy",
               "ny", "ve", "ary"},
    }
    if (scores[strongest] >= 2 or words & unique_signals[strongest]) and scores[strongest] > max(
            score for language, score in scores.items() if language != strongest):
        return strongest
    if len(words) < 3:
        return "en"
    try:
        detected = detect_langs(text)
    except LangDetectException:
        return "en"
    if detected and detected[0].prob >= 0.75:
        code = detected[0].lang
        return code if code in LANGUAGE_NAMES else "en"
    return "en"


def language_name(language: str) -> str:
    return LANGUAGE_NAMES.get(language, "English")


def is_summary_request(question: str) -> bool:
    return bool(_SUMMARY.search(question))


def rewrite_followup(question: str, history=None) -> str:
    """Rend autonome un suivi probable avant le choix de source."""
    # Un fragment (« les femmes ? ») est court : une phrase complète qui commence par un article n'est pas une suite.
    fragment = _FRAGMENT.search(question) and len(re.findall(r"\w+", question)) <= MAX_FRAGMENT_WORDS
    if not history or not (_FOLLOWUP.search(question) or fragment):
        return question
    prompt = prompts.render("rewrite", history=format_history(history), question=question)
    try:
        data = json.loads(ollama.complete(
            prompt, predict=100, temperature=0, response_format="json", stage="réécriture"))
        rewritten = data.get("question", "") if isinstance(data, dict) else ""
    except httpx.TimeoutException:
        raise
    except (httpx.HTTPError, json.JSONDecodeError, AttributeError, TypeError):
        return question
    return rewritten.strip()[:2000] if isinstance(rewritten, str) and rewritten.strip() else question


def quick_reply(question: str, allow_chat_replies: bool = True) -> tuple[str, str] | None:
    """Réponses fixes courtes, de sécurité et de confidentialité."""
    lang = detect_lang(question)
    if allow_chat_replies and _GREETINGS.fullmatch(question):
        if re.search(r"\b(?:merci|thanks|thank you|misaotra)\b", question, re.I):
            return "CHAT", {
                "fr": "Avec plaisir.",
                "mg": "Tsy misy fisaorana.",
                "en": "You're welcome.",
            }[lang]
        greeting = {
            "fr": (f"Bonjour, je suis {ASSISTANT_NAME}, l'assistant IA de MHM Ambovo. "
                   "Comment puis-je vous aider ?"),
            "mg": (f"Salama, {ASSISTANT_NAME} aho, mpanampy IA an'ny MHM Ambovo. "
                   "Ahoana no azoko anampiana anao?"),
            "en": f"Hello, I'm {ASSISTANT_NAME}, the AI assistant at MHM Ambovo. How can I help?",
        }
        return "CHAT", greeting[lang]
    if EMERGENCY.search(question):
        return "CHAT", EMERGENCY_TEXT[lang]
    if PATIENT_RECORD.search(question):
        return "CHAT", PATIENT_MESSAGE[lang]
    if allow_chat_replies:
        for rule in undefined_terms():
            if re.search(rule["pattern"], question, re.I):
                return "CHAT", " ".join(rule["answer"].split())
    return None


# Question posée sous forme interrogative (français, anglais, malagasy) : point d'interrogation, ou mot interrogatif en
# début de phrase. Sert à envoyer vers les documents une question sans mot-clé médical connu (ex. un manuel qualité).
_QUESTION = re.compile(
    r"\?|^\W*(?:what|which|who|when|where|why|how|is|are|do|does|should|"
    r"quel|quelle|quels|quelles|qui|quand|où|pourquoi|comment|que|qu['’]est|"
    r"inona|iza|aiza|oviana|rahoviana|ahoana|nahoana|ve)\b", re.I)


def _deterministic(question: str) -> str:
    if _IDENTITY.search(question):
        return "chat"
    if _SUMMARY.search(question):
        return "chat"
    if _CORRECTION_OR_EXPLANATION.search(question) and not is_medical(question):
        return "chat"
    question_like = bool(_QUESTION.search(question))
    # Un chiffre n'impose pas les statistiques pour une question documentaire (« les 5 étapes de l'hygiène des mains ? »).
    if _SQL.search(question) or (re.search(r"\d", question) and (_DATA.search(question) or not question_like)):
        return "sql"
    if _DOCS.search(question) or (_DATA.search(question) and re.search(r"\b(?:quel|quelle|what|which)\b", question, re.I)):
        return "docs"
    return "docs" if question_like else "chat"


def route(question: str, history=None) -> Route:
    """Réécrit le suivi avant les règles prioritaires et utilise CHAT par défaut."""
    standalone = rewrite_followup(question, history)
    quick = quick_reply(standalone)
    if quick:
        return Route("chat", standalone, quick[1])
    name = _deterministic(standalone)
    return Route(name, standalone)


def is_medical(text: str) -> bool:
    return bool(_MEDICAL.search(text))


def has_useful_content(text: str) -> bool:
    normalized = unicodedata.normalize("NFKC", text).strip()
    generic = re.compile(
        r"(?i)(?:je suis (?:ravi|heureux) de vous aider(?: avec vos questions(?: statistiques sur MHM)?)?|"
        r"je vais faire de mon mieux(?: pour (?:vous fournir des réponses claires et concises|vous aider))?|"
        r"n['’]hésitez pas à me poser vos questions"
        r"(?:,? (?:je suis là pour vous aider|et je ferai de mon mieux pour vous aider))?|"
        r"je suis là pour vous aider|i(?:'m| am) happy to help(?: with your questions)?|"
        r"i can help with that request|how can i help|comment puis-je vous aider(?: aujourd'hui)?|"
        r"qu'est-ce que vous souhaitez savoir sur MHM|what would you like to know about MHM|"
        r"je n'ai pas accès aux (?:données|bases(?: de données)?|documents)|"
        r"i (?:cannot|can't) access (?:the )?(?:data|database|documents))")
    sentences = re.split(r"[.!?]+", normalized)
    for sentence in sentences:
        sentence = re.sub(
            r"(?i)^\W*(?:bonjour|salut|bonsoir|hello|hi|hey|merci|thanks|thank you)\W*",
            "", sentence).strip()
        if len(re.findall(r"\w+", sentence)) >= 2 and not generic.fullmatch(sentence):
            return True
    return False


def guard_general(answer: str, question: str, history=None) -> str:
    """Évite les chiffres inventés et toute réponse médicale sans source documentaire."""
    lang = detect_lang(question)
    if _NO_ACCESS.search(answer):
        debug_trace("CHAT rejet", reason="déclaration d'accès interdite",
                    question=question, answer=answer)
        return ACCESS_REPLY[lang]
    capability_question = bool(_IDENTITY.search(question))
    summary_with_history = is_summary_request(question) and bool(history)
    medical_answer = (is_medical(answer) and bool(_MEDICAL_CONTENT.search(answer))
                      and not summary_with_history)
    if (is_medical(question) and not capability_question) or medical_answer:
        debug_trace("CHAT rejet", reason="garde-fou médical sans source",
                    question=question, answer=answer)
        return {
            "fr": ("Ma base documentaire ne contient que les documents Quality Metrics (QM) : je n'ai pas de "
                   "documentation médicale générale et je ne donne pas de conseil médical. Je peux chercher "
                   "dans les documents QM si votre question les concerne."),
            "mg": ("Ny antontan-taratasy Quality Metrics (QM) ihany no ao amin'ny tahirin-kevitro: tsy manana "
                   "antontan-taratasy ara-pitsaboana ankapobeny aho ary tsy manome torohevitra ara-pitsaboana. "
                   "Afaka mikaroka ao amin'ny antontan-taratasy QM aho raha mifandray aminy ny fanontanianao."),
            "en": ("My document base contains only the Quality Metrics (QM) documents: I have no general medical "
                   "documentation and I do not give medical advice. I can search the QM documents if your "
                   "question is about them."),
        }[lang]
    context = question + " " + " ".join(
        f"{q} {a}" for q, a in (history or [])[-10:])
    if numbers_in(answer) - numbers_in(context):
        debug_trace("CHAT rejet", reason="chiffre non vérifié", question=question, answer=answer)
        return NO_DATA_TEXT[detect_lang(question)]
    return answer
