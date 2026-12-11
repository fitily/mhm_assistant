"""Affiche les indicateurs clés calculés sur la vraie base pour un contrôle manuel.

    python scripts/check_kpis.py

Aucun secret ni identifiant patient n'est affiché.
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))

from app.core.errors import ConfigurationError  # noqa: E402
from app.services import kpi_service  # noqa: E402


def main() -> int:
    try:
        values = kpi_service.get_kpis()
    except ConfigurationError as exc:
        print(f"ERREUR de configuration : {exc}")
        return 1
    for v in values:
        shown = "INDISPONIBLE" if v.value is None else f"{v.value:,}".replace(",", " ")
        trend = "" if v.delta_percent is None else f"  ({v.delta_percent:+.1f} %)"
        print(f"{v.key:20} {shown:>10}{trend}   {v.hint}")
    return 1 if any(v.error for v in values) else 0


if __name__ == "__main__":
    raise SystemExit(main())
