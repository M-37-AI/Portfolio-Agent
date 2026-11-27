#!/usr/bin/env python3
"""Wendet alle offenen Migrationen an.

Aufruf: uv run skripte/migrieren.py
Umgebung ueber PORTFOLIO_AGENT_UMGEBUNG=entwicklung|betrieb.
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from portfolio_agent.datenbank import migriere  # noqa: E402
from portfolio_agent.konfiguration import konfiguration  # noqa: E402


def main() -> int:
    konf = konfiguration()
    print(f"Umgebung: {konf.umgebung}")
    angewendet = migriere()
    if not angewendet:
        print("  nichts zu tun, Schema ist aktuell")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
