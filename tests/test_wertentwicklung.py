"""Prueflauf der Wertentwicklung. Laeuft ohne Datenbank.

Der wichtigste Fall ist der, in dem nichts ausgegeben wird: eine lueckenhafte
Kaufhistorie ergibt keinen Einstand, und eine Zahl daraus waere geraten.
"""

from __future__ import annotations

from datetime import date
from decimal import Decimal

from portfolio_agent.steuer.fifo import Buchung, bilde_fifolage
from portfolio_agent.wertentwicklung import rechne_wertentwicklung

D = Decimal

KAEUFE = [
    Buchung("k1", date(2024, 1, 10), "kauf", D("10"), D("80"), D("1")),
    Buchung("k2", date(2025, 6, 1), "kauf", D("10"), D("120"), D("1")),
]


def test_buchgewinn_aus_fifo_einstand() -> None:
    """Einstand ist die Summe der Anschaffungskosten, Gebuehren eingerechnet."""
    lage = bilde_fifolage(KAEUFE)
    e = rechne_wertentwicklung("X", lage, D("20"), D("3000"))

    assert e.einstand_eur == D("2002.00")     # 800 + 1200 + 2 Gebuehr
    assert e.buchgewinn_eur == D("998.00")
    assert e.einstandskurs == D("100.10")
    assert e.einstand_belastbar


def test_verlust_wird_als_verlust_ausgewiesen() -> None:
    e = rechne_wertentwicklung("X", bilde_fifolage(KAEUFE), D("20"), D("1500"))
    assert e.buchgewinn_eur == D("-502.00")
    assert e.buchgewinn_quote < 0


def test_dividenden_stehen_neben_dem_buchgewinn_nicht_darin() -> None:
    """Geflossenes und nicht Realisiertes sind verschiedene Fragen."""
    e = rechne_wertentwicklung("X", bilde_fifolage(KAEUFE), D("20"), D("3000"),
                               dividenden_eur=D("45.50"))

    assert e.buchgewinn_eur == D("998.00")
    assert e.dividenden_eur == D("45.50")
    assert e.gesamt_eur == D("1043.50")


def test_luecke_in_der_historie_ergibt_keinen_einstand() -> None:
    """Zwanzig Stueck gekauft, dreissig im Depot: da fehlen Buchungen."""
    e = rechne_wertentwicklung("X", bilde_fifolage(KAEUFE), D("30"), D("4500"))

    assert e.einstand_eur is None
    assert e.buchgewinn_eur is None
    assert e.buchgewinn_quote is None
    assert e.gesamt_eur is None
    assert e.einstand_belastbar is False
    # Die Warnung nennt beide Stueckzahlen, damit die Luecke nachvollziehbar
    # ist - auf ein einzelnes Wort zu pruefen waere ein Test des Wortlauts.
    warnung = " ".join(e.warnungen)
    assert "20,0000 Stück" in warnung and "30,0000 Stück" in warnung
    assert "geraten" in warnung


def test_ohne_kaufbuchungen_kein_einstand() -> None:
    e = rechne_wertentwicklung("X", bilde_fifolage([]), D("10"), D("1000"))

    assert e.einstand_eur is None
    assert e.einstand_belastbar is False
    assert "Keine Kaufbuchungen" in " ".join(e.warnungen)


def test_bruchstuecke_aus_sparplaenen_gelten_als_deckungsgleich() -> None:
    """Rundungsreste im zehntausendstel Bereich sind keine Luecke."""
    kaeufe = [Buchung("k1", date(2025, 1, 1), "kauf", D("1.480867"), D("16.882"))]
    e = rechne_wertentwicklung("X", bilde_fifolage(kaeufe), D("1.48087"), D("30"))

    assert e.einstand_belastbar
    assert e.einstand_eur is not None


def test_teilverkauf_mindert_den_einstand_nach_fifo() -> None:
    """Nach einem Verkauf zaehlen nur die verbliebenen Tranchen."""
    buchungen = [*KAEUFE, Buchung("v1", date(2026, 1, 5), "verkauf", D("10"), D("150"))]
    lage = bilde_fifolage(buchungen)
    e = rechne_wertentwicklung("X", lage, D("10"), D("1400"))

    # Die aeltere Tranche zu 80 ist weg; es bleibt die zu 120 plus Gebuehr.
    assert e.einstand_eur == D("1201.00")
    assert e.buchgewinn_eur == D("199.00")


def test_warnungen_der_fifo_lage_werden_durchgereicht() -> None:
    buchungen = [
        Buchung("k1", date(2024, 1, 1), "kauf", D("5"), D("100")),
        Buchung("v1", date(2024, 6, 1), "verkauf", D("8"), D("120")),
    ]
    e = rechne_wertentwicklung("X", bilde_fifolage(buchungen), D("0"), D("0"))
    assert any("unvollständig" in w for w in e.warnungen)
