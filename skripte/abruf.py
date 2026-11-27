#!/usr/bin/env python3
"""Der taegliche Abruf. Erzeugt den Tagesschnappschuss.

    uv run skripte/abruf.py                  # Trade Republic, voller Lauf
    uv run skripte/abruf.py --koppeln        # einmalig, interaktiv, mit 2FA
    uv run skripte/abruf.py --csv bestand.csv --csv-transaktionen buchungen.csv
    uv run skripte/abruf.py --nur-fondsbestaende

Dies ist der Lauf, der als Dienst startet. Er verlangt keine Eingabe: die
Geraetekopplung ist einmalig und laeuft getrennt. Faellt der Abruf aus, sind
die Zahlen von gestern - was bei einem Depot vollkommen reicht - und der Grund
steht im Abrufprotokoll.
"""

from __future__ import annotations

import argparse
import logging
import sys
from datetime import date
from pathlib import Path

WURZEL = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(WURZEL / "src"))

from portfolio_agent.abruf.csv_quelle import CSVQuelle  # noqa: E402
from portfolio_agent.abruf.lauf import (  # noqa: E402
    Laufergebnis, fuehre_abruf_aus, hole_abschluesse, hole_fondsbestaende,
    hole_kennzahlen, hole_nachrichten, hole_stammdaten_nach,
    lies_bestandsdatei_von_hand, ordne_namen_zu,
)
from portfolio_agent.abruf.tageslauf import (  # noqa: E402
    buchungen_ab, nachrichtenquellen, voller_lauf,
)
from portfolio_agent.abruf.trade_republic import TradeRepublicQuelle  # noqa: E402
from portfolio_agent.datenbank import migriere  # noqa: E402
from portfolio_agent.konfiguration import konfiguration  # noqa: E402
from portfolio_agent.finanzen.edgar import EdgarQuelle  # noqa: E402

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    stream=sys.stderr,
)
protokoll = logging.getLogger("abruf")


def main() -> int:
    zerleger = argparse.ArgumentParser(description=__doc__,
                                       formatter_class=argparse.RawDescriptionHelpFormatter)
    zerleger.add_argument("--koppeln", action="store_true",
                          help="einmalige interaktive Geraetekopplung mit 2FA")
    zerleger.add_argument("--csv", type=Path,
                          help="Positionen aus CSV statt vom Broker")
    zerleger.add_argument("--csv-transaktionen", type=Path,
                          help="Buchungen aus CSV")
    zerleger.add_argument("--nur-fondsbestaende", action="store_true",
                          help="nur die Bestandsdateien der Emittenten holen")
    zerleger.add_argument("--ohne-fondsbestaende", action="store_true",
                          help="Bestandsdateien der Emittenten auslassen")
    zerleger.add_argument("--tage", type=int, default=None,
                          help=("Buchungen der letzten N Tage. Ohne Angabe ab "
                                "der juengsten bereits erfassten Buchung, beim "
                                "Erstlauf die volle Historie."))
    zerleger.add_argument("--bestandsdatei", type=Path,
                          help="eine von Hand geladene Bestandsdatei aufnehmen")
    zerleger.add_argument("--fonds-isin",
                          help="ISIN des Fonds zu --bestandsdatei")
    zerleger.add_argument("--emittent",
                          help="Haus zu --bestandsdatei, falls nicht hinterlegt")
    zerleger.add_argument("--nur-finanzen", action="store_true",
                          help="Nur Kennzahlen (Broker) und Abschluesse (SEC) holen.")
    zerleger.add_argument("--cik-erneut", action="store_true",
                          help="Firmen ohne SEC-Nummer noch einmal im Verzeichnis suchen.")
    zerleger.add_argument("--nur-nachrichten", action="store_true",
                          help="Nur Google News zu den Positionen holen, kein Broker.")
    zerleger.add_argument("--namen-erneut", action="store_true",
                          help="Firmen aus Fondsbestaenden, zu denen bisher "
                               "keine ISIN belegbar war, noch einmal suchen. "
                               "Sinnvoll, wenn die Pruefregeln sich geaendert "
                               "haben - sonst bliebe die erste Ablehnung "
                               "endgueltig.")
    zerleger.add_argument("--stichtag", type=date.fromisoformat,
                          help="Stichtag des Schnappschusses, sonst heute")
    argumente = zerleger.parse_args()

    konf = konfiguration()
    migriere(still=True)
    tag = argumente.stichtag or date.today()

    if argumente.koppeln:
        TradeRepublicQuelle(konf.tr_telefonnummer, konf.tr_pin,
                            konf.tr_sitzungsdatei, konf.tr_login_v2).koppeln()
        return 0

    if argumente.bestandsdatei:
        if not argumente.fonds_isin:
            print("--bestandsdatei braucht --fonds-isin.")
            return 1
        zeilen = lies_bestandsdatei_von_hand(
            argumente.fonds_isin.upper(), argumente.bestandsdatei,
            argumente.emittent, tag,
        )
        print(f"{zeilen} Zeilen zu {argumente.fonds_isin.upper()} "
              f"zum {tag} aufgenommen.")
        return 0

    if argumente.namen_erneut:
        quelle = TradeRepublicQuelle(konf.tr_telefonnummer, konf.tr_pin,
                                     konf.tr_sitzungsdatei, konf.tr_login_v2)
        ergebnis = Laufergebnis(stichtag=tag)
        try:
            ordne_namen_zu(quelle, ergebnis, erneut=True)
            hole_stammdaten_nach(quelle, ergebnis)
        finally:
            quelle.schliessen()
        print(f"{ergebnis.namen_zugeordnet} Firmen zugeordnet, "
              f"{ergebnis.namen_offen} weiter offen.")
        return 0

    if argumente.nur_finanzen:
        ergebnis = Laufergebnis(stichtag=tag)
        quelle = TradeRepublicQuelle(konf.tr_telefonnummer, konf.tr_pin,
                                     konf.tr_sitzungsdatei, konf.tr_login_v2)
        try:
            hole_kennzahlen(quelle, ergebnis)
        finally:
            quelle.schliessen()
        print(f"Kennzahlen zu {ergebnis.kennzahlen} Einzelwerten.")
        if konf.sec_kontakt:
            neu = hole_abschluesse(EdgarQuelle(konf.sec_kontakt), ergebnis,
                                   cik_erneut=argumente.cik_erneut)
            print(f"Abschluesse: {ergebnis.abschluesse} Werte, {neu} neu, "
                  f"{ergebnis.ciks_gefunden} SEC-Nummern neu gefunden.")
        for warnung in ergebnis.warnungen:
            print(f"  {warnung}")
        return 0

    if argumente.nur_nachrichten:
        ergebnis = Laufergebnis(stichtag=tag)
        neu = hole_nachrichten(nachrichtenquellen(konf), ergebnis)
        print(f"{ergebnis.nachrichten} Meldungen gelesen, {neu} neu.")
        for warnung in ergebnis.warnungen:
            print(f"  {warnung}")
        return 0

    if argumente.nur_fondsbestaende:
        gezaehlt = hole_fondsbestaende(tag)
        print(f"Fondsbestaende zu {len(gezaehlt)} Fonds gelesen "
              f"({sum(gezaehlt.values())} Zeilen).")
        return 0

    if argumente.csv:
        quelle = CSVQuelle(argumente.csv, argumente.csv_transaktionen, tag)
    else:
        # DEPOT_QUELLE aus der .env: Trade Republic oder die CSV aus der Einrichtung
        from portfolio_agent.abruf.wahl import depotquelle
        quelle = depotquelle(konf, tag)

    vollzug = voller_lauf(
        konf, quelle,
        stichtag=tag,
        transaktionen_seit=buchungen_ab(argumente.tage, tag),
        mit_fondsbestaenden=not argumente.ohne_fondsbestaende,
        cik_erneut=argumente.cik_erneut,
    )
    ergebnis = vollzug.ergebnis
    neue_meldungen = vollzug.neue_meldungen
    print(f"Abschluesse: {ergebnis.abschluesse} Werte, "
          f"{vollzug.neue_abschluesse} neu, "
          f"{ergebnis.ciks_gefunden} SEC-Nummern neu gefunden.")

    print(f"Abruf {ergebnis.stichtag} ueber {quelle.schluessel}:")
    print(f"  Positionen     {ergebnis.positionen}")
    print(f"  Transaktionen  {ergebnis.transaktionen}")
    print(f"  Kurse          {ergebnis.kurse}")
    print(f"  Dokumente      {ergebnis.dokumente}")
    print(f"  Nachrichten    {ergebnis.nachrichten} ({neue_meldungen} neu ueber Google News)")
    print(f"  Kennzahlen     {ergebnis.kennzahlen} Einzelwerte")
    print(f"  Abschluesse    {ergebnis.abschluesse} Werte"
          + ("" if konf.sec_kontakt else " (SEC_KONTAKT nicht gesetzt - SEC nicht abgefragt)"))
    print(f"  Termine        {ergebnis.ereignisse}")
    print(f"  Kurshistorie   {ergebnis.kurspunkte} Punkte")
    print(f"  Fondsbestaende {len(ergebnis.fondsbestaende)} Fonds, "
          f"{sum(ergebnis.fondsbestaende.values())} Zeilen")
    if vollzug.briefing:
        print(f"  Briefing       {vollzug.briefing}")

    if ergebnis.neue_firmen:
        print("  neu angelegte Firmen:")
        for firma in ergebnis.neue_firmen:
            print(f"    {firma}")

    if ergebnis.warnungen:
        print("  Warnungen:")
        for warnung in ergebnis.warnungen:
            print(f"    {warnung}")

    if not ergebnis.erfolgreich:
        print("  Kein Schnappschuss erzeugt.")
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
