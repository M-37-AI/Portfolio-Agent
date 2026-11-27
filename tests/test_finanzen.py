"""Finanzdaten: Abschluesse lesen, Reihen bilden, rechnen - gegen gespeicherte Daten.

Die Fixtures sind echte companyfacts-Dateien der SEC, gekuerzt auf die
Konzepte, die gelesen werden, und auf Werte ab 2023. IBM berichtet nach
US-GAAP im Kalenderjahr, Arqit nach IFRS mit Geschaeftsjahr bis September.
"""

from __future__ import annotations

import json
from datetime import date
from decimal import Decimal
from pathlib import Path

import httpx
import pytest

from portfolio_agent.finanzen.edgar import (
    CikTreffer, EdgarQuelle, Firmensuche, cik_treffer, letzte_einreichung, lies_abschluss,
)
from portfolio_agent.finanzen.perioden import reihen

DATEN = Path(__file__).parent / "daten"
IBM = json.loads((DATEN / "edgar_ibm.json").read_text())
ARQIT = json.loads((DATEN / "edgar_arqit.json").read_text())


def als_zeilen(werte):
    return [{
        "kennzahl": w.kennzahl, "periode_art": w.periode_art, "periode_ende": w.periode_ende,
        "periode_start": w.periode_start, "wert": w.wert, "rahmen": w.rahmen,
        "einheit": w.einheit, "konzept": w.konzept, "formular": w.formular,
    } for w in werte]


# --- lesen -----------------------------------------------------------------

def test_nur_werte_mit_rahmen_werden_gelesen_ausser_den_kumulierten():
    """Ohne frame ist ein Wert eine Wiederholung - bis auf die Zeitraeume seit
    Jahresbeginn, die nie eines bekommen und deshalb eigens gelesen werden."""
    werte = lies_abschluss(IBM)
    assert werte and all(w.cik == 51143 for w in werte)
    assert all(w.rahmen for w in werte if w.periode_art != "kumuliert")
    assert all(w.periode_start for w in werte if w.periode_art == "kumuliert")


def test_us_gaap_umsatz_kommt_aus_dem_ersten_konzept_mit_werten():
    umsatz = [w for w in lies_abschluss(IBM) if w.kennzahl == "umsatz"]
    assert {w.konzept for w in umsatz} == {"Revenues"}
    q2 = next(w for w in umsatz if w.rahmen == "CY2026Q2")
    assert (q2.wert, q2.periode_art, q2.einheit) == (Decimal(17162000000), "quartal", "USD")
    assert q2.periode_start == date(2026, 4, 1) and q2.formular == "10-Q"


def test_ein_bestand_ist_ein_stichtag_kein_zeitraum():
    kasse = [w for w in lies_abschluss(IBM) if w.kennzahl == "kasse"]
    assert kasse and all(w.periode_art == "stichtag" and w.periode_start is None for w in kasse)


def test_ifrs_wird_ueber_dieselben_kennzahlen_gelesen():
    werte = lies_abschluss(ARQIT)
    assert {w.taxonomie for w in werte} == {"ifrs-full"}
    umsatz = [w for w in werte if w.kennzahl == "umsatz" and w.periode_art == "jahr"]
    assert umsatz[-1].periode_ende == date(2024, 9, 30) and umsatz[-1].wert == Decimal(293000)


def test_gewinn_je_aktie_traegt_seine_einheit():
    eps = next(w for w in lies_abschluss(IBM) if w.kennzahl == "gewinn_je_aktie")
    assert eps.einheit == "USD/shares"


# --- Reihen -----------------------------------------------------------------

def test_das_vierte_quartal_wird_aus_dem_jahr_abgeleitet():
    """IBM 2025: 67.535 - (14.541 + 16.977 + 16.331) = 19.686 Mio USD."""
    tabelle = reihen(als_zeilen(lies_abschluss(IBM)), "quartal")
    spalte = next(i for i, s in enumerate(tabelle["spalten"]) if s["beschriftung"] == "Q4 2025")
    assert tabelle["spalten"][spalte]["abgeleitet"] is True
    umsatz = next(z for z in tabelle["zeilen"] if z["schluessel"] == "umsatz")
    zelle = umsatz["werte"][spalte]
    assert Decimal(zelle["wert"]) == Decimal(19686000000) and zelle["abgeleitet"] is True


def test_der_cashflow_wird_aus_den_zeitraeumen_seit_jahresbeginn_gerechnet():
    """IBM berichtet den operativen Cashflow seit Jahresbeginn: Q2 = 6M - Q1."""
    werte = lies_abschluss(IBM)
    kumuliert = [w for w in werte if w.kennzahl == "operativer_cashflow"
                 and w.periode_art == "kumuliert"]
    assert kumuliert, "die Sechs- und Neunmonatswerte müssen gelesen werden"
    tabelle = reihen(als_zeilen(werte), "quartal")
    cashflow = next(z for z in tabelle["zeilen"] if z["schluessel"] == "operativer_cashflow")
    spalten = {s["beschriftung"]: i for i, s in enumerate(tabelle["spalten"])}
    q1 = Decimal(cashflow["werte"][spalten["Q1 2026"]]["wert"])
    q2 = cashflow["werte"][spalten["Q2 2026"]]
    sechs = next(w for w in kumuliert if w.periode_ende == date(2026, 6, 30)).wert
    assert q2["abgeleitet"] is True and Decimal(q2["wert"]) == sechs - q1
    # Und alle acht Quartale sind gefuellt, nicht nur die ersten.
    assert all(cashflow["werte"])


def test_der_gewinn_je_aktie_wird_nicht_abgeleitet():
    """EPS addiert sich nicht ueber Quartale - ein abgeleitetes Q4 waere falsch."""
    tabelle = reihen(als_zeilen(lies_abschluss(IBM)), "quartal")
    spalte = next(i for i, s in enumerate(tabelle["spalten"]) if s["beschriftung"] == "Q4 2025")
    eps = next(z for z in tabelle["zeilen"] if z["schluessel"] == "gewinn_je_aktie")
    assert eps["werte"][spalte] is None


def test_bestaende_stehen_am_ende_des_zeitraums():
    tabelle = reihen(als_zeilen(lies_abschluss(IBM)), "quartal")
    spalte = next(i for i, s in enumerate(tabelle["spalten"]) if s["beschriftung"] == "Q2 2026")
    kasse = next(z for z in tabelle["zeilen"] if z["schluessel"] == "kasse")
    assert Decimal(kasse["werte"][spalte]["wert"]) == Decimal(7172000000)


def test_quoten_und_wachstum_sind_gerechnet_und_so_gekennzeichnet():
    tabelle = reihen(als_zeilen(lies_abschluss(IBM)), "quartal")
    spalte = next(i for i, s in enumerate(tabelle["spalten"]) if s["beschriftung"] == "Q2 2026")
    marge = next(z for z in tabelle["zeilen"] if z["schluessel"] == "nettomarge")
    assert marge["art"] == "gerechnet"
    assert Decimal(marge["werte"][spalte]["wert"]).quantize(Decimal("0.0001")) == \
        (Decimal(2165000000) / Decimal(17162000000)).quantize(Decimal("0.0001"))
    wachstum = next(z for z in tabelle["zeilen"] if z["schluessel"] == "umsatzwachstum")
    # Q2 2026 gegen Q2 2025: 17.162 / 16.977 - 1
    assert Decimal(wachstum["werte"][spalte]["wert"]).quantize(Decimal("0.0001")) == \
        (Decimal(17162000000) / Decimal(16977000000) - 1).quantize(Decimal("0.0001"))


def test_wachstum_von_negativer_basis_ist_keine_zahl():
    werte = [
        {"kennzahl": "umsatz", "periode_art": "quartal", "periode_ende": date(2025, 6, 30),
         "periode_start": date(2025, 4, 1), "wert": Decimal(-3), "rahmen": "CY2025Q2",
         "einheit": "USD", "konzept": "Revenues", "formular": "10-Q"},
        {"kennzahl": "umsatz", "periode_art": "quartal", "periode_ende": date(2026, 6, 30),
         "periode_start": date(2026, 4, 1), "wert": Decimal(2), "rahmen": "CY2026Q2",
         "einheit": "USD", "konzept": "Revenues", "formular": "10-Q"},
    ]
    tabelle = reihen(werte, "quartal")
    assert not any(z["schluessel"] == "umsatzwachstum" for z in tabelle["zeilen"])


def test_jahresansicht_fuer_ein_geschaeftsjahr_bis_september():
    tabelle = reihen(als_zeilen(lies_abschluss(ARQIT)), "jahr")
    assert [s["beschriftung"] for s in tabelle["spalten"]][-1] == "2024"
    assert tabelle["spalten"][-1]["ende"] == "2024-09-30"


def test_eine_quote_mit_winzigem_nenner_wird_nicht_gerechnet():
    """Arqit 2024: 0,3 Mio Umsatz, 54,6 Mio Verlust - keine Nettomarge."""
    tabelle = reihen(als_zeilen(lies_abschluss(ARQIT)), "jahr")
    spalte = next(i for i, s in enumerate(tabelle["spalten"]) if s["beschriftung"] == "2024")
    marge = next((z for z in tabelle["zeilen"] if z["schluessel"] == "nettomarge"), None)
    assert marge is None or marge["werte"][spalte] is None


def test_quartale_heissen_nach_dem_monat_in_dem_sie_enden():
    """Ein Geschaeftsjahr bis Oktober: das Quartal bis Januar ist Q1 des
    Kalenderjahrs, das abgeleitete bis Oktober Q4 - zwei Namen, nicht einer."""
    werte = [
        {"kennzahl": "umsatz", "periode_art": "jahr", "periode_ende": date(2024, 10, 31),
         "periode_start": date(2023, 11, 1), "wert": Decimal(40), "rahmen": "CY2024",
         "einheit": "USD", "konzept": "Revenues", "formular": "10-K"},
    ] + [
        {"kennzahl": "umsatz", "periode_art": "quartal", "periode_ende": ende,
         "periode_start": start, "wert": Decimal(10), "rahmen": rahmen,
         "einheit": "USD", "konzept": "Revenues", "formular": "10-Q"}
        for start, ende, rahmen in (
            (date(2023, 11, 1), date(2024, 1, 31), "CY2023Q4"),
            (date(2024, 2, 1), date(2024, 4, 30), "CY2024Q1"),
            (date(2024, 5, 1), date(2024, 7, 31), "CY2024Q2"),
            (date(2024, 11, 1), date(2025, 1, 31), "CY2024Q4"),
        )
    ]
    tabelle = reihen(werte, "quartal")
    namen = [s["beschriftung"] for s in tabelle["spalten"]]
    assert namen == ["Q1 2024", "Q2 2024", "Q3 2024", "Q4 2024", "Q1 2025"]
    assert len(namen) == len(set(namen))


def test_eine_unbekannte_ansicht_wird_abgelehnt():
    with pytest.raises(ValueError):
        reihen([], "monat")


# --- CIK --------------------------------------------------------------------

VERZEICHNIS = {
    "0": {"cik_str": 51143, "ticker": "IBM", "title": "INTERNATIONAL BUSINESS MACHINES CORP"},
    "1": {"cik_str": 1819994, "ticker": "RKLB", "title": "Rocket Lab Corp"},
    "2": {"cik_str": 797721, "ticker": "VSAT", "title": "VIASAT INC"},
    "3": {"cik_str": 1, "ticker": "SPIR", "title": "Spire Global, Inc."},
    "4": {"cik_str": 2, "ticker": "SPIRX", "title": "Spire Global Ventures Inc"},
}


def test_der_eingetragene_name_findet_die_firma_die_der_kurzname_nicht_findet():
    treffer = cik_treffer(VERZEICHNIS, Firmensuche(
        "ibm", "IBM", rechtsname="International Business Machines Corp"))
    assert treffer.cik == 51143 and "eingetragener Name" in treffer.begruendung


def test_ohne_eingetragenen_namen_bleibt_ibm_ohne_cik():
    treffer = cik_treffer(VERZEICHNIS, Firmensuche("ibm", "IBM"))
    assert not treffer.gefunden


def test_ein_namensanfang_reicht_wenn_er_eindeutig_ist():
    treffer = cik_treffer(VERZEICHNIS, Firmensuche("rocket_lab", "Rocket Lab"))
    assert treffer.cik == 1819994


def test_zwei_passende_firmen_sind_kein_treffer():
    treffer = cik_treffer(VERZEICHNIS, Firmensuche("spire", "Spire Global"))
    assert treffer.gefunden  # "Spire Global, Inc." stimmt genau; Ventures nur als Anfang
    zwei = cik_treffer(VERZEICHNIS, Firmensuche("spire", "Spire"))
    assert not zwei.gefunden and len(zwei.kandidaten) == 2


def test_die_rechtsform_entscheidet_wo_die_stammform_zwei_firmen_sieht():
    """B. Riley heisst eingetragen "BRC Group Holdings Inc"; als Stammform ist
    das "BRC" - und "BRC Inc." (ein Kaffeeroester) ebenso. Wort fuer Wort
    verglichen bleibt eine."""
    verzeichnis = {
        "0": {"cik_str": 10, "ticker": "BRC", "title": "BRC Inc."},
        "1": {"cik_str": 20, "ticker": "RILY", "title": "BRC Group Holdings, Inc."},
    }
    treffer = cik_treffer(verzeichnis, Firmensuche(
        "b_riley", "B. Riley Financial", rechtsname="BRC Group Holdings Inc"))
    assert treffer.cik == 20 and "Wort für Wort" in treffer.begruendung


def test_wer_nicht_einreicht_bekommt_das_gesagt():
    treffer = cik_treffer(VERZEICHNIS, Firmensuche("volatus", "Volatus Aerospace"))
    assert treffer.cik is None and "nicht im SEC-Verzeichnis" in treffer.begruendung


# --- Einreichungen und Quelle -------------------------------------------------

def test_die_juengste_einreichung_ist_ein_abschluss_kein_8k():
    daten = {"filings": {"recent": {"form": ["4", "8-K", "10-Q", "10-K"],
                                    "filingDate": ["2026-08-01", "2026-07-30", "2026-07-23", "2026-02-24"]}}}
    assert letzte_einreichung(daten) == ("10-Q", date(2026, 7, 23))


def test_ohne_kontakt_gibt_es_keine_quelle():
    with pytest.raises(ValueError):
        EdgarQuelle("")
    with pytest.raises(ValueError):
        EdgarQuelle("nur ein Name")


def test_die_quelle_nennt_den_kontakt_und_merkt_sich_fehlschlaege():
    gesehen = []

    def antwort(anfrage):
        gesehen.append(anfrage.headers.get("user-agent"))
        if "companyfacts" in str(anfrage.url):
            return httpx.Response(200, json=IBM)
        return httpx.Response(404, text="nicht da")

    quelle = EdgarQuelle("Test Person test@example.org",
                         client=httpx.Client(transport=httpx.MockTransport(antwort)), pause_s=0)
    assert quelle.abschluss(51143)
    assert quelle.firmenverzeichnis() is None
    assert all("test@example.org" in ua for ua in gesehen)
    assert len(quelle.probleme) == 1 and "404" in quelle.probleme[0]
