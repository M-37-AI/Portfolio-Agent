"""Aus gerissenen Regeln werden Sätze.

Geprueft wird dreierlei: dass nur die Regeln zur Aufstellung des Depots einen
Hinweis ergeben, dass jeder Hinweis seine Konvention mitbringt, und dass
keiner davon eine Anweisung ist. Das letzte ist die eigentliche Regel dieses
Moduls - ein Hinweis benennt und fragt, er weist nicht an.

Ohne Datenbank, ohne Netz.
"""

from __future__ import annotations

import re

import pytest

from portfolio_agent.management.hinweise import FELD_JE_REGEL, als_json, hinweise

KENNZAHLEN = {
    "firmen": 181,
    "effektive_anzahl": 12.0,
    "groesste_firma": {"name": "ViaSat", "gewicht": 0.229},
    "spitzen": {"land": {"name": "Vereinigte Staaten", "gewicht": 0.846, "firmen": 124},
                "sektor": {"name": "Telekommunikation", "gewicht": 0.287, "firmen": 5}},
}

MANAGEMENT = {
    "vorhanden": True,
    "beta": {"wert": 1.74, "abdeckung": 0.79},
    "verlustschreiber": {"gewicht": 0.51, "abdeckung": 0.73},
    "groesstes_thema": {"name": "Satelliten", "gewicht": 0.413},
    "themen": [{"name": "Satelliten", "gewicht": 0.413, "anzahl": 6}],
    "korrelationen": {"hoechste": [{"a": "IonQ", "b": "Rigetti", "r": 0.85, "wochen": 41}]},
    "reichweiten": [("Rigetti", 6.0), ("Spire Global", 8.0), ("IBM", 40.0)],
    "szenarien": [{"name": "ViaSat", "gewicht": 0.229,
                   "wirkung": {"-0.5": {"anteil": -0.114}}}],
}


def regel(schluessel, *, bestanden=False, wert=None, grenze=None,
          richtung="max", ist="", schwelle=""):
    return {"schluessel": schluessel, "bestanden": bestanden, "wert": wert,
            "grenze": grenze, "richtung": richtung, "ist": ist, "schwelle": schwelle}


ALLE_GERISSEN = [
    regel("klumpen", wert=22.9, grenze=10.0),
    regel("streuung", wert=12.0, grenze=10.0, richtung="min"),
    regel("ziel", wert=8.7, grenze=5.0, ist="8,70 Punkte (Telekommunikation)",
          schwelle="unter 5 Punkten je Gruppe"),
    regel("spitze_land", wert=84.56, grenze=60.0),
    regel("spitze_sektor", wert=28.7, grenze=40.0),
    regel("thema", wert=41.3, grenze=30.0),
    regel("beta", wert=1.74, grenze=1.5),
    regel("gleichlauf", wert=0.85, grenze=0.7),
    regel("verlustschreiber", wert=51.0, grenze=30.0),
    regel("reichweite", wert=6.0, grenze=12.0, richtung="min"),
]


@pytest.fixture
def liste():
    return hinweise(ALLE_GERISSEN, KENNZAHLEN, MANAGEMENT)


def liste_fuer(schluessel):
    """Nur eine Regel, fuer Faelle, in denen die Reihenfolge nichts beitraegt."""
    return hinweise([r for r in ALLE_GERISSEN if r['schluessel'] == schluessel],
                    KENNZAHLEN, MANAGEMENT)


class TestAuswahl:
    def test_jede_gerissene_depotregel_ergibt_einen_hinweis(self, liste):
        assert {h.schluessel for h in liste} == set(FELD_JE_REGEL)

    def test_eine_erfuellte_regel_ergibt_keinen(self):
        assert hinweise([regel("klumpen", bestanden=True, wert=5.0, grenze=10.0)],
                        KENNZAHLEN, MANAGEMENT) == []

    def test_eine_nicht_pruefbare_regel_ergibt_keinen(self):
        """Ohne gepflegtes Ziel ist die Abweichung unbekannt, nicht null."""
        assert hinweise([regel("ziel", bestanden=None)], KENNZAHLEN, MANAGEMENT) == []

    def test_betriebsregeln_bleiben_draussen(self):
        """Ein fehlgeschlagener Abruf ist ein Befund, aber er sagt nichts
        darueber, wie das Depot steht."""
        betrieb = [regel("abruf"), regel("schnappschuss"), regel("freibetrag"),
                   regel("prognosen"), regel("bestandsquellen")]
        assert hinweise(betrieb, KENNZAHLEN, MANAGEMENT) == []

    def test_der_schaerfste_steht_oben(self, liste):
        schaerfen = [h.schaerfe for h in liste]
        assert schaerfen == sorted(schaerfen, reverse=True)


class TestInhalt:
    def test_jeder_hinweis_hat_alle_vier_teile(self, liste):
        for h in liste:
            assert h.titel and h.lage and h.bedeutung and h.frage, h.schluessel

    def test_jede_frage_ist_eine_frage(self, liste):
        """Das ist der Unterschied zwischen einem Hinweis und einer Empfehlung."""
        for h in liste:
            assert h.frage.rstrip().endswith("?"), h.schluessel

    def test_kein_hinweis_weist_an(self, liste):
        """Eine Empfehlung setzt Ziele voraus, die dieses Programm nicht kennt:
        Anlagehorizont, uebriges Vermoegen, Risikotragfaehigkeit."""
        anweisung = re.compile(
            r"\b(kaufen|verkaufen|reduzieren|aufstocken|umschichten|abstossen|"
            r"solltest|sollten Sie|empfehle|ratsam)\b", re.IGNORECASE)
        for h in liste:
            text = " ".join((h.titel, h.lage, h.bedeutung, h.frage))
            assert not anweisung.search(text), f"{h.schluessel}: {text}"

    def test_jeder_hinweis_nennt_seine_konvention(self, liste):
        """Ohne die Schwelle waere er eine Behauptung darueber, was viel ist."""
        for h in liste:
            assert "Konvention" in h.lage or "Gerechnet" in h.lage, h.schluessel

    def test_prozentwerte_stehen_deutsch_und_richtig(self, liste):
        """Die Grenzen des Regelwerks liegen schon in Prozentpunkten vor -
        einmal zuviel mal hundert ergab "keine Firma ab 1000 %"."""
        klumpen = next(h for h in liste if h.schluessel == "klumpen")
        assert "10 %" in klumpen.lage
        assert "22,9 %" in klumpen.titel

    def test_jeder_hinweis_gehoert_zu_einem_feld_des_profils(self, liste):
        erlaubt = {"konzentration", "schwankung", "gleichlauf", "substanz", "einseitigkeit"}
        assert {h.feld for h in liste} <= erlaubt


class TestRechnungen:
    def test_der_klumpen_nennt_die_wirkung_eines_rueckgangs(self, liste):
        h = next(h for h in liste if h.schluessel == "klumpen")
        assert "11,4 %" in h.bedeutung

    def test_das_land_nennt_die_wirkung_eines_waehrungsverlusts(self, liste):
        h = next(h for h in liste if h.schluessel == "spitze_land")
        assert "8,5 %" in h.bedeutung

    def test_der_titel_stimmt_auch_bei_einem_plural(self):
        """"Vereinigte Staaten traegt" - deshalb "Auf X entfallen"."""
        h = next(h for h in liste_fuer("spitze_land") if h.schluessel == "spitze_land")
        assert h.titel.startswith("Auf Vereinigte Staaten entfallen")

    def test_das_beta_nennt_die_wirkung_eines_marktrueckgangs(self, liste):
        h = next(h for h in liste if h.schluessel == "beta")
        assert "17,4 %" in h.bedeutung

    def test_die_kasse_zaehlt_nur_die_knappen_firmen(self, liste):
        h = next(h for h in liste if h.schluessel == "reichweite")
        assert "2 Firmen" in h.titel
        assert "Rigetti" in h.lage and "IBM" not in h.lage

    def test_ohne_szenario_bleibt_der_klumpen_ohne_zahl_aber_nicht_ohne_satz(self):
        ohne = hinweise([regel("klumpen", wert=22.9, grenze=10.0)],
                        KENNZAHLEN, {**MANAGEMENT, "szenarien": []})
        assert ohne[0].bedeutung


def test_die_json_fassung_traegt_alles(liste):
    daten = als_json(liste)
    assert len(daten) == len(liste)
    for eintrag in daten:
        assert set(eintrag) == {"schluessel", "feld", "titel", "lage",
                                "bedeutung", "frage", "schaerfe"}
