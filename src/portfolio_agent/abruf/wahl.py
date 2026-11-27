"""Welche Depotquelle gilt: Trade Republic oder die hinterlegte CSV.

Eingestellt über ``DEPOT_QUELLE`` in der .env (die Einrichtung im Dashboard
setzt die Zeile). Ohne Eintrag bleibt es bei Trade Republic, wie bisher.
"""

from __future__ import annotations

from datetime import date
from pathlib import Path


def csv_ordner(konf) -> Path:
    return konf.daten_verzeichnis / "csv"


def ist_csv(konf) -> bool:
    return getattr(konf, "depot_quelle", "trade_republic") == "csv"


def depotquelle(konf, tag: date):
    if ist_csv(konf):
        from .csv_quelle import CSVQuelle

        ordner = csv_ordner(konf)
        positionen = ordner / "positionen.csv"
        if not positionen.is_file():
            raise RuntimeError(
                "Als Datenquelle ist CSV eingestellt, aber es liegt keine Positionsdatei vor. "
                "Bitte in der Einrichtung (/einrichtung) hochladen.")
        buchungen = ordner / "buchungen.csv"
        return CSVQuelle(positionen, buchungen if buchungen.is_file() else None, tag)

    from .trade_republic import TradeRepublicQuelle

    return TradeRepublicQuelle(konf.tr_telefonnummer, konf.tr_pin,
                               konf.tr_sitzungsdatei, konf.tr_login_v2)
