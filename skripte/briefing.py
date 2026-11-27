#!/usr/bin/env python3
"""Das morgendliche Briefing erstellen - oder erst einmal nur ansehen.

    uv run skripte/briefing.py --trocken          # zeigt, was das Modell bekaeme
    uv run skripte/briefing.py --trocken --roh    # dasselbe als JSON
    uv run skripte/briefing.py                    # ruft das Modell und legt ab
    uv run skripte/briefing.py --tage 3           # festes Fenster
    uv run skripte/briefing.py --aus-datei text.md --modell "von Hand"
    uv run skripte/briefing.py --aus-datei text.md --eingaben lage.json

Ohne ``--tage`` reicht das Fenster bis zum letzten Briefing zurueck, hoechstens
vier Tage - faellt der Lauf uebers Wochenende aus, greift der Montag drei Tage
zurueck statt einen.

Ohne KOMMENTAR_MODELL gibt es kein Briefing - dann sagt das Skript, warum,
statt eines zu erfinden. ``--trocken`` braucht kein Modell und ist der Weg,
die Vorsortierung anzusehen, bevor irgendetwas den Rechner verlaesst.

``--eingaben`` legt einen Text zusammen mit der Eingabe ab, gegen die er
geschrieben wurde (vorher mit ``--roh`` gesichert). Ohne diese Angabe wird
die Lage neu berechnet, und weil das Fenster mitwandert, gehoerte der Text
dann zu einer anderen Eingabe als seiner eigenen - die Pruefregeln merken
das, aber richtig ist es damit noch nicht.
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import date
from pathlib import Path

WURZEL = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(WURZEL / "src"))

from portfolio_agent.datenbank import migriere  # noqa: E402
from portfolio_agent.kommentar.briefing import (  # noqa: E402
    Briefinglage, baue_prompt, briefingfenster, briefinglage, erstelle_briefing,
    letztes_briefing, merke_meldungen, pruefe_text)
from portfolio_agent.kommentar.manager import Kommentar, speichere_kommentar  # noqa: E402
from portfolio_agent.kommentar.modell import modell_aus_konfiguration  # noqa: E402
from portfolio_agent.konfiguration import konfiguration  # noqa: E402


def _lage(tage: int, hoechstzahl: int):
    lage = briefinglage(tage, hoechstzahl)
    if lage is None:
        raise SystemExit("Noch kein Schnappschuss - erst abrufen.")
    return lage


def _zeige(lage) -> None:
    meldungen = lage.eingaben["meldungen"]
    print(f"{len(meldungen)} Geschichten, {len(lage.kennungen)} Meldungen dahinter.")
    print(f"Ausgelassen: {lage.eingaben['ausgelassen']}\n")
    for eintrag in meldungen:
        marken = [eintrag["art"]]
        if eintrag["inhalt"]:
            marken.append("Volltext")
        if eintrag["weitere_fassungen"]:
            marken.append(f"+{eintrag['weitere_fassungen']} Fassungen")
        if not eintrag["neu"]:
            marken.append("Fortsetzung")
        print(f"  {eintrag['gewicht'] or '-':>7}  {eintrag['firma'][:22]:<22} "
              f"[{', '.join(marken)}]")
        print(f"           {eintrag['schlagzeile'][:96]}")


def main() -> int:
    zerleger = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    zerleger.add_argument("--tage", type=int, default=None,
                          help="Fenster in Tagen. Ohne Angabe: die Luecke seit "
                               "dem letzten Briefing, hoechstens vier Tage.")
    zerleger.add_argument("--hoechstzahl", type=int, default=30)
    zerleger.add_argument("--trocken", action="store_true",
                          help="Nur zeigen, was das Modell bekaeme.")
    zerleger.add_argument("--roh", action="store_true", help="Als JSON ausgeben.")
    zerleger.add_argument("--prompt", action="store_true",
                          help="Den vollstaendigen Prompt ausgeben.")
    zerleger.add_argument("--aus-datei", type=Path, default=None,
                          help="Einen von Hand geschriebenen Text ablegen.")
    zerleger.add_argument("--modell", default=None,
                          help="Bezeichnung des Modells fuer --aus-datei.")
    zerleger.add_argument("--eingaben", type=Path, default=None,
                          help="Die Eingabe, gegen die der Text geschrieben wurde "
                               "(aus --roh). Ohne sie wird neu berechnet.")
    argumente = zerleger.parse_args()
    migriere(still=True)

    if argumente.eingaben:
        gesichert = json.loads(argumente.eingaben.read_text())
        lage = Briefinglage(eingaben=gesichert,
                            kennungen=tuple(gesichert.get("_kennungen") or ()))
    else:
        tage = argumente.tage if argumente.tage is not None else briefingfenster(
            date.today(), letztes_briefing())
        lage = _lage(tage, argumente.hoechstzahl)

    if argumente.prompt:
        print(baue_prompt(lage.eingaben))
        return 0
    if argumente.roh:
        # Die Kennungen liegen mit unter einem Namen mit Unterstrich: sie
        # gehoeren nicht in den Prompt, aber wer die Eingabe sichert, braucht
        # sie, damit das Gedaechtnis spaeter das ganze Buendel kennt.
        print(json.dumps({**lage.eingaben, "_kennungen": list(lage.kennungen)},
                         ensure_ascii=False, indent=1))
        return 0
    if argumente.trocken:
        _zeige(lage)
        return 0

    if argumente.aus_datei:
        text = argumente.aus_datei.read_text()
        lage.eingaben.pop("_kennungen", None)
        briefing = Kommentar(art="briefing", datum=date.today(),
                             modell=argumente.modell or "von Hand",
                             prompt_version="briefing-2", text=text,
                             eingaben=lage.eingaben,
                             hinweise=pruefe_text(text, lage.eingaben))
    else:
        konf = konfiguration()
        modell, grund = modell_aus_konfiguration(
            konf.kommentar_modell, konf.anthropic_api_key, konf.ollama_adresse)
        if modell is None:
            print(f"Kein Modell: {grund}")
            print("Mit --trocken laesst sich die Vorsortierung trotzdem ansehen.")
            return 1
        briefing = erstelle_briefing(modell, lage)

    speichere_kommentar(briefing)
    merke_meldungen(briefing.datum, lage.kennungen)
    print(f"Abgelegt: Briefing vom {briefing.datum}, Modell {briefing.modell}, "
          f"{len(briefing.text.split())} Woerter.")
    for hinweis in briefing.hinweise:
        print(f"  Hinweis: {hinweis}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
