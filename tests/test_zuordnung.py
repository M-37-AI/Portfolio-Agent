"""Prueflauf der Zuordnung gegen echte Schreibweisen.

Laeuft ohne Datenbank: die Zuordnung arbeitet auf Text und einem uebergebenen
Index, sonst waere sie nicht pruefbar.
"""

from __future__ import annotations

import pytest

from beispieldaten import index
from portfolio_agent.zuordnung import (
    Firma,
    FirmenIndex,
    Topf,
    Zuordnungsart,
    erkenne_topf,
    ordne_zu,
    stammform,
)


@pytest.fixture(scope="module")
def idx() -> FirmenIndex:
    return index()


# --- Rechtsformen -----------------------------------------------------------

@pytest.mark.parametrize(
    "bezeichnung,erwartet",
    [
        ("NVIDIA CORP", "NVIDIA"),
        ("Nvidia Corporation", "NVIDIA"),
        ("NVIDIA", "NVIDIA"),
        ("SAP SE", "SAP"),
        ("ASML HOLDING NV", "ASML"),
        ("Novo Nordisk A/S", "NOVO NORDISK"),
        ("Samsung Electronics Co Ltd", "SAMSUNG ELECTRONICS"),
        ("Roche Holding AG", "ROCHE"),
        ("Siemens Aktiengesellschaft", "SIEMENS"),
        ("Compagnie Financiere Richemont SA", "COMPAGNIE FINANCIERE RICHEMONT"),
    ],
)
def test_rechtsformen_fallen_weg(bezeichnung: str, erwartet: str) -> None:
    assert stammform(bezeichnung) == erwartet


# --- Aktiengattungen und ADR-Zusaetze ---------------------------------------

@pytest.mark.parametrize(
    "bezeichnung,erwartet",
    [
        ("ALPHABET INC CLASS A", "ALPHABET"),
        ("ALPHABET INC-CL C", "ALPHABET"),
        ("Alphabet Inc. Class C", "ALPHABET"),
        ("ALPHABET A", "ALPHABET"),
        ("BERKSHIRE HATHAWAY INC CLASS B", "BERKSHIRE HATHAWAY"),
        ("Volkswagen AG Vorzugsaktien", "VOLKSWAGEN"),
        ("VOLKSWAGEN AG ST", "VOLKSWAGEN"),
        ("TAIWAN SEMICONDUCTOR MANUFACTURING SPONSORED ADR",
         "TAIWAN SEMICONDUCTOR MANUFACTURING"),
        ("Samsung Electronics Co Ltd GDR", "SAMSUNG ELECTRONICS"),
        ("Roche Holding AG Genussschein", "ROCHE"),
        ("NESTLE SA REG SHS", "NESTLE"),
        ("BHP GROUP LTD ORD SHS", "BHP"),
    ],
)
def test_gattungszusaetze_fallen_weg(bezeichnung: str, erwartet: str) -> None:
    assert stammform(bezeichnung) == erwartet


def test_alphabet_a_und_c_sind_eine_firma(idx: FirmenIndex) -> None:
    """Der Kernfall: zwei ISINs, ein Klumpen."""
    a = ordne_zu("ALPHABET INC CLASS A", idx, "US02079K3059")
    c = ordne_zu("Alphabet Inc. Class C", idx, "US02079K1079")
    nur_name = ordne_zu("ALPHABET C", idx)

    assert a.firmen_id == c.firmen_id == nur_name.firmen_id == "alphabet"
    assert a.art is Zuordnungsart.ISIN
    assert nur_name.art is Zuordnungsart.NAME_EXAKT


# --- Kassezeilen ------------------------------------------------------------

@pytest.mark.parametrize(
    "bezeichnung,topf",
    [
        ("USD CASH", Topf.KASSE),
        ("CASH USD", Topf.KASSE),
        ("EUR CASH", Topf.KASSE),
        ("CASH AND/OR CASH EQUIVALENTS", Topf.KASSE),
        ("BANK DEPOSIT EUR", Topf.KASSE),
        ("CASH COLLATERAL USD", Topf.SICHERHEIT),
        ("MARGIN CASH ACCOUNT", Topf.SICHERHEIT),
        ("NET OTHER ASSETS/(LIABILITIES)", Topf.SONSTIGES),
        ("PENDING SETTLEMENTS", Topf.SONSTIGES),
        ("MSCI WORLD INDEX FUTURE SEP 25", Topf.DERIVAT),
        ("S&P 500 EMINI FUT SEP25", Topf.DERIVAT),
        ("EURO STOXX 50 FUTURE DEC 25", Topf.DERIVAT),
        ("TOTAL RETURN SWAP MSCI WORLD", Topf.DERIVAT),
    ],
)
def test_kasse_und_derivate_sind_keine_firmen(bezeichnung: str, topf: Topf) -> None:
    assert erkenne_topf(bezeichnung) is topf


@pytest.mark.parametrize(
    "bezeichnung,isin",
    [
        ("Cash America International Inc", None),
        ("CASH AMERICA INTERNATIONAL", None),
        ("FirstCash Holdings Inc", "US33768G1076"),
        ("Option Care Health Inc", "US68404L2016"),
        ("Deutsche Bank AG", "DE0005140008"),
        ("Bank of Montreal", "CA0636711016"),
        ("TOTAL SE", "FR0000120271"),
    ],
)
def test_firmen_mit_kassewort_bleiben_firmen(bezeichnung: str, isin: str | None) -> None:
    """Die Abgrenzung laeuft ueber die Stellung des Wortes, nicht sein Vorkommen."""
    assert erkenne_topf(bezeichnung, isin) is None


def test_kassezeile_wird_nicht_zur_firma(idx: FirmenIndex) -> None:
    zuordnung = ordne_zu("USD CASH", idx)
    assert zuordnung.art is Zuordnungsart.KEINE_FIRMA
    assert zuordnung.topf is Topf.KASSE
    assert zuordnung.firmen_id is None


def test_cash_america_wird_zur_firma(idx: FirmenIndex) -> None:
    zuordnung = ordne_zu("Cash America International Inc", idx)
    assert zuordnung.firmen_id == "cashamerica"


# --- Kuerzen von hinten -----------------------------------------------------

def test_kuerzen_von_hinten(idx: FirmenIndex) -> None:
    """Firmennamen wachsen nach rechts, deshalb wird von hinten gekuerzt."""
    zuordnung = ordne_zu("LVMH MOET HENNESSY LOUIS VUITTON SE", idx)
    assert zuordnung.firmen_id == "lvmh"
    assert zuordnung.sicher


def test_kuerzung_bleibt_beim_laengsten_treffer() -> None:
    """Kuerzer wird nur, wer muss - sonst kollabieren verwandte Namen."""
    index = FirmenIndex(
        [
            Firma("aa", "Alpha Industries"),
            Firma("ab", "Alpha Industries Europe"),
        ]
    )
    zuordnung = ordne_zu("Alpha Industries Europe AG", index)
    assert zuordnung.firmen_id == "ab"


def test_mehrdeutiger_praefix_wird_verworfen() -> None:
    """Ein Praefix, der auf zwei Firmen zeigt, ist keine Zuordnung."""
    index = FirmenIndex(
        [Firma("ms", "Microsoft Corporation"), Firma("mu", "Micron Technology Inc")]
    )
    zuordnung = ordne_zu("Micro", index)
    assert zuordnung.firmen_id is None
    assert zuordnung.art is Zuordnungsart.UNBEKANNT


# --- Tippfehler -------------------------------------------------------------

@pytest.mark.parametrize(
    "tippfehler,erwartet",
    [
        ("NVDIA CORP", "nvidia"),
        ("Microsooft Corporation", "microsoft"),
        ("Berkshire Hathway Inc Class B", "berkshire"),
        ("Nestlé S.A", "nestle"),
    ],
)
def test_tippfehler_werden_unscharf_getroffen(
    idx: FirmenIndex, tippfehler: str, erwartet: str
) -> None:
    zuordnung = ordne_zu(tippfehler, idx)
    assert zuordnung.firmen_id == erwartet


def test_unscharfe_treffer_sind_als_unsicher_markiert(idx: FirmenIndex) -> None:
    """Unscharfe Treffer werden nicht stillschweigend uebernommen."""
    zuordnung = ordne_zu("NVDIA CORP", idx)
    assert zuordnung.art is Zuordnungsart.NAME_UNSCHARF
    assert zuordnung.sicher is False
    assert 0 < zuordnung.guete < 1


def test_unbekannte_firma_bleibt_unbekannt(idx: FirmenIndex) -> None:
    """Keine Zuordnung ist ein Befund, kein Fehler - und kein Ratespiel."""
    zuordnung = ordne_zu("Zufallswerte Beteiligungs SE", idx)
    assert zuordnung.firmen_id is None
    assert zuordnung.art is Zuordnungsart.UNBEKANNT
    assert zuordnung.sicher is False


# --- Rohtext ----------------------------------------------------------------

def test_rohtext_bleibt_erhalten(idx: FirmenIndex) -> None:
    """Damit eine bessere Zuordnung spaeter ohne erneuten Abruf nachrechenbar ist."""
    roh = "ALPHABET INC CLASS A"
    assert ordne_zu(roh, idx, "US02079K3059").rohtext == roh


def test_isin_schlaegt_namen(idx: FirmenIndex) -> None:
    """Wo der Emittent die ISIN mitliefert, wird nicht ueber den Namen geraten."""
    zuordnung = ordne_zu("Irgendein Tippfehlername", idx, "US67066G1040")
    assert zuordnung.firmen_id == "nvidia"
    assert zuordnung.art is Zuordnungsart.ISIN
    assert zuordnung.guete == 1.0


# --- Faelle aus einer echten Bestandsdatei ----------------------------------
#
# Die folgenden Schreibweisen stammen aus der Bestandsdatei des iShares Core
# MSCI World (1272 Zeilen). Sie stehen hier, weil sie beim ersten Prueflauf
# gegen echte Daten falsch behandelt wurden - jeder Fall ist ein behobener
# Fehler, nicht eine Vermutung.

@pytest.mark.parametrize(
    "bezeichnung",
    [
        # F5 Inc. sieht aus wie eine Verfallangabe und ist eine Firma.
        "F5",
        # Sektor "IT" beim Emittenten, ein Buchstabe plus Ziffer.
        "3M",
        "H&R BLOCK",
        "AMAZON.COM INC",
    ],
)
def test_echte_firmennamen_bleiben_firmen(bezeichnung: str) -> None:
    assert erkenne_topf(bezeichnung) is None


@pytest.mark.parametrize(
    "bezeichnung,topf",
    [
        ("USD CASH", Topf.KASSE),
        ("ILS CASH", Topf.KASSE),
        # Devisengeschaeft: zwei Waehrungen, keine Firma.
        ("SGD/USD", Topf.DERIVAT),
        # iShares schreibt Terminkontrakte ohne das Wort "Future" - nur mit
        # Verfallmonat. Wer auf das Wort filtert, uebersieht sie.
        ("TOPIX INDEX DEC 26", Topf.DERIVAT),
        ("EURO STOXX 50 SEP 26", Topf.DERIVAT),
        ("FTSE 100 INDEX SEP 26", Topf.DERIVAT),
        ("S&P500 EMINI SEP 26", Topf.DERIVAT),
        ("MSCI EAFE SEP26", Topf.DERIVAT),
    ],
)
def test_echte_nicht_firmen(bezeichnung: str, topf: Topf) -> None:
    assert erkenne_topf(bezeichnung) is topf


@pytest.mark.parametrize(
    "bezeichnung,erwartet",
    [
        # Die deutsche Fassung liefert kurze Namen ohne Rechtsform.
        ("NVIDIA", "NVIDIA"),
        ("ALPHABET CLASS A", "ALPHABET"),
        ("ALPHABET CLASS C", "ALPHABET"),
        ("AMAZON.COM INC", "AMAZONCOM"),
        ("BERKSHIRE HATHAWAY INC CLASS B", "BERKSHIRE HATHAWAY"),
        ("TAIWAN SEMICONDUCTOR MANUFACTURING", "TAIWAN SEMICONDUCTOR MANUFACTURING"),
    ],
)
def test_echte_stammformen(bezeichnung: str, erwartet: str) -> None:
    assert stammform(bezeichnung) == erwartet
