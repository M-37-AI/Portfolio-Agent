"""Prueflauf der Bestandsdatei-Parser. Laeuft ohne Datenbank und ohne Netz.

Die Vorlagen bilden nach, was Emittenten tatsaechlich liefern: Vorspann vor der
Kopfzeile, Rechtshinweis dahinter, deutsche Dezimalkommas, Kassezeilen ohne
ISIN, Klammern statt Minuszeichen.
"""

from __future__ import annotations

from decimal import Decimal

import pytest

from portfolio_agent.abruf.emittenten import Leseproblem, lies
from portfolio_agent.abruf.emittenten.format import lies_bestandsdatei
from portfolio_agent.abruf.emittenten import ISHARES_DE, XTRACKERS

ISHARES_INTERNATIONAL = """\
iShares Core MSCI World UCITS ETF
Fund Holdings as of,"09/Sep/2026"
Inception Date,"25/Sep/2009"
Shares Outstanding,"1,234,567,890.00"
Stock,"-"
\x20
Issuer Ticker,Name,Sector,Asset Class,Market Value,Weight (%),ISIN,Location,Market Currency
NVDA,NVIDIA CORP,Information Technology,Equity,"1,234,567.89",5.20,US67066G1040,United States,USD
MSFT,MICROSOFT CORP,Information Technology,Equity,"1,000,000.00",4.50,US5949181045,United States,USD
GOOGL,ALPHABET INC CLASS A,Communication,Equity,"350,000.00",1.50,US02079K3059,United States,USD
GOOG,ALPHABET INC CLASS C,Communication,Equity,"300,000.00",1.30,US02079K1079,United States,USD
-,USD CASH,Cash and/or Derivatives,Cash,"12,000.00",0.05,-,United States,USD
-,MSCI WORLD INDEX FUTURE SEP 25,Cash and/or Derivatives,Futures,"7,000.00",0.03,-,United States,USD
-,NET OTHER ASSETS/(LIABILITIES),Cash and/or Derivatives,Cash,"(2,000.00)",(0.01),-,-,USD

The information contained herein is proprietary.
"""

ISHARES_DEUTSCH = """\
iShares Core MSCI World UCITS ETF
Bestand zum;"09.09.2026"
\x20
Emittententicker;Name;Sektor;Anlageklasse;Marktwert;Gewichtung (%);ISIN;Standort;Waehrung
NVDA;NVIDIA CORP;Informationstechnologie;Aktien;"1.234.567,89";5,20;US67066G1040;Vereinigte Staaten;USD
SAP;SAP;Informationstechnologie;Aktien;"250.000,00";0,30;DE0007164600;Deutschland;EUR
-;USD CASH;Barmittel;Barmittel;"12.000,00";0,05;-;Vereinigte Staaten;USD
"""

XTRACKERS_DATEI = """\
Xtrackers MSCI World UCITS ETF 1C
Stand;09.09.2026
\x20
Name;ISIN;Land;Waehrung;Sektor;Gewichtung
NVIDIA CORP;US67066G1040;USA;USD;Technologie;5,20
MICROSOFT CORP;US5949181045;USA;USD;Technologie;4,50
EUR CASH;;;EUR;Barmittel;0,10
"""


def test_ishares_international() -> None:
    zeilen = lies(ISHARES_INTERNATIONAL, "ishares")

    assert len(zeilen) == 7
    assert zeilen[0].bezeichnung == "NVIDIA CORP"
    assert zeilen[0].isin == "US67066G1040"
    # Prozent wird in Anteil umgerechnet: intern gilt ueberall 0..1.
    assert zeilen[0].gewicht == Decimal("0.0520")
    assert zeilen[0].sektor == "Information Technology"
    assert zeilen[0].waehrung == "USD"


def test_ishares_deutsche_fassung_wird_erkannt() -> None:
    """Dieselbe Datei, anderes Trennzeichen und Dezimalkomma."""
    zeilen = lies(ISHARES_DEUTSCH, "ishares")

    assert zeilen[0].gewicht == Decimal("0.0520")
    assert zeilen[1].bezeichnung == "SAP"
    assert zeilen[1].gewicht == Decimal("0.0030")


def test_vorspann_wird_uebersprungen() -> None:
    """Die Kopfzeile wird gesucht, nicht gezaehlt."""
    zeilen = lies(ISHARES_INTERNATIONAL, "ishares")
    assert all("Inception" not in z.bezeichnung for z in zeilen)


def test_rechtshinweis_beendet_die_datei() -> None:
    zeilen = lies(ISHARES_INTERNATIONAL, "ishares")
    assert all("proprietary" not in z.bezeichnung for z in zeilen)


def test_klammern_sind_negative_zahlen() -> None:
    """Angelsaechsische Dateien schreiben Minus als Klammer."""
    zeilen = lies(ISHARES_INTERNATIONAL, "ishares")
    rest = next(z for z in zeilen if "NET OTHER ASSETS" in z.bezeichnung)
    assert rest.gewicht == Decimal("-0.0001")


def test_kassezeilen_kommen_ohne_isin_durch() -> None:
    zeilen = lies(ISHARES_INTERNATIONAL, "ishares")
    kasse = next(z for z in zeilen if z.bezeichnung == "USD CASH")
    assert kasse.isin == "-"
    assert kasse.gewicht == Decimal("0.0005")


def test_xtrackers() -> None:
    zeilen = lies(XTRACKERS_DATEI, "xtrackers")

    assert len(zeilen) == 3
    assert zeilen[0].isin == "US67066G1040"
    assert zeilen[2].bezeichnung == "EUR CASH"
    assert zeilen[2].isin is None


def test_unbekanntes_haus_bricht_ab() -> None:
    with pytest.raises(Leseproblem, match="kein Format hinterlegt"):
        lies(XTRACKERS_DATEI, "irgendein_haus")


def test_geaendertes_format_bricht_laut_ab() -> None:
    """Ein Parser, der seine Spalten nicht findet, darf nicht raten.

    Sonst faellt die Durchschau eines Fonds kommentarlos aus und die Quoten
    sehen weiterhin plausibel aus.
    """
    umbenannt = XTRACKERS_DATEI.replace("Gewichtung", "Anteil am Fondsvermoegen")
    with pytest.raises(Leseproblem, match="Kopfzeile"):
        lies_bestandsdatei(umbenannt, XTRACKERS)


def test_leere_datei_bricht_ab() -> None:
    with pytest.raises(Leseproblem):
        lies_bestandsdatei("Name;ISIN;Gewichtung\n", ISHARES_DE)


def test_erste_passende_ueberschrift_gewinnt() -> None:
    """Die Rangfolge der Spalten-Aliasse muss stabil sein.

    iShares fuehrt Ticker und Name nebeneinander. Wird die Rangfolge nicht
    eingehalten, liest der Parser je nach Lauf 'NVDA' statt 'NVIDIA CORP' -
    und die Zuordnung findet dann nichts mehr.
    """
    zeilen = lies(ISHARES_INTERNATIONAL, "ishares")
    assert [z.bezeichnung for z in zeilen[:2]] == ["NVIDIA CORP", "MICROSOFT CORP"]
    assert all(len(z.bezeichnung) > 4 for z in zeilen[:2])
