"""Die Einordnung von Meldungen - an echten Schlagzeilen aus dem Feed.

Alle Beispiele hier standen so im Depot-Newsfeed. Erfundene Schlagzeilen
waeren einfacher zu bestehen und wuerden nichts beweisen: die Muster sind
gegen die Formulierungen echter Verlage und Automaten gebaut, nicht gegen
die Vorstellung davon.

Ohne Datenbank, ohne Netz.
"""

from __future__ import annotations

import pytest

from portfolio_agent.nachrichten.einordnung import (
    ARTEN, bezugsgrad, meldungsart, punkt_beschreibung)


@pytest.mark.parametrize("schlagzeile", [
    "Volatus Aerospace Inc. Receives Canadian Defence Contract for Tactical ISR",
    "Drone Volt vereinbart Verkauf von Azur-Drones-Assets an Tonner Drones",
    "IBM, Lockheed Martin establish Swiss quantum innovation hub",
    "SEALSQ Expands Quantum Highway to Nine Hubs Across Four Countries",
    "IBM und NASA veröffentlichen Open-Source Lunar Foundation Model",
    "Rocket Lab stock rises on new solar cell launch",
])
def test_was_die_firma_getan_hat_ist_ein_ereignis(schlagzeile):
    assert meldungsart(schlagzeile).art == "ereignis"


def test_das_ereignis_schlaegt_den_kursrahmen():
    """"Rocket Lab stock rises on new solar cell launch" ist eine Produktmeldung.

    Sie erfuellt beide Muster. Die Solarzelle ist die Nachricht, der Kurs
    ihre Verpackung - deshalb entscheidet die Rangfolge, nicht die
    Reihenfolge der Woerter im Satz.
    """
    assert meldungsart("Rocket Lab stock rises on new solar cell launch").art == "ereignis"


@pytest.mark.parametrize("schlagzeile", [
    "IonQ-Aktie unter 38-Tage-Linie",
    "IBM Aktie heute im Plus - 09.09.2026",
    "Viasat Inc (VSAT) Shares Fall 6.9%",
    "SEALSQ stock falls over 3% as technical weakness persists",
    "Volatus Aerospace Aktie News: Volatus Aerospace haussiert am Nachmittag",
    "KEYS: Keysight Technologies Inc Latest Stock Price, Analysis, News and Trading Ideas",
])
def test_was_nur_der_kurs_war_ist_kurskommentar(schlagzeile):
    assert meldungsart(schlagzeile).art == "kurskommentar"


@pytest.mark.parametrize("schlagzeile", [
    "Morgan Stanley Initiates Coinbase Global at Equalweight With $250 Price Target",
    "Die Rocket Lab (RKLB)-Aktie könnte trotz des Verlusts um 44 % unterbewertet sein",
    "What It Would Take for IonQ Stock to Reach $100",
])
def test_was_jemand_denkt_ist_eine_einschaetzung(schlagzeile):
    assert meldungsart(schlagzeile).art == "einschaetzung"


def test_ohne_muster_wird_nichts_behauptet():
    """"Unklar" ist eine Antwort, kein Fehler.

    Eine Aussage des Vorstands ist kein Vorgang im Unternehmen und keine
    Analystenmeinung. Sie in eine der beiden Schubladen zu zwingen waere
    eine Behauptung ueber den Text, die er nicht hergibt.
    """
    assert meldungsart("Coinbase CEO Says Bitcoin Has Bottomed").art == "unklar"
    assert meldungsart(None).art == "unklar"


def test_jede_einordnung_nennt_ihren_grund():
    """Sonst faellt ein falscher Filter nur durch Fehlendes auf - und das faellt nicht auf."""
    for schlagzeile in ("Volatus Aerospace Wins First Canadian Forces Order",
                        "IonQ-Aktie unter 38-Tage-Linie",
                        "Morgan Stanley Initiates Coinbase at Equalweight"):
        assert meldungsart(schlagzeile).begruendung


def test_die_rangfolge_enthaelt_jede_art():
    """Sonst faellt eine Art beim Sortieren stillschweigend hinten runter."""
    beispiele = ["Volatus Aerospace Wins First Canadian Forces Order",
                 "Morgan Stanley Initiates Coinbase at Equalweight",
                 "Coinbase CEO Says Bitcoin Has Bottomed",
                 "IonQ-Aktie unter 38-Tage-Linie"]
    assert {meldungsart(s).art for s in beispiele} == set(ARTEN)


class TestPflichtmeldungen:
    """8-K: die SEC hat das Ereignis schon definiert, es muss nur uebersetzt werden."""

    def test_die_punkte_entscheiden_ohne_muster(self):
        einordnung = meldungsart("ibm-20260722.htm", punkte="2.02,9.01")
        assert einordnung.art == "ereignis"
        assert "Geschäftsergebnis" in einordnung.begruendung

    def test_anlagen_treten_hinter_den_tragenden_punkt_zurueck(self):
        """9.01 sagt nur, dass Anlagen beiliegen - das ist kein Ereignis, sondern ein Hinweis."""
        assert punkt_beschreibung("1.01,9.01") == "Wesentliche Vertragsvereinbarung"

    def test_ein_punkt_ohne_inhalt_bleibt_stehen_wenn_er_allein_ist(self):
        """Sonst waere die Meldung ohne Beschreibung - und das waere keine bessere Auskunft."""
        assert punkt_beschreibung("9.01") == "Abschlüsse und Anlagen"

    def test_ein_unbekannter_punkt_wird_nicht_verschwiegen(self):
        """Wie bei den Laendern: was nicht in der Tabelle steht, faellt beim Lesen auf."""
        assert punkt_beschreibung("6.03") == "Punkt 6.03"


class TestBezugsgrad:
    """Handelt die Meldung von der Firma, oder nennt sie sie nur?"""

    def test_der_name_vorn_heisst_hauptsache(self):
        assert bezugsgrad("IBM, NASA launch AI model to help map ice on Moon", "IBM").grad == "haupt"

    def test_eine_kuerzelliste_macht_die_firma_zum_beiwerk(self):
        """"4 stocks to watch on Thursday: WPC, IBM, M, and META" - vier Firmen, keine gemeint."""
        bezug = bezugsgrad("4 stocks to watch on Thursday: WPC, IBM, M, and META", "IBM")
        assert bezug.grad == "neben"

    def test_zwei_beteiligte_sind_keine_liste(self):
        """"IBM, NASA launch ..." nennt zwei Beteiligte an einer Sache, nicht vier Titel."""
        assert bezugsgrad("IBM, NASA launch AI model", "IBM").grad == "haupt"

    def test_wer_erst_nach_dem_doppelpunkt_vorkommt_ist_nebensache(self):
        bezug = bezugsgrad(
            "Lockheed Martin-Aktie: Was haben Quantencomputer von IBM mit Rüstung zu tun?", "IBM")
        assert bezug.grad == "neben"

    def test_der_eigene_doppelpunkt_schadet_nicht(self):
        """"Rocket Lab: SpaceX zieht die Aktie mit" - der Name steht davor."""
        assert bezugsgrad("Rocket Lab: SpaceX zieht die Aktie mit", "Rocket Lab").grad == "haupt"

    def test_sponsoring_ist_keine_meldung(self):
        bezug = bezugsgrad("Watch 2026 Primetime at the US Open presented by IBM", "IBM")
        assert bezug.grad == "rand"

    def test_ohne_namen_in_der_schlagzeile_nicht_hauptsache_aber_auch_kein_muell(self):
        """Manche Verlage fuehren den Namen nur im Text. Das ist kein Grund zu verwerfen."""
        assert bezugsgrad("Quantenrechner für Lugano", "IBM").grad == "neben"

    def test_gattungszusatz_stoert_die_suche_nicht(self):
        """Der Feed fuehrt "Coinbase Global (A)"; die Schlagzeile schreibt "Coinbase"."""
        assert bezugsgrad("Coinbase CEO calls the bottom in Bitcoin",
                          "Coinbase Global (A)").grad == "haupt"
