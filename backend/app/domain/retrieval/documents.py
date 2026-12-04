"""Recherche vectorielle et assemblage des passages documentaires."""
from __future__ import annotations

import re
import time

import httpx

from app.core.config import debug_trace, get_settings
from app.domain import prompts
from app.domain.formatting import format_history
from app.domain.retrieval.malagasy import malagasy_blocks, malagasy_excerpt
from app.domain.retrieval.retriever import get_retriever
from app.infrastructure.llm import ollama


def _english_query(question: str, history, language: str) -> str:
    if language == "en":
        return question
    prompt = prompts.render(
        "search_query",
        question=question,
        history=format_history(history or []),
    )
    try:
        query = ollama.complete(
            prompt,
            predict=80,
            temperature=0,
            stage="traduction de la requête",
        ).strip().strip("\"'")
    except httpx.TimeoutException:
        raise
    except httpx.HTTPError as exc:
        debug_trace("RAG traduction", reason="échec de traduction", error=str(exc))
        return question
    return query[:500] if query else question


def get_doc_context(
    question: str,
    history=None,
    language: str = "en",
) -> tuple[str, list[tuple[float, str]]]:
    """Retourne (contexte pour le prompt, sources[(score, « fichier - page N »)])."""
    settings = get_settings()
    query = question  # recherche directe : bge-m3 est multilingue (le malagasy du document n'est pas traduit)
    retriever = get_retriever()
    search_started = time.perf_counter()
    candidate_count = min(max(settings.top_k * 6, 32), 48)
    retrieved = retriever.search(query, candidate_count)
    debug_trace(
        "RAG recherche",
        duration_ms=round((time.perf_counter() - search_started) * 1000, 2),
        prompt_tokens=ollama.estimate_tokens(query),
        result_tokens=len(retrieved),
    )
    if language != "en" and not any(hit["score"] >= settings.min_best_score for hit in retrieved):
        # Secours : rien d'assez proche avec la question telle quelle. On réessaie avec sa version anglaise.
        translated = _english_query(question, history, language)
        if translated and translated.casefold() != question.casefold():
            extra = retriever.search(translated, candidate_count, stage="embedding de la requête traduite")
            direct_best = max((hit["score"] for hit in retrieved), default=0.0)
            merged_hits: dict[tuple[str, int | None, str], dict] = {}
            for hit in retrieved + extra:
                key = (hit["file_name"], hit["page"], hit["content"])
                if key not in merged_hits or hit["score"] > merged_hits[key]["score"]:
                    merged_hits[key] = dict(hit)
            retrieved = sorted(merged_hits.values(), key=lambda hit: hit["score"], reverse=True)
            if extra and extra[0]["score"] > direct_best:
                query = translated  # sert aussi à choisir l'extrait le plus pertinent
            debug_trace("RAG secours", reason="aucun passage au-dessus du seuil", search_query=translated)
    debug_trace(
        "RAG passages",
        question=question,
        search_query=query,
        language=language,
        threshold=settings.min_score,
        passages=[{
            "score": float(hit["score"]),
            "file": hit["file_name"],
            "page": hit["page"],
            "content": hit["content"],
            "accepted": hit["score"] >= settings.min_score,
            "rejection": None if hit["score"] >= settings.min_score else "seuil de similarité",
        } for hit in retrieved],
    )
    # Deux seuils : le meilleur passage doit atteindre min_best_score (sinon la question n'est pas dans le document),
    # puis les passages suivants sont gardés jusqu'à min_score.
    best_score = max((hit["score"] for hit in retrieved), default=0.0)
    accepted = [hit for hit in retrieved if hit["score"] >= settings.min_score] if best_score >= settings.min_best_score else []
    # Termes propres au corpus (« MHM »…) : l'embedding d'une question très courte les rapproche mal du texte, alors qu'une
    # recherche exacte les retrouve. Un passage qui contient le terme demandé est retenu même sous le seuil sémantique.
    lexical = _lexical_hits(question, retriever, retrieved, settings)
    for hit in lexical:
        if not any(_same_passage(hit, other) for other in accepted):
            accepted.append(hit)
    accepted = [hit for hit in accepted if not _is_low_information(hit["content"])]
    hits = accepted[:settings.top_k]
    malagasy_question = language == "mg"
    if malagasy_question:
        # Question en malagasy : on privilégie les passages qui contiennent le texte malagasy du manuel, dans l'ordre
        # du document (les paragraphes anglais sans traduction restent le repli).
        malagasy_hits = [hit for hit in accepted if malagasy_blocks(hit["content"])][:3]
        if malagasy_hits:
            hits = sorted(malagasy_hits, key=lambda hit: (hit["file_name"], hit["page"] or 0))
    debug_trace(
        "RAG sélection",
        selected=[{"file": hit["file_name"], "page": hit["page"], "score": float(hit["score"])} for hit in hits],
        lexical=len(lexical),
    )
    if not hits:
        debug_trace("RAG rejet", reason="seuil de similarité", threshold=settings.min_score,
                    best_threshold=settings.min_best_score, best_score=best_score)
        return "", []

    if malagasy_question and any(malagasy_blocks(hit["content"]) for hit in hits):
        return _malagasy_context(hits, query, settings)
    return _context(hits, retriever, settings)


def _same_passage(a: dict, b: dict) -> bool:
    return (a["file_name"], a["page"], a["content"]) == (b["file_name"], b["page"], b["content"])


def _lexical_hits(question: str, retriever, retrieved: list[dict], settings) -> list[dict]:
    """Passages contenant exactement un terme du corpus cité dans la question (ex. « MHM »)."""
    terms = [t for t in getattr(settings, "rag_domain_terms", ()) if re.search(rf"(?i)\b{re.escape(t)}\b", question)]
    search = getattr(retriever, "keyword_search", None)
    if not terms or search is None:
        return []
    try:
        found = search(terms, 8)
    except Exception as exc:  # noqa: BLE001 - la recherche exacte est un renfort : on garde le résultat vectoriel
        debug_trace("RAG mots-clés", reason="échec", error=str(exc)[:200])
        return []
    scores = {(h["file_name"], h["page"], h["content"]): float(h["score"]) for h in retrieved}
    # Le terme apparaît partout (« MHM Mix » dans un calcul de dosage…) : on classe ces passages par leur similarité
    # vectorielle mesurée et on ne garde que ceux proches du meilleur (sinon « who is MHM » ramenait la page des dosages).
    measured = sorted(((scores.get((h["file_name"], h["page"], h["content"])), h) for h in found),
                      key=lambda pair: -1.0 if pair[0] is None else pair[0], reverse=True)
    best = next((s for s, _ in measured if s is not None), None)
    result = []
    for score, hit in measured:
        if best is not None and (score is None or score < best - LEXICAL_MARGIN):
            continue
        # score affiché : la similarité réelle si elle est connue, sinon le seuil minimal (pas de similarité mesurée)
        result.append({**hit, "score": max(score or 0.0, settings.min_score)})
        if len(result) == 3:
            break
    debug_trace("RAG mots-clés", terms=terms, pages=[h["page"] for h in result])
    return result


# Écart maximal, en similarité, entre le meilleur passage trouvé par mot-clé et les suivants.
LEXICAL_MARGIN = 0.08


def _is_low_information(content: str) -> bool:
    """Page de titre ou sommaire : elle ressemble à toute question sur le service mais ne contient aucune réponse."""
    text = re.sub(r"\s+", " ", content).strip()
    title_only = len(text) < 40 and re.match(r"\d", text) is not None  # ex. « 5 Pediatric service »
    return title_only or len(re.findall(r"\.{5,}", content)) >= 3


def _trim_at_sentence(text: str, limit: int) -> str:
    """Coupe à `limit` caractères au plus, à la fin de la dernière phrase complète (jamais au milieu d'un mot)."""
    if len(text) <= limit:
        return text
    cut = text[:limit]
    end = max(cut.rfind(mark) for mark in (". ", "! ", "? ", ".\n", "\n"))
    return (cut[:end + 1] if end > limit // 2 else cut.rsplit(" ", 1)[0]).rstrip() + " …"


def _malagasy_context(hits: list[dict], query: str, settings) -> tuple[str, list[tuple[float, str]]]:
    parts, sources, seen = [], [], set()
    size = len("EXTRAITS :\n")
    for hit in hits:
        page = hit["page"] if hit["page"] is not None else "?"
        label = f"{hit['file_name']} - page {page}"
        part = f"[{label}]\n{malagasy_excerpt(hit['content'], query)}" if malagasy_blocks(hit["content"]) \
            else f"[{label}]\n{_trim_at_sentence(hit['content'], 600)}"
        if size + len(part) + 5 > settings.max_context_chars:
            break
        parts.append(part)
        size += len(part) + 5
        if label not in seen:
            seen.add(label)
            sources.append((float(hit["score"]), label))
    return "EXTRAITS :\n" + "\n---\n".join(parts) + "\n", sources


def _context(hits: list[dict], retriever, settings) -> tuple[str, list[tuple[float, str]]]:
    """Contexte du LLM : passages COMPLETS (jamais coupés à 600 caractères), regroupés par page dans l'ordre du document.

    Les deux meilleures pages sont complétées par leurs autres passages (une liste ou une procédure continue souvent
    d'un passage au suivant), dans la limite de `max_context_chars`.
    """
    budget = settings.max_context_chars - len("EXTRAITS :\n")
    pages: dict[tuple[str, int], list[str]] = {}
    sources, seen, used = [], set(), 0
    for hit in hits:
        key = (hit["file_name"], hit["page"] if hit["page"] is not None else 0)
        header = 0 if key in pages else len(f"[{hit['file_name']} - page {hit['page'] or '?'}]\n")
        room = budget - used - 5 - header - 2  # 2 : « … » ajouté si le passage est coupé
        if room <= 0:
            break
        content = _trim_at_sentence(hit["content"].strip(), room)
        if content in pages.setdefault(key, []):
            continue
        pages[key].append(content)
        used += len(content) + 5 + header
        label = f"{hit['file_name']} - page {hit['page'] if hit['page'] is not None else '?'}"
        if label not in seen:
            seen.add(label)
            sources.append((float(hit["score"]), label))
    page_chunks = getattr(retriever, "page_chunks", None)
    for hit in hits[:2]:
        key = (hit["file_name"], hit["page"] if hit["page"] is not None else 0)
        if page_chunks is None or hit["page"] is None or key not in pages:
            continue
        try:
            siblings = page_chunks(hit["file_name"], hit["page"])
        except Exception as exc:  # noqa: BLE001 - le complément est facultatif
            debug_trace("RAG page", reason="échec", error=str(exc)[:200])
            continue
        known = {c for c in pages[key]}
        missing = [c.strip() for c in siblings if c.strip() and c.strip() not in known]
        if missing and used + sum(len(c) + 5 for c in missing) <= budget:
            # ordre du document : les passages de la page, tels qu'ils sont indexés
            pages[key] = [c.strip() for c in siblings if c.strip()]
            used += sum(len(c) + 5 for c in missing)
    parts = [f"[{file_name} - page {page if page else '?'}]\n" + "\n".join(chunks)
             for (file_name, page), chunks in sorted(pages.items())]
    return "EXTRAITS :\n" + "\n---\n".join(parts) + "\n", sources
