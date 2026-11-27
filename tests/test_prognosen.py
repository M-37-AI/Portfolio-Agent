"""Prueflauf des Prognose-Logbuchs. Laeuft ohne Datenbank.

Der wichtigste Fall ist die Ablehnung: ein Logbuch, das alles annimmt, fuehrt
keine Trefferquote, sondern eine Sammlung von Meinungen.
"""

from __future__ import annotations

from datetime import date
from decimal import Decimal

import pytest

from portfolio_agent.prognosen.auswertung import Status, Trefferbilanz, werte_aus
from portfolio_agent.prognosen.falsifizierbarkeit import (
    Bezugsart, Richtung, pruefe_falsifizierbarkeit,
)

D = Decimal
HEUTE = date(2026, 9, 10)


def pruefe(aussage: str, **kwargs):
    return pruefe_falsifizierbarkeit(aussage, heute=HEUTE, **kwargs)


# --- Ablehnung --------------------------------------------------------------

def test_die_aussage_aus_der_aufgabenstellung_wird_abgelehnt() -> None:
    ergebnis = pruefe("Tech ist ambitioniert bewertet")

    assert ergebnis.angenommen is False
    assert set(ergebnis.fehlend) == {"bezug", "richtung", "pruefdatum"}


@pytest.mark.parametrize(
    "aussage",
    [
        "Tech ist ambitioniert bewertet",
        "NVIDIA sieht teuer aus",
        "Das Depot ist zu US-lastig",
        "Der Markt wird volatil bleiben",
        "US67066G1040 ist ueberbewertet",
        "Ich wuerde da vorsichtig sein",
    ],
)
def test_unpruefbare_aussagen_werden_abgelehnt(aussage: str) -> None:
    assert pruefe(aussage).angenommen is False


def test_ablehnung_nennt_was_fehlt() -> None:
    """Eine Ablehnung ist kein Fehler, sondern eine Aufforderung."""
    ergebnis = pruefe("Tech ist ambitioniert bewertet")

    assert "nicht falsifizierbar" in ergebnis.begruendung
    assert "Es fehlt" in ergebnis.begruendung
    # Das Wertungswort wird benannt, damit erkennbar ist, woran es lag.
    assert "ambitioniert" in ergebnis.begruendung
    # Und ein Beispiel steht dabei.
    assert "31.12.2026" in ergebnis.begruendung


def test_aussage_ueber_die_vergangenheit_ist_keine_prognose() -> None:
    ergebnis = pruefe("US67066G1040 lag am 01.01.2020 unter 5 EUR")

    assert ergebnis.angenommen is False
    assert ergebnis.fehlend == ["pruefdatum"]
    assert "Vergangenheit" in ergebnis.begruendung


def test_vergleich_ohne_wert_wird_abgelehnt() -> None:
    """'unter' braucht eine Zahl; ohne sie ist nichts zu vergleichen."""
    ergebnis = pruefe("US67066G1040 liegt am 31.12.2026 unter dem Buchwert")

    assert ergebnis.angenommen is False
    assert "schwelle" in ergebnis.fehlend


# --- Annahme ----------------------------------------------------------------

def test_die_angenommene_aussage_aus_der_aufgabenstellung() -> None:
    ergebnis = pruefe("US67066G1040 liegt am 31.12.2026 unter 120 EUR")

    assert ergebnis.angenommen is True
    assert ergebnis.bezug == "US67066G1040"
    assert ergebnis.bezug_art is Bezugsart.ISIN
    assert ergebnis.richtung is Richtung.UNTER
    assert ergebnis.schwelle == D("120")
    assert ergebnis.einheit == "EUR"
    assert ergebnis.pruefdatum == date(2026, 12, 31)


def test_richtungsaussage_ohne_wert_wird_angenommen() -> None:
    """'faellt' bezieht sich auf den Kurs bei Eintragung - das genuegt."""
    ergebnis = pruefe("US67066G1040 faellt bis zum Jahresende")

    assert ergebnis.angenommen is True
    assert ergebnis.richtung is Richtung.FAELLT
    assert ergebnis.schwelle is None
    assert ergebnis.pruefdatum == date(2026, 12, 31)


def test_prozentangabe_wird_als_veraenderung_gelesen() -> None:
    """'steigt um mindestens 10 %' misst eine Veraenderung, keinen Stand."""
    ergebnis = pruefe("US67066G1040 steigt um mindestens 10 % bis Q4 2026")

    assert ergebnis.richtung is Richtung.STEIGT
    assert ergebnis.schwelle_prozent == D("10")
    assert ergebnis.schwelle is None
    assert ergebnis.inklusive is True


def test_betragsangabe_wird_als_stand_gelesen() -> None:
    ergebnis = pruefe("US67066G1040 faellt unter 100 EUR bis 31.03.2027")

    assert ergebnis.richtung is Richtung.UNTER
    assert ergebnis.schwelle == D("100")


def test_bezug_darf_ausdruecklich_uebergeben_werden() -> None:
    """Ein Firmenname ist ohne Index nicht erkennbar - dafuer gibt es das Feld."""
    ergebnis = pruefe(
        "NVIDIA wird bis Jahresende fallen",
        bezug="nvidia", pruefdatum=date(2026, 12, 31),
    )
    assert ergebnis.angenommen is True
    assert ergebnis.bezug_art is Bezugsart.FIRMA


@pytest.mark.parametrize(
    "aussage,erwartet",
    [
        ("US67066G1040 unter 100 EUR am 2027-01-15", date(2027, 1, 15)),
        ("US67066G1040 unter 100 EUR am 15.01.2027", date(2027, 1, 15)),
        ("US67066G1040 unter 100 EUR am 15. Januar 2027", date(2027, 1, 15)),
        ("US67066G1040 unter 100 EUR bis Q2 2027", date(2027, 6, 30)),
        ("US67066G1040 unter 100 EUR zum Jahresende", date(2026, 12, 31)),
        # Ohne Jahresangabe das naechste Vorkommen, nicht das vergangene.
        ("US67066G1040 unter 100 EUR am 31.12.", date(2026, 12, 31)),
        ("US67066G1040 unter 100 EUR am 01.03.", date(2027, 3, 1)),
    ],
)
def test_datumsformen(aussage: str, erwartet: date) -> None:
    assert pruefe(aussage).pruefdatum == erwartet


# --- Auswertung -------------------------------------------------------------

def test_eingetroffen_und_verfehlt() -> None:
    assert werte_aus(Richtung.UNTER, D("95"), D("120")).status is Status.EINGETROFFEN
    assert werte_aus(Richtung.UNTER, D("130"), D("120")).status is Status.VERFEHLT


def test_grenzwert_wird_bei_mindestens_eingeschlossen() -> None:
    """'mindestens 10 %' trifft bei genau 10 % zu, 'ueber 10 %' nicht."""
    genau = werte_aus(Richtung.STEIGT, D("165"), None, D("10"), D("150"), inklusive=True)
    knapp = werte_aus(Richtung.STEIGT, D("165"), None, D("10"), D("150"), inklusive=False)

    assert genau.status is Status.EINGETROFFEN
    assert knapp.status is Status.VERFEHLT


def test_richtungsaussage_misst_gegen_den_kursstand() -> None:
    aus = werte_aus(Richtung.FAELLT, D("140"), kursstand=D("150"))
    assert aus.status is Status.EINGETROFFEN
    assert aus.schwelle_effektiv == D("150")


def test_ohne_kurs_bleibt_die_prognose_unentschieden() -> None:
    """Als verfehlt zu buchen waere ebenso falsch wie als eingetroffen."""
    aus = werte_aus(Richtung.UNTER, None, D("120"))
    assert aus.status is Status.NICHT_PRUEFBAR


def test_richtungsaussage_ohne_bezugspunkt_ist_nicht_pruefbar() -> None:
    aus = werte_aus(Richtung.STEIGT, D("140"), kursstand=None)
    assert aus.status is Status.NICHT_PRUEFBAR


# --- Trefferbilanz ----------------------------------------------------------

def test_trefferquote_zaehlt_nur_ausgewertete() -> None:
    bilanz = Trefferbilanz(eingetroffen=3, verfehlt=2, offen=7, nicht_pruefbar=1)
    assert bilanz.ausgewertet == 5
    assert bilanz.trefferquote == D("0.6")


def test_ohne_auswertung_gibt_es_keine_quote() -> None:
    bilanz = Trefferbilanz(offen=5)
    assert bilanz.trefferquote is None
    assert "keine Quote" in bilanz.hinweis


def test_bilanz_nennt_die_schwaeche_kleiner_zahlen() -> None:
    bilanz = Trefferbilanz(eingetroffen=2, verfehlt=1)
    assert "sagt über die Treffsicherheit nichts" in bilanz.hinweis


def test_abgelehnte_aussagen_werden_ausgewiesen() -> None:
    """Wer nur die angenommenen zaehlt, fuehrt eine geschoente Statistik."""
    bilanz = Trefferbilanz(eingetroffen=10, verfehlt=5, abgelehnt=40)
    assert "abgelehnt" in bilanz.hinweis
