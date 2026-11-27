"""Depotquelle aus einer CSV-Datei - der Weg ohne Broker.

Faellt der Zugang zu Trade Republic weg, werden Positionen als CSV eingepflegt
und Kurse von einem regulaeren Anbieter geholt. Die Durchschau funktioniert
unveraendert, weil sie an den Tabellen haengt und nicht an pytr.

Diese Quelle ist zugleich die Absicherung des Entwurfs: solange sie dieselbe
Schnittstelle bedient wie der Broker, ist der Abruf tatsaechlich austauschbar
und nicht nur behauptet austauschbar.
"""

from __future__ import annotations

import csv
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from pathlib import Path

from .quelle import (
    RohDokument, RohEreignis, RohKurs, RohKurspunkt, RohNachricht,
    RohPosition, RohTransaktion,
)

_SPALTEN_POSITION = {
    "isin": ("isin",),
    "bezeichnung": ("bezeichnung", "name", "wertpapier"),
    "stueck": ("stueck", "stück", "anzahl", "menge", "quantity"),
    "kurs": ("kurs", "preis", "price"),
    "waehrung": ("waehrung", "währung", "currency"),
    "wert_eur": ("wert_eur", "wert", "marktwert", "value"),
}

_SPALTEN_TRANSAKTION = {
    "transaktion_id": ("transaktion_id", "id", "referenz"),
    "datum": ("datum", "date"),
    "art": ("art", "typ", "type"),
    "isin": ("isin",),
    "stueck": ("stueck", "stück", "anzahl", "menge"),
    "kurs": ("kurs", "preis"),
    "betrag_eur": ("betrag_eur", "betrag", "amount"),
    "gebuehren_eur": ("gebuehren_eur", "gebuehren", "gebühren", "fees"),
    "steuern_eur": ("steuern_eur", "steuern", "tax"),
}


def _zahl(text: str | None) -> Decimal | None:
    if not text or not text.strip():
        return None
    roh = text.strip().replace(" ", "").replace("\xa0", "")
    # Deutsche Schreibweise erkennen: Komma hinter dem letzten Punkt.
    if "," in roh and (roh.rfind(",") > roh.rfind(".")):
        roh = roh.replace(".", "").replace(",", ".")
    else:
        roh = roh.replace(",", "")
    try:
        return Decimal(roh)
    except InvalidOperation:
        return None


def _lies(pfad: Path, spalten: dict[str, tuple[str, ...]]) -> list[dict[str, str]]:
    text = pfad.read_text(encoding="utf-8-sig")
    trennzeichen = ";" if text.count(";") > text.count(",") else ","
    leser = csv.DictReader(text.splitlines(), delimiter=trennzeichen)

    zuordnung: dict[str, str] = {}
    for feld, aliasse in spalten.items():
        for ueberschrift in leser.fieldnames or []:
            if ueberschrift.strip().lower() in aliasse:
                zuordnung[feld] = ueberschrift
                break

    fehlend = [f for f in ("isin",) if f not in zuordnung]
    if fehlend:
        raise ValueError(
            f"{pfad.name}: Spalte(n) {', '.join(fehlend)} nicht gefunden. "
            f"Gefundene Ueberschriften: {', '.join(leser.fieldnames or [])}"
        )

    return [
        {feld: (zeile.get(ueberschrift) or "").strip() for feld, ueberschrift in zuordnung.items()}
        for zeile in leser
        if any((zeile.get(u) or "").strip() for u in zuordnung.values())
    ]


class CSVQuelle:
    """Liest Positionen und Transaktionen aus zwei CSV-Dateien."""

    schluessel = "csv"

    def __init__(
        self,
        positionsdatei: Path,
        transaktionsdatei: Path | None = None,
        stichtag: date | None = None,
    ) -> None:
        self._positionsdatei = Path(positionsdatei)
        self._transaktionsdatei = Path(transaktionsdatei) if transaktionsdatei else None
        self._stichtag = stichtag or date.today()

    def positionen(self) -> list[RohPosition]:
        ergebnis = []
        for zeile in _lies(self._positionsdatei, _SPALTEN_POSITION):
            stueck = _zahl(zeile.get("stueck")) or Decimal(0)
            kurs = _zahl(zeile.get("kurs"))
            wert = _zahl(zeile.get("wert_eur"))
            ergebnis.append(
                RohPosition(
                    isin=zeile["isin"].upper(),
                    bezeichnung=zeile.get("bezeichnung") or zeile["isin"],
                    stueck=stueck,
                    kurs=kurs,
                    waehrung=zeile.get("waehrung") or "EUR",
                    # Ohne Wertspalte wird gerechnet; ohne Kurs bleibt der Wert
                    # offen, statt eine Null zu erfinden.
                    wert_eur=wert if wert is not None else (kurs * stueck if kurs else None),
                )
            )
        return ergebnis

    def transaktionen(self, seit: date | None = None) -> list[RohTransaktion]:
        if not self._transaktionsdatei or not self._transaktionsdatei.is_file():
            return []

        ergebnis = []
        for nummer, zeile in enumerate(_lies(self._transaktionsdatei, _SPALTEN_TRANSAKTION), 1):
            datum = _datum_aus(zeile.get("datum"))
            if datum is None or (seit and datum < seit):
                continue
            ergebnis.append(
                RohTransaktion(
                    transaktion_id=zeile.get("transaktion_id") or f"csv-{datum}-{nummer}",
                    datum=datum,
                    art=(zeile.get("art") or "sonstiges").lower(),
                    betrag_eur=_zahl(zeile.get("betrag_eur")) or Decimal(0),
                    isin=(zeile.get("isin") or "").upper() or None,
                    stueck=_zahl(zeile.get("stueck")),
                    kurs=_zahl(zeile.get("kurs")),
                    gebuehren_eur=_zahl(zeile.get("gebuehren_eur")) or Decimal(0),
                    steuern_eur=_zahl(zeile.get("steuern_eur")) or Decimal(0),
                    waehrung="EUR",
                    rohtext=str(zeile),
                )
            )
        return ergebnis

    def kurse(self, isins: list[str]) -> list[RohKurs]:
        """Kurse stecken in der Positionsdatei; ein Kursanbieter ist nicht Teil davon."""
        return [
            RohKurs(p.isin, self._stichtag, p.kurs, p.waehrung or "EUR")
            for p in self.positionen()
            if p.kurs is not None
        ]

    def dokumente(self, seit: date | None = None) -> list[RohDokument]:
        return []

    def nachrichten(self, isins: list[str]) -> list[RohNachricht]:
        """Eine CSV kennt keine Nachrichten - und behauptet auch keine."""
        return []

    def ereignisse(self, isins: list[str]) -> list[RohEreignis]:
        return []

    def kurshistorie(self, isins: list[str]) -> list[RohKurspunkt]:
        """Eine CSV traegt keine Historie - und erfindet auch keine."""
        return []


def _datum_aus(text: str | None) -> date | None:
    if not text:
        return None
    for muster in ("%Y-%m-%d", "%d.%m.%Y", "%d/%m/%Y", "%m/%d/%Y"):
        try:
            return datetime.strptime(text.strip(), muster).date()
        except ValueError:
            continue
    return None
