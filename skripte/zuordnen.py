#!/usr/bin/env python3
"""Rechnet die Zuordnung neu - auf gespeichertem Rohtext, ohne erneuten Abruf.

    uv run skripte/zuordnen.py                 # neu zuordnen und berichten
    uv run skripte/zuordnen.py --aufbauen      # zuvor fehlende Firmen anlegen
    uv run skripte/zuordnen.py --aufbauen --trocken

Zwei Arbeiten, die zusammengehoeren:

*Neu zuordnen* rechnet fuer jede gespeicherte Bestandszeile die Zuordnung noch
einmal. Genau dafuer bleibt der Rohtext erhalten: eine bessere Zuordnung, ein
neuer Alias oder eine korrigierte Firma wirken sich sofort aus, ohne dass eine
einzige Datei erneut geholt wird.

*Aufbauen* legt Firmen fuer Bestandszeilen an, die noch keiner zugeordnet sind.
Das ist ein Einrichtungsschritt und ausdruecklich kein Teil des naechtlichen
Laufs: aus Fondsbestaenden automatisch Firmen anzulegen wuerde bei einem
Weltfonds anderthalbtausend Beinahe-Dubletten erzeugen, die jede kuenftige
Zuordnung verschlechtern.

Zwei Vorkehrungen dagegen:

* Zusammengefasst wird nach Stammform. "NVIDIA" aus dem einen und "NVIDIA CORP"
  aus dem anderen Fonds ergeben eine Firma, nicht zwei.
* Was die bestehende Zuordnung ueberhaupt findet - exakt, gekuerzt oder
  unscharf - wird als Alias auf die vorhandene Firma gelegt statt neu angelegt.
  Unscharfe Treffer nur mit --auch-unscharf, weil sie raten.
"""

from __future__ import annotations

import argparse
import collections
import sys
from pathlib import Path

WURZEL = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(WURZEL / "src"))

from portfolio_agent.datenbank import abfrage, migriere, verbindung  # noqa: E402
from portfolio_agent.speicher import firmenindex  # noqa: E402
from portfolio_agent.zuordnung import Zuordnungsart, ordne_zu, stammform  # noqa: E402

_UNSICHER = (Zuordnungsart.NAME_UNSCHARF,)


def _firmen_id(name: str) -> str:
    import re

    kern = re.sub(r"[^a-z0-9]+", "_", stammform(name).lower()).strip("_")
    return kern[:60] or "unbenannt"


def _haeufigster(werte) -> str | None:
    gefiltert = [w for w in werte if w]
    if not gefiltert:
        return None
    return collections.Counter(gefiltert).most_common(1)[0][0]


def aufbauen(trocken: bool, auch_unscharf: bool) -> None:
    """Legt Firmen und Aliasse fuer bisher unzugeordnete Bestandszeilen an."""
    zeilen = abfrage(
        """
        select rohtext_name, titel_isin, sektor_roh, anlageklasse_roh,
               land_roh, waehrung_roh, sum(gewicht) as gewicht
        from fondsbestand
        where firmen_id is null and topf is null
        group by rohtext_name, titel_isin, sektor_roh, anlageklasse_roh,
                 land_roh, waehrung_roh
        """
    )
    if not zeilen:
        print("Keine unzugeordneten Bestandszeilen.")
        return

    # Nach Stammform buendeln - das ist die Sicherung gegen Dubletten.
    gruppen: dict[str, list[dict]] = collections.defaultdict(list)
    for zeile in zeilen:
        stamm = stammform(zeile["rohtext_name"])
        if stamm:
            gruppen[stamm].append(zeile)

    index = firmenindex()
    neue_firmen, neue_aliasse, uebersprungen = [], [], []

    for stamm, eintraege in sorted(gruppen.items()):
        # Der laengste Rohtext ist in aller Regel der vollstaendigste Name.
        name = max((e["rohtext_name"] for e in eintraege), key=len)
        isin = _haeufigster(e["titel_isin"] for e in eintraege)
        merkmale = {
            "sektor": _haeufigster(e["sektor_roh"] for e in eintraege),
            "land": _haeufigster(e["land_roh"] for e in eintraege),
            "waehrung": _haeufigster(e["waehrung_roh"] for e in eintraege),
        }

        zuordnung = ordne_zu(
            name, index, isin, _haeufigster(e["anlageklasse_roh"] for e in eintraege)
        )
        if zuordnung.firmen_id and zuordnung.art in _UNSICHER and not auch_unscharf:
            uebersprungen.append((name, zuordnung.firmen_id, zuordnung.guete))
            continue
        if zuordnung.firmen_id:
            neue_aliasse.append((name, stamm, zuordnung.firmen_id, zuordnung.art.value))
        else:
            neue_firmen.append((_firmen_id(name), name, stamm, isin, merkmale))

    print(f"Unzugeordnete Bestandszeilen: {len(zeilen)}")
    print(f"Zu Stammformen gebuendelt:     {len(gruppen)}")
    print()

    if neue_aliasse:
        print(f"Als Alias auf bestehende Firmen ({len(neue_aliasse)}):")
        for name, _, firmen_id, art in neue_aliasse:
            print(f"    {name!r:38} -> {firmen_id} ({art})")
        print()

    if neue_firmen:
        print(f"Neu anzulegen ({len(neue_firmen)}):")
        for firmen_id, name, _, isin, merkmale in neue_firmen[:200]:
            klass = "/".join(str(merkmale[k] or "-") for k in ("sektor", "land", "waehrung"))
            print(f"    {firmen_id:34} {name!r:40} {klass}")
        print()

    if uebersprungen:
        print(f"Uebersprungen, weil nur unscharf getroffen ({len(uebersprungen)}) - "
              "mit --auch-unscharf uebernehmen:")
        for name, firmen_id, guete in uebersprungen:
            print(f"    {name!r:38} ~ {firmen_id} (Aehnlichkeit {guete:.3f})")
        print()

    if trocken:
        print("Trockenlauf, nichts geschrieben.")
        return

    with verbindung() as verb, verb.cursor() as zeiger:
        for firmen_id, name, stamm, isin, merkmale in neue_firmen:
            zeiger.execute(
                "insert into firma (firmen_id, name, stammform, notiz) "
                "values (%s, %s, %s, 'aus Fondsbestand aufgebaut') "
                "on conflict (firmen_id) do nothing",
                (firmen_id, name, stamm),
            )
            if isin:
                zeiger.execute(
                    "insert into firma_isin (isin, firmen_id, quelle) "
                    "values (%s, %s, 'fondsbestand') on conflict (isin) do nothing",
                    (isin, firmen_id),
                )
            # Sektor, Land und Waehrung liefert die Bestandsdatei mit. Sie hier
            # zu uebernehmen kostet nichts und macht die Verdichtung nach
            # Sektor und Land ueberhaupt erst moeglich.
            if any(merkmale.values()):
                zeiger.execute(
                    """
                    insert into klassifikation
                        (firmen_id, sektor, land, waehrung, quelle, stand)
                    values (%s, %s, %s, %s, 'Bestandsdatei', current_date)
                    on conflict (firmen_id) do update set
                        sektor   = coalesce(klassifikation.sektor, excluded.sektor),
                        land     = coalesce(klassifikation.land, excluded.land),
                        waehrung = coalesce(klassifikation.waehrung, excluded.waehrung)
                    """,
                    (firmen_id, merkmale["sektor"], merkmale["land"],
                     merkmale["waehrung"]),
                )

        for name, stamm, firmen_id, _ in neue_aliasse:
            zeiger.execute(
                "insert into firma_alias (alias, firmen_id, stammform, quelle) "
                "values (%s, %s, %s, 'aufgebaut') on conflict do nothing",
                (name, firmen_id, stamm),
            )
        verb.commit()

    print(f"{len(neue_firmen)} Firmen und {len(neue_aliasse)} Aliasse angelegt.")


def neu_zuordnen(trocken: bool) -> None:
    """Rechnet die Zuordnung aller Bestandszeilen aus dem Rohtext neu."""
    index = firmenindex()
    zeilen = abfrage(
        "select fonds_isin, stichtag, laufende_nr, rohtext_name, titel_isin, "
        "anlageklasse_roh, firmen_id from fondsbestand"
    )

    aenderungen = []
    verteilung: collections.Counter = collections.Counter()
    for zeile in zeilen:
        neu = ordne_zu(zeile["rohtext_name"], index, zeile["titel_isin"],
                       zeile["anlageklasse_roh"])
        verteilung[neu.art.value] += 1
        if neu.firmen_id != zeile["firmen_id"]:
            aenderungen.append((zeile, neu))

    print(f"Bestandszeilen: {len(zeilen)}")
    for art, anzahl in verteilung.most_common():
        print(f"    {anzahl:5}  {art}")
    print()
    print(f"Geaenderte Zuordnungen: {len(aenderungen)}")
    for zeile, neu in aenderungen[:15]:
        vorher = zeile["firmen_id"] or "(keine)"
        print(f"    {zeile['rohtext_name']!r:38} {vorher} -> {neu.firmen_id} ({neu.art.value})")
    if len(aenderungen) > 15:
        print(f"    ... und {len(aenderungen) - 15} weitere")

    if trocken:
        print()
        print("Trockenlauf, nichts geschrieben.")
        return

    with verbindung() as verb, verb.cursor() as zeiger:
        for zeile, neu in aenderungen:
            zeiger.execute(
                """
                update fondsbestand set
                    firmen_id = %s, zuordnungsart = %s, zuordnung_sicher = %s,
                    zuordnung_guete = %s, zuordnung_begruendung = %s, topf = %s
                where fonds_isin = %s and stichtag = %s and laufende_nr = %s
                """,
                (neu.firmen_id, neu.art.value, neu.sicher, neu.guete,
                 neu.begruendung, neu.topf.value if neu.topf else None,
                 zeile["fonds_isin"], zeile["stichtag"], zeile["laufende_nr"]),
            )
        verb.commit()
    print()
    print(f"{len(aenderungen)} Zuordnungen aktualisiert.")


def main() -> int:
    zerleger = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    zerleger.add_argument("--aufbauen", action="store_true",
                          help="fehlende Firmen aus den Bestandszeilen anlegen")
    zerleger.add_argument("--auch-unscharf", action="store_true",
                          help="beim Aufbauen auch unscharfe Treffer uebernehmen")
    zerleger.add_argument("--trocken", action="store_true",
                          help="nur zeigen, nichts schreiben")
    argumente = zerleger.parse_args()

    migriere(still=True)

    if argumente.aufbauen:
        aufbauen(argumente.trocken, argumente.auch_unscharf)
        print()
        print("-" * 70)
        print()

    neu_zuordnen(argumente.trocken)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
