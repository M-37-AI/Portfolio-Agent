#!/usr/bin/env python3
"""Spielt den Demo-Seed ein und zeigt den Punkt des Projekts in einer Zahl.

Aufruf: uv run skripte/seeden.py

Die Fondsbestaende sind absichtlich unvollstaendig. Der Seed ist erst dann ein
guter Seed, wenn er zeigt, was die Durchschau NICHT aufloesen konnte.
"""

from __future__ import annotations

import argparse
import sys
from datetime import date, timedelta
from decimal import Decimal
from pathlib import Path

WURZEL = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(WURZEL / "src"))
sys.path.insert(0, str(WURZEL / "skripte"))

from demodaten import (  # noqa: E402
    ALIASSE, BESTAND, BESTAND_JAHRESENDE, FIRMEN, FONDSBESTAENDE, FONDSKOSTEN,
    JAHRESKURSE, STEUERABZUEGE, TRANSAKTIONEN, VERLUSTTOEPFE, WERTPAPIERE,
    ZIELALLOKATION,
)
from portfolio_agent.darstellung import deutsch, eur, prozent  # noqa: E402
from portfolio_agent.datenbank import migriere, verbindung  # noqa: E402
from portfolio_agent.durchschau import rechne_durchschau  # noqa: E402
from portfolio_agent.konfiguration import konfiguration  # noqa: E402
from portfolio_agent.speicher import (  # noqa: E402
    depotpositionen, firmenindex, firmennamen, fondsbestaende,
    indexzusammensetzungen, neuester_schnappschuss,
)
from portfolio_agent.zuordnung import ordne_zu, stammform  # noqa: E402

STICHTAG = date.today()
# Emittenten veroeffentlichen mit Verzoegerung; ein Bestand von gestern ist der
# Normalfall, kein Fehler.
BESTANDSSTICHTAG = STICHTAG - timedelta(days=1)


def _leeren(zeiger) -> None:
    for tabelle in (
        "fondsbestand", "indexzusammensetzung", "bestand", "schnappschuss",
        "zielallokation", "kurs", "transaktion", "steuerabzug", "verlusttopf",
        "vorabpauschale", "fondskosten", "prognose", "prognose_abgelehnt",
        "klassifikation", "firma_alias",
        "firma_isin", "wertpapier", "firma",
    ):
        zeiger.execute(f"delete from {tabelle}")


def main() -> int:
    zerleger = argparse.ArgumentParser(description=__doc__)
    zerleger.add_argument("--auch-betrieb", action="store_true")
    argumente = zerleger.parse_args()

    konf = konfiguration()
    if konf.ist_betrieb and not argumente.auch_betrieb:
        print("Umgebung ist 'betrieb'. Der Demo-Seed ueberschreibt echte Daten; "
              "zum Erzwingen --auch-betrieb angeben.")
        return 1

    migriere(still=True)

    with verbindung() as verb, verb.cursor() as zeiger:
        _leeren(zeiger)

        for firmen_id, name, isins, sektor, land, waehrung in FIRMEN:
            zeiger.execute(
                "insert into firma (firmen_id, name, stammform) values (%s, %s, %s)",
                (firmen_id, name, stammform(name)),
            )
            for isin in isins:
                zeiger.execute(
                    "insert into firma_isin (isin, firmen_id, quelle) "
                    "values (%s, %s, 'demo')",
                    (isin, firmen_id),
                )
            if sektor or land or waehrung:
                zeiger.execute(
                    "insert into klassifikation "
                    "(firmen_id, sektor, land, region, waehrung, quelle, stand) "
                    "values (%s, %s, %s, %s, %s, 'demo', %s)",
                    (firmen_id, sektor, land,
                     "Nordamerika" if land == "US" else "Europa" if land else None,
                     waehrung, STICHTAG),
                )

        for alias, firmen_id in ALIASSE:
            zeiger.execute(
                "insert into firma_alias (alias, firmen_id, stammform, quelle) "
                "values (%s, %s, %s, 'demo')",
                (alias, firmen_id, stammform(alias)),
            )

        for zeile in WERTPAPIERE:
            zeiger.execute(
                """
                insert into wertpapier (isin, name, art, waehrung, replikationsart,
                                        index_name, teilfreistellung_art, emittent,
                                        firmen_id)
                values (%s, %s, %s, %s, %s, %s, %s, %s, %s)
                """,
                zeile,
            )

        zeiger.execute(
            "insert into schnappschuss (stichtag, quelle, vollstaendig, meldung) "
            "values (%s, 'demo', true, 'Demo-Seed') returning schnappschuss_id",
            (STICHTAG,),
        )
        schnappschuss_id = zeiger.fetchone()["schnappschuss_id"]

        for isin, rohtext, stueck, kurs, waehrung, wert in BESTAND:
            zeiger.execute(
                "insert into bestand (schnappschuss_id, isin, rohtext_name, stueck, "
                "kurs, waehrung, wert_eur) values (%s, %s, %s, %s, %s, %s, %s)",
                (schnappschuss_id, isin, rohtext, stueck, kurs, waehrung, wert),
            )
            zeiger.execute(
                "insert into kurs (isin, datum, kurs, waehrung, quelle) "
                "values (%s, %s, %s, %s, 'demo') on conflict do nothing",
                (isin, STICHTAG, kurs, waehrung),
            )

        verb.commit()

        # Die Zuordnung laeuft im Seed ueber denselben Code wie im Betrieb.
        # Ein Seed mit handverdrahteten Firmen-IDs wuerde nichts beweisen.
        index = firmenindex()
        unsicher = 0
        unbekannt = 0
        for fonds_isin, zeilen in FONDSBESTAENDE.items():
            for nummer, (rohtext, isin, gewicht) in enumerate(zeilen, start=1):
                z = ordne_zu(rohtext, index, isin)
                unsicher += int(z.firmen_id is not None and not z.sicher)
                unbekannt += int(z.firmen_id is None and z.topf is None)
                zeiger.execute(
                    """
                    insert into fondsbestand
                        (fonds_isin, stichtag, laufende_nr, rohtext_name, titel_isin,
                         gewicht, firmen_id, zuordnungsart, zuordnung_sicher,
                         zuordnung_guete, zuordnung_begruendung, topf)
                    values (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                    """,
                    (fonds_isin, BESTANDSSTICHTAG, nummer, rohtext, isin, gewicht,
                     z.firmen_id, z.art.value, z.sicher, z.guete, z.begruendung,
                     z.topf.value if z.topf else None),
                )

        _historie(zeiger)

        for achse, schluessel, soll in ZIELALLOKATION:
            zeiger.execute(
                "insert into zielallokation (achse, schluessel, sollgewicht, "
                "gueltig_ab, notiz) values (%s, %s, %s, %s, 'Demo-Zielallokation')",
                (achse, schluessel, soll, STICHTAG - timedelta(days=365)),
            )
        verb.commit()

    _bericht(unsicher, unbekannt)
    return 0


def _historie(zeiger) -> None:
    """Buchungen, Jahreskurse und Steuerstaende fuer die Stufen 3 und 4."""
    for zeile in TRANSAKTIONEN:
        zeiger.execute(
            """
            insert into transaktion (transaktion_id, isin, datum, art, stueck,
                                     kurs, betrag_eur, gebuehren_eur,
                                     steuern_eur, waehrung, quelle)
            values (%s, %s, %s, %s, %s, %s, %s, %s, %s, 'EUR', 'demo')
            """,
            zeile,
        )

    for isin, datum, kurs in JAHRESKURSE:
        zeiger.execute(
            "insert into kurs (isin, datum, kurs, waehrung, quelle) "
            "values (%s, %s, %s, 'EUR', 'demo') on conflict do nothing",
            (isin, datum, kurs),
        )

    # Ein zweiter Schnappschuss zum Jahresende: die Vorabpauschale braucht die
    # Stueckzahl zum 31.12., nicht die von heute.
    zeiger.execute(
        "insert into schnappschuss (stichtag, quelle, vollstaendig, meldung) "
        "values ('2025-12-30', 'demo', true, 'Jahresende') "
        "returning schnappschuss_id"
    )
    jahresende = zeiger.fetchone()["schnappschuss_id"]
    for isin, stueck, kurs, wert in BESTAND_JAHRESENDE:
        zeiger.execute(
            "insert into bestand (schnappschuss_id, isin, rohtext_name, stueck, "
            "kurs, waehrung, wert_eur) values (%s, %s, %s, %s, %s, 'EUR', %s)",
            (jahresende, isin, isin, stueck, kurs, wert),
        )

    for art, betrag, stand_am in STEUERABZUEGE:
        zeiger.execute(
            "insert into steuerabzug (jahr, art, betrag_eur, stand_am, quelle) "
            "values (%s, %s, %s, %s, 'Brokermeldung')",
            (STICHTAG.year, art, betrag, stand_am),
        )
    for art, betrag, stand_am in VERLUSTTOEPFE:
        zeiger.execute(
            "insert into verlusttopf (art, jahr, stand_eur, stand_am, quelle) "
            "values (%s, %s, %s, %s, 'Jahressteuerbescheinigung')",
            (art, STICHTAG.year, betrag, stand_am),
        )
    for isin, ter, transaktionskosten in FONDSKOSTEN:
        zeiger.execute(
            "insert into fondskosten (isin, ter, transaktionskosten, stand, quelle) "
            "values (%s, %s, %s, %s, 'Basisinformationsblatt')",
            (isin, ter, transaktionskosten, STICHTAG.replace(month=1, day=31)),
        )


def _bericht(unsicher: int, unbekannt: int) -> None:
    schnappschuss = neuester_schnappschuss()
    positionen = depotpositionen(schnappschuss["schnappschuss_id"])
    stand = schnappschuss["stichtag"]
    fonds = [p.isin for p in positionen if p.art == "fonds" and p.replikationsart != "swap"]
    indizes = [p.index_name for p in positionen if p.replikationsart == "swap" and p.index_name]

    ergebnis = rechne_durchschau(
        positionen, fondsbestaende(fonds, stand), indexzusammensetzungen(indizes, stand),
        namen=firmennamen(), stichtag=stand,
    )

    gesamt = ergebnis.gesamtwert_eur
    groesste_position = max(positionen, key=lambda p: p.wert_eur)
    nvidia = next(k for k in ergebnis.klumpen if k.schluessel == "nvidia")
    alphabet = next(k for k in ergebnis.klumpen if k.schluessel == "alphabet")
    direkt_nvidia = next(p.wert_eur for p in positionen if p.isin == "US67066G1040")
    direkt_alphabet = next(p.wert_eur for p in positionen if p.isin == "US02079K3059")

    print()
    print("Demo-Seed eingespielt.")
    print(f"  Umgebung        {konfiguration().umgebung}")
    print(f"  Stichtag        {stand}")
    print(f"  Depotwert       {deutsch(gesamt)} EUR")
    print(f"  Positionen      {len(positionen)}")
    print()
    print("Der Punkt des Projekts, in einer Zahl:")
    print()
    print(f"  NVIDIA steht im Depotauszug mit {deutsch(direkt_nvidia)} EUR "
          f"= {prozent(direkt_nvidia / gesamt)}.")
    print(f"  Effektiv, durch alle Fonds hindurch, sind es "
          f"{deutsch(nvidia.wert_eur)} EUR = {prozent(ergebnis.gewicht(nvidia))} "
          f"aus {nvidia.quellenzahl} Quellen.")
    print()
    print(f"  Alphabet A und C sind zwei ISINs und ein Klumpen: "
          f"{prozent(ergebnis.gewicht(alphabet))} "
          f"statt sichtbarer {prozent(direkt_alphabet / gesamt)}.")
    print()
    print(f"  Groesste sichtbare Position: {groesste_position.rohtext_name} "
          f"mit {prozent(groesste_position.wert_eur / gesamt)}.")
    print()
    print("Und was die Durchschau nicht aufloesen konnte:")
    print()
    print(f"  aufgeloest       {prozent(ergebnis.aufloesungsquote)} "
          f"({deutsch(ergebnis.aufgeloest_eur)} EUR)")
    print(f"  nicht aufgeloest {prozent(1 - ergebnis.aufloesungsquote)} "
          f"({deutsch(ergebnis.nicht_aufgeloest_eur)} EUR)")
    nach_grund: dict[str, Decimal] = {}
    for posten in ergebnis.rest:
        nach_grund[posten.grund.value] = nach_grund.get(posten.grund.value, Decimal(0)) + posten.wert_eur
    for grund, wert in sorted(nach_grund.items(), key=lambda p: -abs(p[1])):
        print(f"      {grund:20} {deutsch(wert):>13} EUR  "
              f"{prozent(wert / gesamt):>8}")
    print()
    print(f"  unscharfe Zuordnungen (als unsicher markiert): {unsicher}")
    print(f"  gar nicht zuzuordnen:                          {unbekannt}")
    print(f"  Probe (Teile = Ganzes):                        {ergebnis.geht_auf}")
    print()


if __name__ == "__main__":
    raise SystemExit(main())
