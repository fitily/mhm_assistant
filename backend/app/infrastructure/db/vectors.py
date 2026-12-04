"""Connexion à la base vectorielle (PostgreSQL + pgvector). Les passages sont gérés par LlamaIndex (infrastructure/rag/store.py)."""
from __future__ import annotations

from functools import lru_cache

from sqlalchemy import create_engine

from app.core.config import get_settings
from app.core.errors import ConfigurationError


@lru_cache(maxsize=1)
def engine():
    url = get_settings().vec_url
    if not url.password:
        raise ConfigurationError("VEC_PASSWORD est requis pour accéder à la base documentaire.")
    return create_engine(url, pool_pre_ping=True)
