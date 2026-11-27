#!/usr/bin/env python3
"""Rechnet die Vorabpauschale eines Jahres und schreibt sie weg.

    uv run skripte/vorabpauschale.py --jahr 2025
    uv run skripte/vorabpauschale.py --jahr 2025 --trocken

Laeuft einmal im Januar. Der Posten wird zum Jahreswechsel faellig; wer ihn im
Dezember kennt, kann noch etwas tun - im Februar nicht mehr.

Gebraucht werden je Fonds der Ruecknahmepreis am ersten und am letzten
Handelstag des Jahres. Fehlt einer, wird der Fonds uebersprungen und genannt.
Ein aus dem naechstbesten Kurs geschaetzter Basisertrag saehe aus wie eine
Zahl und waere eine Vermutung.
"""

from __future__ import annotations

import argparse
import sys
from datetime import date
from decimal import Decimal
from pathlib import Path

WURZEL = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(WURZEL / "src"))

from portfolio_agent.darstellung import deutsch  # noqa: E402
from portfolio_agent.datenbank import abfrage, eine_zeile, migriere, verbindung  # noqa: E402
from portfolio_agent.steuer.lage import lade_saetze  # noqa: E402
from portfolio_agent.steuer.saetze import Steuerparameterfehlt  # noqa: E402
from portfolio_agent.steuer.vorabpauschale import rechne_vorabpauschale  # noqa: E402


def _kurs_nahe(isin: str, ziel: date, richtung: str) -> tuple[Decimal, date] | None:
    """Naechster erfasster Kurs zum Jahresanfang bzw. -ende.

    Der erste und der letzte Handelstag sind selten der 1. Januar und der
    31. Dezember; gesucht wird deshalb der naechstgelegene Kurs innerhalb des
    Jahres.
    """
    if richtung == "anfang":
        zeile = eine_zeile(
            "select kurs, datum from kurs where isin = %(isin)s "
            "and datum >= %(von)s and datum <= %(bis)s "
            "order by datum asc limit 1",
            {"isin": isin, "von": date(ziel.year, 1, 1), "bis": date(ziel.year, 2, 15)},
        )
    else:
        zeile = eine_zeile(
            "select kurs, datum from kurs where isin = %(isin)s "
            "and datum >= %(von)s and datum <= %(bis)s "
            "order by datum desc limit 1",
            {"isin": isin, "von": date(ziel.year, 11, 15), "bis": date(ziel.year, 12, 31)},
        )
    return (Decimal(zeile["kurs"]), zeile["datum"]) if zeile else None


def main() -> int:
    zerleger = argparse.ArgumentParser(description=__doc__,
                                       formatter_class=argparse.RawDescriptionHelpFormatter)
    zerleger.add_argument("--jahr", type=int, default=date.today().year - 1)
    zerleger.add_argument("--trocken", action="store_true",
                          help="nur rechnen und anzeigen, nichts schreiben")
    argumente = zerleger.parse_args()
    jahr = argumente.jahr

    migriere(still=True)
    try:
        saetze = lade_saetze(date(jahr, 12, 31))
        saetze.basiszins_fuer(jahr)
    except Steuerparameterfehlt as fehler:
        print(fehler)
        return 1

    fonds = abfrage(
        """
        select distinct w.isin, w.name, w.teilfreistellung_art
        from wertpapier w
        join bestand b on b.isin = w.isin
        where w.art = 'fonds'
        order by w.name
        """
    )
    if not fonds:
        print("Keine Fondspositionen erfasst.")
        return 0

    gerechnet, uebersprungen = [], []
    for eintrag in fonds:
        isin = eintrag["isin"]
        anfang = _kurs_nahe(isin, date(jahr, 1, 1), "anfang")
        ende = _kurs_nahe(isin, date(jahr, 12, 31), "ende")
        if anfang is None or ende is None:
            uebersprungen.append(
                (isin, eintrag["name"],
                 "kein Kurs zum Jahresanfang" if anfang is None
                 else "kein Kurs zum Jahresende")
            )
            continue

        stueck = eine_zeile(
            """
            select b.stueck from bestand b
            join schnappschuss s using (schnappschuss_id)
            where b.isin = %(isin)s and s.stichtag <= %(bis)s
            order by s.stichtag desc limit 1
            """,
            {"isin": isin, "bis": date(jahr, 12, 31)},
        )
        if stueck is None:
            uebersprungen.append((isin, eintrag["name"], "kein Bestand zum Jahresende"))
            continue

        ausschuettung = eine_zeile(
            "select coalesce(sum(betrag_eur), 0) as summe from transaktion "
            "where isin = %(isin)s and art = 'dividende' "
            "and extract(year from datum) = %(jahr)s",
            {"isin": isin, "jahr": jahr},
        )
        erwerb = eine_zeile(
            "select min(datum) as datum from transaktion "
            "where isin = %(isin)s and art = 'kauf'",
            {"isin": isin},
        )

        rechnung = rechne_vorabpauschale(
            isin=isin, jahr=jahr, stueck=Decimal(stueck["stueck"]),
            preis_anfang=anfang[0], preis_ende=ende[0], saetze=saetze,
            ausschuettung=Decimal(ausschuettung["summe"]),
            teilfreistellung_art=eintrag["teilfreistellung_art"],
            erwerbsdatum=erwerb["datum"] if erwerb else None,
        )
        gerechnet.append((eintrag["name"], anfang[1], ende[1], rechnung))

        if not argumente.trocken:
            with verbindung() as verb, verb.cursor() as zeiger:
                zeiger.execute(
                    """
                    insert into vorabpauschale
                        (isin, jahr, ruecknahmepreis_anfang, ruecknahmepreis_ende,
                         ausschuettung_eur, stueck, basisertrag_eur,
                         wertsteigerung_eur, betrag_eur, teilfreistellung_eur,
                         steuerpflichtig_eur)
                    values (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                    on conflict (isin, jahr) do update set
                        ruecknahmepreis_anfang = excluded.ruecknahmepreis_anfang,
                        ruecknahmepreis_ende   = excluded.ruecknahmepreis_ende,
                        ausschuettung_eur      = excluded.ausschuettung_eur,
                        stueck                 = excluded.stueck,
                        basisertrag_eur        = excluded.basisertrag_eur,
                        wertsteigerung_eur     = excluded.wertsteigerung_eur,
                        betrag_eur             = excluded.betrag_eur,
                        teilfreistellung_eur   = excluded.teilfreistellung_eur,
                        steuerpflichtig_eur    = excluded.steuerpflichtig_eur,
                        berechnet_am           = now()
                    """,
                    (isin, jahr, rechnung.preis_anfang, rechnung.preis_ende,
                     rechnung.ausschuettung, rechnung.stueck, rechnung.basisertrag,
                     rechnung.wertsteigerung, rechnung.betrag,
                     rechnung.teilfreistellung_eur, rechnung.steuerpflichtig),
                )
                verb.commit()

    print(f"Vorabpauschale {jahr} (Basiszins {saetze.basiszins_fuer(jahr):.4%})")
    print()
    summe = Decimal(0)
    for name, tag_anfang, tag_ende, rechnung in gerechnet:
        summe += rechnung.steuerpflichtig
        print(f"  {name}")
        print(f"    Kurse      {tag_anfang} {deutsch(rechnung.preis_anfang)} -> "
              f"{tag_ende} {deutsch(rechnung.preis_ende)}")
        print(f"    Betrag     {deutsch(rechnung.betrag)} EUR, davon "
              f"steuerpflichtig {deutsch(rechnung.steuerpflichtig)} EUR")
        print(f"    Herleitung {rechnung.begruendung}")
    print()
    print(f"  steuerpflichtig gesamt: {deutsch(summe)} EUR")

    if uebersprungen:
        print()
        print("  Uebersprungen - hier fehlen Kurse, und geraten wird nicht:")
        for isin, name, grund in uebersprungen:
            print(f"    {isin} {name}: {grund}")

    if argumente.trocken:
        print()
        print("  Trockenlauf, nichts geschrieben.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
