"""Ingestion des PDF avec LlamaIndex.

PDF (pypdf) → un `Document` par page (métadonnées file_name, page) → `SentenceSplitter` → embeddings Ollama (bge-m3)
→ `PGVectorStore` (table unique). Même signature que l'ancienne `domain.retrieval.ingest.ingest_folder`.
"""
from __future__ import annotations

import re
from pathlib import Path

from app.infrastructure.rag import store
from app.infrastructure.rag.llamaindex_setup import configure_llamaindex

CHUNK_TOKENS, CHUNK_OVERLAP_TOKENS = 400, 50  # ≈ les 1500 caractères d'avant


def split_sentences(text: str) -> list[str]:
    """Coupe après « . ! ? » en gardant les espaces : la concaténation redonne exactement le texte.

    Remplace le découpage NLTK de LlamaIndex, qui télécharge des données au premier usage (réseau obligatoire, et
    refusé par NLTK si le dossier du paquet est modifiable par d'autres comptes).
    """
    return [part for part in re.split(r"(?<=[.!?])(?=\s)", text) if part]


def make_splitter():
    from llama_index.core.node_parser import SentenceSplitter

    return SentenceSplitter(
        chunk_size=CHUNK_TOKENS, chunk_overlap=CHUNK_OVERLAP_TOKENS, chunking_tokenizer_fn=split_sentences)


def extract_pages(path: Path) -> list[tuple[int, str]]:
    """[(numéro de page à partir de 1, texte)] ; les pages sans texte sont ignorées."""
    from pypdf import PdfReader

    pages = []
    for number, page in enumerate(PdfReader(str(path)).pages, 1):
        content = (page.extract_text() or "").replace("\x00", "").strip()
        if content:
            pages.append((number, content))
    return pages


def build_documents(file_name: str, pages: list[tuple[int, str]]) -> list:
    from llama_index.core import Document

    # Les métadonnées servent aux citations (« fichier - page N ») : on les exclut du texte vectorisé,
    # sinon elles polluent l'embedding et réduisent la taille utile des passages.
    hidden = ["file_name", "page"]
    return [
        Document(
            text=content,
            doc_id=f"{file_name}::page-{number}",
            metadata={"file_name": file_name, "page": number},
            excluded_embed_metadata_keys=hidden,
            excluded_llm_metadata_keys=hidden,
        )
        for number, content in pages
    ]


def _index(file_name: str, pages: list[tuple[int, str]]) -> int:
    """Découpe, vectorise et stocke les pages d'un PDF. Retourne le nombre de passages."""
    from llama_index.core import Settings, StorageContext, VectorStoreIndex
    configure_llamaindex()
    nodes = make_splitter().get_nodes_from_documents(build_documents(file_name, pages))
    VectorStoreIndex(
        nodes,
        storage_context=StorageContext.from_defaults(vector_store=store.get_vector_store()),
        embed_model=Settings.embed_model,
    )
    return len(nodes)


def ingest_folder(folder: Path, reset: bool = False, log=print) -> int:
    pdfs = sorted(folder.rglob("*.pdf"))
    if not pdfs:
        raise FileNotFoundError(f"Aucun PDF dans {folder}")
    if reset:
        store.reset_store()
    done = set() if reset else store.ingested_files()
    total = 0
    for pdf in pdfs:
        if pdf.name in done:
            log(f"  {pdf.name} : déjà ingéré, ignoré")
            continue
        pages = extract_pages(pdf)
        if not pages:
            log(f"  {pdf.name} : aucun texte (PDF scanné ? un OCR est nécessaire)")
            continue
        count = _index(pdf.name, pages)
        total += count
        log(f"  {pdf.name} : {count} passages ({len(pages)} pages)")
    return total
