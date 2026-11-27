"""Prueflauf der Kennzahlen. Laeuft ohne Datenbank."""

from __future__ import annotations

from decimal import Decimal

from portfolio_agent.kennzahlen import (
    aktives_gewicht, rechne_beitraege, rechne_konzentration,
)

D = Decimal


# --- Konzentration ----------------------------------------------------------

def test_gleichgewichtet_ergibt_die_anzahl_selbst() -> None:
    """Bei vier gleichen Positionen ist die effektive Anzahl genau vier."""
    k = rechne_konzentration([D("0.25")] * 4)
    assert k.effektive_anzahl == 4
    assert k.herfindahl == D("0.25")


def test_konzentration_misst_mehr_als_die_anzahl() -> None:
    """Zwanzig Namen, einer traegt die Haelfte - das sind keine zwanzig."""
    gewichte = [D("0.5")] + [D("0.5") / 19] * 19
    k = rechne_konzentration(gewichte)

    assert k.anzahl == 20
    assert k.effektive_anzahl < 4
    assert k.groesste == D("0.5")


def test_top_kennzahlen() -> None:
    k = rechne_konzentration([D("0.3"), D("0.2"), D("0.15"), D("0.15"),
                              D("0.1"), D("0.05"), D("0.05")])
    assert k.top_fuenf == D("0.9")
    assert k.top_zehn == D("1.0")


def test_leeres_depot_hat_keine_konzentration() -> None:
    assert rechne_konzentration([]) is None
    assert rechne_konzentration([D(0), D(0)]) is None


# --- Ergebnisbeitrag --------------------------------------------------------

POSTEN = [
    ("a", "Grosse Position", D("1000"), D("300")),   # +30 % auf viel Einsatz
    ("b", "Kleine Position", D("100"), D("100")),    # +100 % auf wenig
    ("c", "Verlustbringer", D("400"), D("-200")),
]


def test_beitrag_misst_das_ergebnis_nicht_die_rendite() -> None:
    """Die kleine Position hat die hoehere Rendite und den kleineren Beitrag."""
    e = rechne_beitraege(POSTEN)
    nach_schluessel = {b.schluessel: b for b in e.beitraege}

    assert nach_schluessel["b"].rendite > nach_schluessel["a"].rendite
    assert nach_schluessel["b"].beitrag < nach_schluessel["a"].beitrag


def test_beitraege_addieren_sich_zur_gesamtrendite() -> None:
    """Die Probe: eine Aufteilung, die sich nicht zum Ganzen addiert, ist keine."""
    e = rechne_beitraege(POSTEN)

    assert e.einstand_gesamt == D("1500")
    assert e.gewinn_gesamt == D("200")
    assert e.rendite_gesamt == D("200") / D("1500")
    assert e.probe_geht_auf


def test_beitraege_stehen_absteigend() -> None:
    e = rechne_beitraege(POSTEN)
    assert [b.schluessel for b in e.beitraege] == ["a", "b", "c"]
    assert e.beitraege[-1].beitrag < 0


def test_ungedeckter_teil_wird_ausgewiesen_nicht_genullt() -> None:
    """Was keinen Einstand hat, ist kein Beitrag von null, sondern eine Luecke."""
    e = rechne_beitraege(POSTEN, depotwert=D("3000"), gedeckter_wert=D("1800"))

    assert e.abgedeckt == D("0.6")
    assert e.warnungen and "60.0%" in e.warnungen[0]


def test_ohne_posten_keine_rendite() -> None:
    e = rechne_beitraege([])
    assert e.rendite_gesamt is None
    assert e.probe_geht_auf


# --- Aktives Gewicht --------------------------------------------------------

def test_deckungsgleich_ergibt_null() -> None:
    ist = {"Tech": D("0.5"), "Pharma": D("0.5")}
    assert aktives_gewicht(ist, ist) == 0


def test_kein_gemeinsamer_titel_ergibt_eins() -> None:
    assert aktives_gewicht({"A": D(1)}, {"B": D(1)}) == 1


def test_halbe_abweichung() -> None:
    ist = {"Tech": D("0.7"), "Pharma": D("0.3")}
    soll = {"Tech": D("0.5"), "Pharma": D("0.5")}
    assert aktives_gewicht(ist, soll) == D("0.2")


def test_ohne_sollvorgabe_keine_aussage() -> None:
    """Ohne Ziel gibt es keine Abweichung von null, sondern keine Abweichung."""
    assert aktives_gewicht({"A": D(1)}, {}) is None
