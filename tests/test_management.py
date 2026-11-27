"""Portfoliomanagement: die Rechnungen, ohne Datenbank.

Die Zahlen sind klein und von Hand nachrechenbar - das ist der Punkt.
"""

from __future__ import annotations

import math
from datetime import date, timedelta
from decimal import Decimal

from portfolio_agent.management.rechnung import (
    depotvolatilitaet, gewichteter_schnitt, groesster_rueckgang, kassenreichweite,
    korrelation, szenario, themenverteilung, volatilitaet, wochenrenditen,
)

START = date(2025, 1, 6)


def reihe(kurse):
    return [(START + timedelta(weeks=i), Decimal(str(k))) for i, k in enumerate(kurse)]


def test_wochenrenditen_sind_stetig():
    r = wochenrenditen(reihe([100, 110, 99]))
    assert list(r.values()) == [math.log(1.1), math.log(0.9)]


def test_volatilitaet_braucht_ein_halbes_jahr():
    assert volatilitaet(wochenrenditen(reihe([100] * 10))) is None
    flach = wochenrenditen(reihe([100 + (i % 2) for i in range(40)]))
    assert volatilitaet(flach) is not None and volatilitaet(flach) > 0


def test_groesster_rueckgang_misst_vom_hoechststand():
    assert groesster_rueckgang(reihe([100, 120, 60, 90, 130])) == 60 / 120 - 1
    assert groesster_rueckgang(reihe([100, 110, 120])) == 0.0


def test_korrelation_ueber_gemeinsame_wochen():
    # Verdoppelung je Woche: exakt gleiche Rendite, keine Streuung, keine Korrelation.
    a = wochenrenditen(reihe([2 ** i for i in range(40)]))
    b = wochenrenditen(reihe([3 * 2 ** i for i in range(40)]))
    assert korrelation(a, b) is None
    auf = wochenrenditen(reihe([100 + (i % 3) * 5 for i in range(40)]))
    ab = wochenrenditen(reihe([100 - (i % 3) * 5 for i in range(40)]))
    assert korrelation(auf, ab) < -0.9
    assert korrelation(auf, auf) > 0.999


def test_depotvolatilitaet_nennt_die_abdeckung():
    lang = wochenrenditen(reihe([100 + (i % 4) * 3 for i in range(60)]))
    kurz = wochenrenditen(reihe([100 + (i % 2) * 3 for i in range(10)]))
    d = depotvolatilitaet({"A": 0.6, "B": 0.4}, {"A": lang, "B": kurz})
    assert d.volatilitaet is not None
    assert d.fehlend == ["B"] and d.abdeckung == 0.6
    # Eine Position allein: Schnitt gleich Depot, Quote 1.
    assert abs(d.diversifikationsquote - 1) < 1e-9


def test_zwei_gegenlaeufige_positionen_streuen():
    auf = wochenrenditen(reihe([100 + (i % 3) * 5 for i in range(40)]))
    ab = wochenrenditen(reihe([100 - (i % 3) * 5 for i in range(40)]))
    d = depotvolatilitaet({"A": 0.5, "B": 0.5}, {"A": auf, "B": ab})
    assert d.diversifikationsquote > 1.5


def test_gewichteter_schnitt_zaehlt_nur_was_einen_wert_hat():
    beta, abdeckung = gewichteter_schnitt({"A": 0.5, "B": 0.3, "C": 0.2}, {"A": 2.0, "B": 1.0, "C": None})
    assert abs(beta - (0.5 * 2 + 0.3 * 1) / 0.8) < 1e-9
    assert abdeckung == 0.8


def test_kassenreichweite_in_monaten():
    assert kassenreichweite(Decimal(120), Decimal(-60)) == 24.0
    assert kassenreichweite(Decimal(120), Decimal(60)) is None   # erwirtschaftet Mittel
    assert kassenreichweite(None, Decimal(-60)) is None


def test_themen_buendeln_ueber_sektoren_hinweg():
    themen = themenverteilung(
        {"viasat": 0.23, "rocket_lab": 0.06, "ionq": 0.07, "ibm": 0.05},
        {"viasat": "Satelliten", "rocket_lab": "Satelliten", "ionq": "Quantum"},
        namen={"viasat": "ViaSat"},
    )
    assert [t.name for t in themen] == ["Satelliten", "Quantum", "ohne Thema"]
    assert abs(themen[0].gewicht - 0.29) < 1e-9 and themen[0].firmen == ["ViaSat", "rocket_lab"]
    assert themen[-1].firmen == ["ibm"]


def test_szenario_ist_gewicht_mal_schock():
    assert szenario(0.2288, -0.5) == -0.1144
