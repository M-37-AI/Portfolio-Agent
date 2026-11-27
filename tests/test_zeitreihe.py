"""Prueflauf der Zeitachse. Laeuft ohne Datenbank.

Der Kern ist der Unterschied zwischen zeitgewichteter und geldgewichteter
Rendite: wer per Sparplan einzahlt, bekommt zwei verschiedene Zahlen, und keine
davon ist die richtigere - sie messen Verschiedenes.
"""

from __future__ import annotations

from datetime import date
from decimal import Decimal

from portfolio_agent.steuer.fifo import Buchung
from portfolio_agent.zeitreihe import (
    auf_jahr, geldgewichtet, rechne_zeitreihe,
)

D = Decimal


def kurse(*paare):
    return {"X": [(t, D(k)) for t, k in paare]}


# --- Wertreihe --------------------------------------------------------------

def test_wert_folgt_bestand_mal_kurs() -> None:
    b = [Buchung("k1", date(2026, 1, 1), "kauf", D("10"), D("100"), isin="X")]
    r = rechne_zeitreihe(b, kurse((date(2026, 1, 1), 100), (date(2026, 2, 1), 120)),
                         [date(2026, 1, 1), date(2026, 2, 1)])

    assert [p.wert for p in r.punkte] == [D("1000"), D("1200")]
    assert r.punkte[0].fluss == D("1000")


def test_kurs_wird_fortgeschrieben_nicht_erfunden() -> None:
    """An einem Tag ohne Kurs gilt der letzte bekannte."""
    b = [Buchung("k1", date(2026, 1, 1), "kauf", D("1"), D("100"), isin="X")]
    r = rechne_zeitreihe(b, kurse((date(2026, 1, 1), 100)),
                         [date(2026, 1, 1), date(2026, 1, 5)])
    assert r.punkte[1].wert == D("100")


def test_fehlende_kursreihe_wird_gemeldet() -> None:
    b = [Buchung("k1", date(2026, 1, 1), "kauf", D("1"), D("100"), isin="Y")]
    r = rechne_zeitreihe(b, kurse((date(2026, 1, 1), 100)), [date(2026, 1, 1)])

    assert r.punkte[0].wert == 0
    assert r.warnungen and "Y" in r.warnungen[0]


def test_verkauf_mindert_bestand_und_gilt_als_abfluss() -> None:
    b = [
        Buchung("k1", date(2026, 1, 1), "kauf", D("10"), D("100"), isin="X"),
        Buchung("v1", date(2026, 2, 1), "verkauf", D("4"), D("120"), isin="X"),
    ]
    r = rechne_zeitreihe(b, kurse((date(2026, 1, 1), 100), (date(2026, 2, 1), 120)),
                         [date(2026, 1, 1), date(2026, 2, 1)])

    assert r.punkte[1].wert == D("720")     # 6 Stueck zu 120
    assert r.punkte[1].fluss == D("-480")   # 4 zu 120 abgeflossen


# --- Zeitgewichtete Rendite -------------------------------------------------

def test_zeitgewichtet_ist_die_kursentwicklung() -> None:
    """Ein Kauf, keine weiteren Zufluesse: die Rendite ist die des Kurses."""
    b = [Buchung("k1", date(2026, 1, 1), "kauf", D("10"), D("100"), isin="X")]
    r = rechne_zeitreihe(b, kurse((date(2026, 1, 1), 100), (date(2026, 7, 1), 150)),
                         [date(2026, 1, 1), date(2026, 7, 1)])

    assert r.zeitgewichtet == D("0.5")


def test_einzahlung_verfaelscht_die_zeitgewichtete_rendite_nicht() -> None:
    """Der Punkt der zeitgewichteten Rendite: Zufluesse zaehlen nicht als Ertrag.

    Kurs verdoppelt sich, dazwischen wird nachgekauft - die Rendite bleibt die
    des Kurses, nicht die des gewachsenen Depotwerts.
    """
    b = [
        Buchung("k1", date(2026, 1, 1), "kauf", D("10"), D("100"), isin="X"),
        Buchung("k2", date(2026, 4, 1), "kauf", D("10"), D("150"), isin="X"),
    ]
    r = rechne_zeitreihe(
        b,
        kurse((date(2026, 1, 1), 100), (date(2026, 4, 1), 150), (date(2026, 7, 1), 200)),
        [date(2026, 1, 1), date(2026, 4, 1), date(2026, 7, 1)],
    )
    # 100 -> 150 -> 200 ergibt 1,5 x 1,3333 = 2,0
    assert abs(r.zeitgewichtet - D("1")) < D("0.0001")


def test_ohne_kapital_gibt_es_keine_periodenrendite() -> None:
    """Bevor etwas im Depot lag, war nichts zu verzinsen."""
    b = [Buchung("k1", date(2026, 3, 1), "kauf", D("1"), D("100"), isin="X")]
    r = rechne_zeitreihe(b, kurse((date(2026, 3, 1), 100), (date(2026, 4, 1), 110)),
                         [date(2026, 1, 1), date(2026, 3, 1), date(2026, 4, 1)])

    assert r.punkte[0].wert == 0
    assert abs(r.zeitgewichtet - D("0.1")) < D("0.0001")


# --- Groesster Rueckgang ----------------------------------------------------

def test_rueckgang_wird_auf_dem_index_gemessen_nicht_auf_dem_wert() -> None:
    """Sonst saehe eine Einzahlung wie eine Erholung aus."""
    b = [
        Buchung("k1", date(2026, 1, 1), "kauf", D("10"), D("100"), isin="X"),
        # Nach dem Kurssturz wird nachgekauft; der Depotwert steigt dadurch,
        # erholt hat sich nichts.
        Buchung("k2", date(2026, 3, 1), "kauf", D("40"), D("50"), isin="X"),
    ]
    r = rechne_zeitreihe(
        b,
        kurse((date(2026, 1, 1), 100), (date(2026, 2, 1), 50), (date(2026, 3, 1), 50)),
        [date(2026, 1, 1), date(2026, 2, 1), date(2026, 3, 1)],
    )
    rueckgang, von, bis = r.groesster_rueckgang

    assert r.punkte[2].wert > r.punkte[1].wert       # Wert gestiegen
    assert abs(rueckgang - D("-0.5")) < D("0.0001")  # Rueckgang trotzdem 50 %
    assert von == date(2026, 1, 1)


def test_ohne_rueckgang_kein_befund() -> None:
    b = [Buchung("k1", date(2026, 1, 1), "kauf", D("1"), D("100"), isin="X")]
    r = rechne_zeitreihe(b, kurse((date(2026, 1, 1), 100), (date(2026, 2, 1), 120)),
                         [date(2026, 1, 1), date(2026, 2, 1)])
    assert r.groesster_rueckgang is None


# --- Geldgewichtete Rendite -------------------------------------------------

def test_geldgewichtet_bei_einer_einzahlung() -> None:
    """100 rein, nach einem Jahr 110 wert: 10 % jaehrlich."""
    r = geldgewichtet([(date(2025, 1, 1), D("100"))], D("110"), date(2026, 1, 1))
    assert abs(r - D("0.1")) < D("0.001")


def test_geldgewichtet_gewichtet_spaetes_geld_schwaecher() -> None:
    """Der Unterschied zur zeitgewichteten Rendite, in einer Zahl.

    Wer erst spaet viel nachlegt, hat weniger vom fruehen Anstieg - und genau
    das misst die geldgewichtete Rendite.
    """
    frueh = geldgewichtet([(date(2025, 1, 1), D("1000"))], D("1200"), date(2026, 1, 1))
    spaet = geldgewichtet(
        [(date(2025, 1, 1), D("100")), (date(2025, 12, 1), D("900"))],
        D("1200"), date(2026, 1, 1),
    )
    assert spaet > frueh


def test_ohne_endwert_keine_rendite() -> None:
    assert geldgewichtet([(date(2025, 1, 1), D("100"))], D("0"), date(2026, 1, 1)) is None


def test_ohne_zahlungen_keine_rendite() -> None:
    assert geldgewichtet([], D("100"), date(2026, 1, 1)) is None


# --- Hochrechnung -----------------------------------------------------------

def test_unter_einem_jahr_wird_nicht_hochgerechnet() -> None:
    """Aus drei guten Monaten eine Jahresrendite zu machen ist eine Behauptung."""
    assert auf_jahr(D("0.3"), tage=90) is None


def test_ueber_ein_jahr_wird_auf_das_jahr_gerechnet() -> None:
    # Zwei Jahre, insgesamt +21 % ergibt 10 % jaehrlich.
    assert abs(auf_jahr(D("0.21"), tage=730) - D("0.1")) < D("0.001")


# --- Unvollstaendige Kursreihen ---------------------------------------------

def test_spaet_beginnende_kursreihe_erzeugt_keinen_scheingewinn() -> None:
    """Der Fall aus dem echten Depot.

    Der Broker reicht nur fuenf Jahre zurueck. Ein Papier, das laenger im Depot
    liegt, taucht mit dem Beginn seiner Kursreihe im Wert auf - ohne Zufluss.
    Wer darueber hinweg rechnet, bucht einen Gewinn, den es nie gab.
    """
    b = [
        Buchung("k1", date(2026, 1, 1), "kauf", D("10"), D("100"), isin="X"),
        Buchung("k2", date(2026, 1, 1), "kauf", D("10"), D("100"), isin="Y"),
    ]
    reihen = {
        "X": [(date(2026, 1, 1), D("100")), (date(2026, 2, 1), D("100")),
              (date(2026, 3, 1), D("110"))],
        # Y setzt erst im Februar ein, obwohl es seit Januar im Depot liegt.
        "Y": [(date(2026, 2, 1), D("100")), (date(2026, 3, 1), D("100"))],
    }
    r = rechne_zeitreihe(b, reihen,
                         [date(2026, 1, 1), date(2026, 2, 1), date(2026, 3, 1)])

    assert r.punkte[0].vollstaendig is False
    assert r.punkte[1].vollstaendig is True
    assert r.gemessen_ab == date(2026, 2, 1)
    # Gemessen wird nur Februar -> Maerz: X steigt um 10 %, Y bleibt.
    assert abs(r.zeitgewichtet - D("0.05")) < D("0.0001")
    assert r.warnungen and "Y" in r.warnungen[0]


def test_ohne_vollstaendigen_stichtag_keine_rendite() -> None:
    b = [Buchung("k1", date(2026, 1, 1), "kauf", D("1"), D("100"), isin="Z")]
    r = rechne_zeitreihe(b, {"X": [(date(2026, 1, 1), D("100"))]},
                         [date(2026, 1, 1), date(2026, 2, 1)])

    assert r.zeitgewichtet is None
    assert r.gemessen_ab is None
    assert r.groesster_rueckgang is None
