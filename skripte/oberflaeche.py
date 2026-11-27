#!/usr/bin/env python3
"""Startet das Dashboard.

    uv run skripte/oberflaeche.py
    uv run skripte/oberflaeche.py --port 8811

Laeuft ausschliesslich auf 127.0.0.1. Ein Depot ins Netz zu haengen waere ein
zweites Projekt - und ein Dienst, den man weitergibt, ist genau das, was hier
nicht entstehen soll: Anlageberatung ist erlaubnispflichtig.
"""

from __future__ import annotations

import argparse
import logging
import sys
from pathlib import Path

WURZEL = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(WURZEL / "src"))

import uvicorn  # noqa: E402

from portfolio_agent.datenbank import migriere  # noqa: E402
from portfolio_agent.konfiguration import konfiguration  # noqa: E402
from portfolio_agent.oberflaeche.app import erzeuge_app  # noqa: E402

logging.basicConfig(level=logging.INFO,
                    format="%(asctime)s %(levelname)s %(name)s: %(message)s")


def main() -> int:
    zerleger = argparse.ArgumentParser(description=__doc__,
                                       formatter_class=argparse.RawDescriptionHelpFormatter)
    zerleger.add_argument("--port", type=int, default=8811)
    zerleger.add_argument("--adresse", default="127.0.0.1",
                          help="nur aendern, wenn man weiss, warum")
    argumente = zerleger.parse_args()

    konf = konfiguration()
    migriere(still=True)

    if argumente.adresse != "127.0.0.1":
        print("ACHTUNG: Die Oberflaeche kennt keine Anmeldung. Wer die Adresse "
              "erreicht, sieht das Depot.", file=sys.stderr)

    print(f"Portfolio Agent, Umgebung {konf.umgebung}")
    print(f"  http://{argumente.adresse}:{argumente.port}/")
    uvicorn.run(erzeuge_app(), host=argumente.adresse, port=argumente.port,
                log_level="warning")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
