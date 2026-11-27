#!/usr/bin/env python3
"""Einen Kommentar schreiben lassen - oder von Hand ablegen.

    uv run skripte/kommentar.py                      # Managerkommentar mit dem Modell aus der .env
    uv run skripte/kommentar.py --trocken            # nur den Prompt zeigen, kein Modell
    uv run skripte/kommentar.py --aus-datei text.md --modell "Name des Modells"

--aus-datei legt einen Text ab, der anderswo entstanden ist - etwa in einer
Claude-Code-Sitzung, in der das Modell den Prompt gelesen hat. Der Modellname
steht dann dabei, damit der Leser weiss, wer sprach.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

WURZEL = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(WURZEL / "src"))

from portfolio_agent.datenbank import migriere  # noqa: E402
from portfolio_agent.konfiguration import konfiguration  # noqa: E402


def main() -> int:
    zerleger = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    zerleger.add_argument("--trocken", action="store_true", help="Prompt zeigen, kein Modell rufen.")
    zerleger.add_argument("--aus-datei", type=Path, help="Fertigen Text ablegen statt ein Modell zu rufen.")
    zerleger.add_argument("--modell", help="Modellname zur Datei (Pflicht bei --aus-datei).")
    argumente = zerleger.parse_args()
    migriere(still=True)

    from datetime import date

    from portfolio_agent.kommentar.manager import (
        PROMPT_VERSION, Kommentar, baue_eingaben, baue_prompt, erstelle_kommentar,
        pruefe_text, speichere_kommentar,
    )
    from portfolio_agent.kommentar.modell import modell_aus_konfiguration
    from portfolio_agent.oberflaeche.app import analysedaten

    konf = konfiguration()
    daten = analysedaten()
    if not daten.get("vorhanden"):
        print("Kein Schnappschuss - nichts zu kommentieren.")
        return 1
    eingaben = baue_eingaben(daten, konf.kommentar_mit_betraegen)

    if argumente.trocken:
        print(baue_prompt(eingaben))
        return 0

    if argumente.aus_datei:
        if not argumente.modell:
            print("--aus-datei braucht --modell.")
            return 1
        text = argumente.aus_datei.read_text(encoding="utf-8").strip()
        k = Kommentar(art="manager", datum=date.today(), modell=argumente.modell,
                      prompt_version=PROMPT_VERSION, text=text, eingaben=eingaben,
                      hinweise=pruefe_text(text))
        speichere_kommentar(k)
        print(f"Abgelegt: Managerkommentar vom {k.datum}, Modell {k.modell}.")
        for h in k.hinweise:
            print(f"  Hinweis: {h}")
        return 0

    modell, grund = modell_aus_konfiguration(konf.kommentar_modell, konf.anthropic_api_key,
                                             konf.ollama_adresse)
    if modell is None:
        print(f"Kein Modell: {grund}")
        return 1
    k = erstelle_kommentar(modell, daten, konf.kommentar_mit_betraegen)
    speichere_kommentar(k)
    print(f"Managerkommentar vom {k.datum}, Modell {k.modell}, {len(k.text.split())} Wörter.")
    for h in k.hinweise:
        print(f"  Hinweis: {h}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
