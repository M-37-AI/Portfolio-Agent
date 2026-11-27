#!/usr/bin/env python3
"""Themen pflegen - die Einteilung, die kein Modell trifft.

    uv run skripte/themen.py                          # zeigt Einzelwerte und ihr Thema
    uv run skripte/themen.py --setzen viasat="Satelliten & Raumfahrt"
    uv run skripte/themen.py --setzen ionq=Quantum rigetti_computing=Quantum
    uv run skripte/themen.py --loeschen mindbio_therapeutics

Themen gelten je Firma (firmen_id, wie in der Durchschau). Firmen ohne Thema
stehen auf der Analyse als "ohne Thema" - das ist eine Auskunft, keine Luecke.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

WURZEL = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(WURZEL / "src"))

from portfolio_agent.datenbank import abfrage, ausfuehren, migriere  # noqa: E402


def main() -> int:
    zerleger = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    zerleger.add_argument("--setzen", nargs="*", metavar="FIRMEN_ID=THEMA", default=[])
    zerleger.add_argument("--loeschen", nargs="*", metavar="FIRMEN_ID", default=[])
    zerleger.add_argument("--notiz", default=None, help="Notiz zu allen gesetzten Themen.")
    argumente = zerleger.parse_args()
    migriere(still=True)

    for eintrag in argumente.setzen:
        if "=" not in eintrag:
            print(f"Erwartet FIRMEN_ID=THEMA, bekommen: {eintrag}")
            return 1
        firmen_id, thema = eintrag.split("=", 1)
        if not abfrage("select 1 from firma where firmen_id = %(f)s", {"f": firmen_id}):
            print(f"Unbekannte Firma: {firmen_id}")
            return 1
        ausfuehren(
            "insert into thema (firmen_id, thema, notiz) values (%(f)s, %(t)s, %(n)s) "
            "on conflict (firmen_id) do update set thema = excluded.thema, "
            "notiz = coalesce(excluded.notiz, thema.notiz), stand = current_date",
            {"f": firmen_id, "t": thema.strip(), "n": argumente.notiz},
        )
    for firmen_id in argumente.loeschen:
        ausfuehren("delete from thema where firmen_id = %(f)s", {"f": firmen_id})

    zeilen = abfrage(
        """
        select f.firmen_id, f.name, t.thema, b.wert_eur
        from bestand b
        join wertpapier w on w.isin = b.isin
        join firma f on f.firmen_id = w.firmen_id
        left join thema t on t.firmen_id = f.firmen_id
        where b.schnappschuss_id = (select schnappschuss_id from schnappschuss
                                    order by stichtag desc, schnappschuss_id desc limit 1)
          and coalesce(w.art, 'aktie') <> 'fonds'
        order by b.wert_eur desc
        """
    )
    print(f"{'firmen_id':28s} {'Name':26s} Thema")
    for z in zeilen:
        print(f"{z['firmen_id']:28s} {z['name'][:26]:26s} {z['thema'] or '(ohne Thema)'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
