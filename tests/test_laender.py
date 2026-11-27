"""Ein Land, eine Schreibweise - und nichts erraten.

Der Anlass steht in den echten Daten: der Broker liefert "US", die
Bestandsdatei "Vereinigte Staaten", und die Laenderachse zeigte beides
untereinander. 66,49 % plus 18,50 %, und keine der beiden Zahlen beantwortete
die Frage, wieviel USA im Depot steckt.
"""

from __future__ import annotations

import pytest

from portfolio_agent.zuordnung.laender import ISO_ZU_NAME, deutscher_name


@pytest.mark.parametrize("eingabe", ["US", "us", "Vereinigte Staaten", "USA"])
def test_alle_schreibweisen_der_usa_treffen_sich(eingabe):
    assert deutscher_name(eingabe) == "Vereinigte Staaten"


@pytest.mark.parametrize("eingabe, erwartet", [
    ("NL", "Niederlande"),
    ("Niederlande", "Niederlande"),
    ("GB", "Vereinigtes Königreich"),
    ("UK", "Vereinigtes Königreich"),
    ("Vereinigtes Königreich", "Vereinigtes Königreich"),
    ("KR", "Südkorea"),
    ("Korea", "Südkorea"),
    ("KY", "Kaimaninseln"),
    ("CH", "Schweiz"),
    ("Schweiz", "Schweiz"),
])
def test_kuerzel_und_name_fuehren_auf_dasselbe(eingabe, erwartet):
    assert deutscher_name(eingabe) == erwartet


def test_die_uebersetzung_ist_stabil():
    """Zweimal angewandt kommt dasselbe heraus.

    Sonst haengt das Ergebnis davon ab, wie oft die Angabe durch die
    Uebersetzung gelaufen ist - und das waere ein Fehler, der sich erst nach
    dem zweiten Abruf zeigt.
    """
    for kuerzel, name in ISO_ZU_NAME.items():
        assert deutscher_name(name) == name, kuerzel


@pytest.mark.parametrize("ohne", ["-", "", "  ", "n/a", "unbekannt"])
def test_was_kein_land_ist_wird_keins(ohne):
    """iShares schreibt "-", wo nichts bekannt ist.

    Daraus ein Land zu machen hiesse, eine Gruppe zu erfinden. None heisst
    "keine Angabe", und die Achse zeigt es als solche.
    """
    assert deutscher_name(ohne) is None


def test_unbekanntes_bleibt_stehen_statt_zu_verschwinden():
    """Ein fehlendes Kuerzel ist eine Aufforderung, die Tabelle zu ergaenzen.

    Nach "Sonstige" geraeumt waere es unsichtbar; erraten waere es falsch.
    Also steht es da, wie es kam, und faellt beim Lesen auf.
    """
    assert deutscher_name("ZZ") == "ZZ"
    assert deutscher_name("Freistaat Flachland") == "Freistaat Flachland"


@pytest.mark.parametrize("keins", ["12", "--", "0", "///"])
def test_eine_angabe_ohne_buchstaben_ist_kein_land(keins):
    """Sie ist eine leere Zelle in Verkleidung, kein Landesname."""
    assert deutscher_name(keins) is None


def test_none_bleibt_none():
    assert deutscher_name(None) is None
