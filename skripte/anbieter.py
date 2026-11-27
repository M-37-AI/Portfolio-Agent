#!/usr/bin/env python3
"""Anbieterstufen pflegen - die Wertung, die kein Modell trifft.

    uv run skripte/anbieter.py                        # zeigt die Tabelle und was fehlt
    uv run skripte/anbieter.py --vorschlag            # zeigt den Vorschlag zum Anfangen
    uv run skripte/anbieter.py --uebernehmen          # schreibt den Vorschlag in die Tabelle
    uv run skripte/anbieter.py --setzen "GuruFocus=automat" --notiz "nur Kennzahlentexte"
    uv run skripte/anbieter.py --loeschen "GuruFocus"

Drei Stufen: primaer (das Unternehmen oder die Aufsicht selbst), verlag (eine
Redaktion), automat (aus Kursdaten erzeugte Texte). Wer nicht eingetragen ist,
gilt als verlag - ein unbekannter Absender ist kein schlechter.

Ohne Argumente zeigt das Skript zuerst die gepflegten Eintraege und darunter
die Absender aus dem Feed, zu denen noch nichts eingetragen ist, die
haeufigsten oben. Das ist die Arbeitsliste.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

WURZEL = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(WURZEL / "src"))

from portfolio_agent.datenbank import abfrage, ausfuehren, migriere  # noqa: E402
from portfolio_agent.nachrichten.anbieter import STUFEN, VORSCHLAG, unbekannte  # noqa: E402


def gepflegte() -> dict[str, str]:
    return {z["anbieter"]: z["stufe"] for z in
            abfrage("select anbieter, stufe from anbieterstufe")}


def _setze(anbieter: str, stufe: str, notiz: str | None) -> None:
    ausfuehren(
        "insert into anbieterstufe (anbieter, stufe, notiz) "
        "values (%(a)s, %(s)s, %(n)s) "
        "on conflict (anbieter) do update set stufe = excluded.stufe, "
        "notiz = coalesce(excluded.notiz, anbieterstufe.notiz), stand = current_date",
        {"a": anbieter, "s": stufe, "n": notiz},
    )


def main() -> int:
    zerleger = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    zerleger.add_argument("--setzen", nargs="*", metavar="ANBIETER=STUFE", default=[])
    zerleger.add_argument("--loeschen", nargs="*", metavar="ANBIETER", default=[])
    zerleger.add_argument("--notiz", default=None, help="Notiz zu allen gesetzten Stufen.")
    zerleger.add_argument("--vorschlag", action="store_true",
                          help="Zeigt den Vorschlag, ohne ihn zu schreiben.")
    zerleger.add_argument("--uebernehmen", action="store_true",
                          help="Schreibt den Vorschlag in die Tabelle, ohne Vorhandenes zu aendern.")
    argumente = zerleger.parse_args()
    migriere(still=True)

    if argumente.vorschlag:
        print("Vorschlag zum Anfangen - mit --uebernehmen wird daraus ein Eintrag:\n")
        for anbieter, (stufe, grund) in sorted(VORSCHLAG.items(), key=lambda p: (p[1][0], p[0])):
            print(f"  {stufe:<8} {anbieter:<28} {grund}")
        return 0

    if argumente.uebernehmen:
        vorhanden = gepflegte()
        neu = 0
        for anbieter, (stufe, grund) in VORSCHLAG.items():
            if anbieter in vorhanden:
                continue
            _setze(anbieter, stufe, f"Vorschlag: {grund}")
            neu += 1
        print(f"{neu} Eintraege ergaenzt, {len(vorhanden)} vorhandene unveraendert.")

    for eintrag in argumente.setzen:
        if "=" not in eintrag:
            print(f"Erwartet ANBIETER=STUFE, bekommen: {eintrag}")
            return 1
        anbieter, stufe = eintrag.split("=", 1)
        stufe = stufe.strip()
        if stufe not in STUFEN:
            print(f"Unbekannte Stufe {stufe!r}. Moeglich: {', '.join(STUFEN)}")
            return 1
        _setze(anbieter.strip(), stufe, argumente.notiz)

    for anbieter in argumente.loeschen:
        ausfuehren("delete from anbieterstufe where anbieter = %(a)s", {"a": anbieter})

    tabelle = abfrage(
        "select anbieter, stufe, notiz, stand from anbieterstufe order by stufe, anbieter")
    if tabelle:
        print(f"{len(tabelle)} gepflegte Absender:\n")
        for zeile in tabelle:
            notiz = f"  ({zeile['notiz']})" if zeile["notiz"] else ""
            print(f"  {zeile['stufe']:<8} {zeile['anbieter']:<28} {zeile['stand']}{notiz}")
    else:
        print("Noch nichts gepflegt. --vorschlag zeigt einen Anfang.")

    zahlen = {z["anbieter"]: z["n"] for z in abfrage(
        "select anbieter, count(*) as n from nachricht "
        "where veroeffentlicht_am >= now() - interval '30 days' "
        "group by anbieter")}
    offen = unbekannte(zahlen, {z["anbieter"]: z["stufe"] for z in tabelle})
    if offen:
        print(f"\nOhne Eintrag, Meldungen der letzten 30 Tage (gelten als verlag):\n")
        for anbieter, zahl in offen[:25]:
            print(f"  {zahl:>4}  {anbieter}")
        if len(offen) > 25:
            print(f"  ... und {len(offen) - 25} weitere")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
