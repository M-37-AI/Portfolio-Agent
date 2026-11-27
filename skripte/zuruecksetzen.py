#!/usr/bin/env python3
"""Loescht das Schema und baut es neu auf.

Aufruf: uv run skripte/zuruecksetzen.py --ja

Der Betrieb ist gesperrt: ein versehentliches Zuruecksetzen der Betriebsdaten
laesst sich nicht rueckgaengig machen, ein vergessener Schalter schon.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from portfolio_agent.datenbank import migriere, verbindung  # noqa: E402
from portfolio_agent.konfiguration import konfiguration  # noqa: E402


def main() -> int:
    zerleger = argparse.ArgumentParser(description=__doc__)
    zerleger.add_argument("--ja", action="store_true", help="Bestaetigung")
    zerleger.add_argument(
        "--auch-betrieb",
        action="store_true",
        help="entsperrt die Betriebsumgebung (zusaetzlich zu --ja)",
    )
    argumente = zerleger.parse_args()

    konf = konfiguration()
    if not argumente.ja:
        print(f"Wuerde Schema in Umgebung {konf.umgebung!r} loeschen. "
              "Mit --ja ausfuehren.")
        return 1
    if konf.ist_betrieb and not argumente.auch_betrieb:
        print("Umgebung ist 'betrieb'. Zum Zuruecksetzen zusaetzlich "
              "--auch-betrieb angeben.")
        return 1

    with verbindung(autocommit=True) as verb, verb.cursor() as zeiger:
        zeiger.execute("drop schema public cascade")
        zeiger.execute("create schema public")
    print(f"Schema in {konf.umgebung!r} geloescht.")
    migriere()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
