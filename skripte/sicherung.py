#!/usr/bin/env python3
"""Naechtlicher Textabzug der Datenbank.

    uv run skripte/sicherung.py
    uv run skripte/sicherung.py --behalten 30

Plain SQL, nicht das Eigenformat von pg_dump. Ein Eigenformat braucht in zehn
Jahren ein pg_restore, das zu ihm passt; eine Textdatei braucht einen Editor.
Bei der Groessenordnung eines einzelnen Depots kostet das nichts.

Gzip komprimiert den Abzug, ohne ihn unlesbar zu machen: gzip gibt es laenger
als Postgres, und `zcat` liest die Datei ohne Werkzeug aus diesem Projekt.
"""

from __future__ import annotations

import argparse
import gzip
import os
import shutil
import subprocess
import sys
from datetime import date, datetime
from pathlib import Path
from urllib.parse import urlparse

WURZEL = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(WURZEL / "src"))

from portfolio_agent.konfiguration import konfiguration  # noqa: E402

# So viele Abzuege bleiben liegen. Ein Depot aendert sich langsam; wer einen
# Fehler nach zwei Wochen bemerkt, will noch einen Stand von davor.
STANDARD_BEHALTEN = 30


def _datenbankname(url: str) -> str:
    return urlparse(url).path.lstrip("/") or "unbekannt"


def main() -> int:
    zerleger = argparse.ArgumentParser(description=__doc__,
                                       formatter_class=argparse.RawDescriptionHelpFormatter)
    zerleger.add_argument("--behalten", type=int, default=STANDARD_BEHALTEN,
                          help=f"Anzahl aufzubewahrender Abzuege (Vorgabe: {STANDARD_BEHALTEN})")
    zerleger.add_argument("--ohne-komprimierung", action="store_true")
    argumente = zerleger.parse_args()

    konf = konfiguration()
    if shutil.which("pg_dump") is None:
        print("pg_dump nicht gefunden. Ohne pg_dump gibt es keinen Abzug.",
              file=sys.stderr)
        return 1

    ziel = konf.abzug_verzeichnis
    ziel.mkdir(parents=True, exist_ok=True)

    stempel = datetime.now().strftime("%Y-%m-%d_%H%M")
    name = f"portfolio-agent_{konf.umgebung}_{stempel}.sql"
    pfad = ziel / name

    # --column-inserts macht den Abzug zeilenweise lesbar und diff-bar. Er wird
    # dadurch groesser und langsamer einzuspielen; bei einem Depot ist beides
    # ohne Belang, die Lesbarkeit ist es nicht.
    befehl = [
        "pg_dump",
        "--no-owner",
        "--no-privileges",
        "--column-inserts",
        "--quote-all-identifiers",
        konf.datenbank_url,
    ]

    with pfad.open("wb") as datei:
        lauf = subprocess.run(befehl, stdout=datei, stderr=subprocess.PIPE)

    if lauf.returncode != 0:
        pfad.unlink(missing_ok=True)
        print(f"pg_dump fehlgeschlagen: {lauf.stderr.decode(errors='replace')}",
              file=sys.stderr)
        return lauf.returncode

    if not argumente.ohne_komprimierung:
        gepackt = pfad.with_suffix(".sql.gz")
        with pfad.open("rb") as roh, gzip.open(gepackt, "wb", compresslevel=6) as gz:
            shutil.copyfileobj(roh, gz)
        pfad.unlink()
        pfad = gepackt

    groesse = pfad.stat().st_size
    os.chmod(pfad, 0o600)
    print(f"{date.today()} Abzug von {_datenbankname(konf.datenbank_url)}: "
          f"{pfad} ({groesse / 1024:.1f} KiB)")

    entfernt = _alte_entfernen(ziel, argumente.behalten)
    if entfernt:
        print(f"  {entfernt} aeltere Abzuege entfernt "
              f"(es bleiben {argumente.behalten}).")
    return 0


def _alte_entfernen(verzeichnis: Path, behalten: int) -> int:
    abzuege = sorted(
        (p for p in verzeichnis.glob("portfolio-agent_*.sql*")),
        key=lambda p: p.stat().st_mtime,
        reverse=True,
    )
    entfernt = 0
    for alt in abzuege[behalten:]:
        alt.unlink(missing_ok=True)
        entfernt += 1
    return entfernt


if __name__ == "__main__":
    raise SystemExit(main())
