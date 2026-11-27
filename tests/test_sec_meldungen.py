"""Pflichtmeldungen der SEC als Nachrichtenquelle.

Geprueft wird gegen gespeicherte Antworten: die Einreichungsliste von IBM und
eine echte 8-K-Einreichung. Kein Test klopft bei der SEC an - eine Antwort,
die sich morgen aendert, ist keine Pruefgrundlage.
"""

from __future__ import annotations

import json
from datetime import date
from pathlib import Path

import pytest

from portfolio_agent.abruf.quelle import Nachrichtenauftrag, Nachrichtenquelle
from portfolio_agent.nachrichten.sec_meldungen import (
    SecMeldungsquelle, einreichungen, schlagzeile, text_aus_dokument)

DATEN = Path(__file__).parent / "daten"
IBM_CIK = 51143


@pytest.fixture
def liste() -> dict:
    return json.loads((DATEN / "edgar_einreichungen_ibm.json").read_text())


@pytest.fixture
def dokument() -> str:
    return (DATEN / "edgar_8k_ibm.htm").read_text()


class TestEinreichungen:
    def test_nur_ereignismeldungen(self, liste):
        """Ein 10-Q ist ein Abschluss, keine Ereignismeldung.

        Die Abschluesse holt ein eigener Schritt und legt sie als Zahlen ab.
        Sie hier noch einmal als Nachricht zu fuehren, hiesse dieselbe Sache
        zweimal zu haben, in zwei Formen, die auseinanderlaufen koennen.
        """
        gefunden = einreichungen(liste, IBM_CIK)
        assert {e.formular for e in gefunden} == {"8-K"}

    def test_die_adresse_zeigt_auf_das_dokument(self, liste):
        erste = einreichungen(liste, IBM_CIK)[0]
        assert erste.dokument_adresse.startswith(
            f"https://www.sec.gov/Archives/edgar/data/{IBM_CIK}/")
        assert erste.dokument_adresse.endswith(".htm")
        assert "-" not in erste.dokument_adresse.rsplit("/", 2)[1]

    def test_die_punkte_kommen_mit(self, liste):
        """Sie sind die Einordnung, die niemand raten muss."""
        punkte = {e.punkte for e in einreichungen(liste, IBM_CIK)}
        assert "1.01,2.03,9.01" in punkte

    def test_der_zeitpunkt_ist_die_annahme_nicht_der_tag(self, liste):
        """Ein 8-K um 16:05 Uhr ist die Meldung nach Boersenschluss.

        Der Tag allein beginnt um Mitternacht und wuerde die Reihenfolge im
        Briefing verwuerfeln.
        """
        erste = einreichungen(liste, IBM_CIK)[0]
        assert erste.eingereicht_am.tzinfo is not None
        assert (erste.eingereicht_am.hour, erste.eingereicht_am.minute) != (0, 0)

    def test_was_vor_dem_stichtag_liegt_bleibt_draussen(self, liste):
        alle = einreichungen(liste, IBM_CIK)
        juengste = max(e.eingereicht_am.date() for e in alle)
        assert einreichungen(liste, IBM_CIK, seit=juengste)
        assert not einreichungen(liste, IBM_CIK, seit=date(2099, 1, 1))

    def test_die_hoechstzahl_wird_eingehalten(self, liste):
        assert len(einreichungen(liste, IBM_CIK, hoechstzahl=2)) == 2

    def test_eine_leere_antwort_ergibt_nichts(self):
        assert einreichungen({}, IBM_CIK) == []


class TestText:
    def test_das_deckblatt_faellt_weg(self, dokument):
        """Anschrift, Boersenplatz und Ankreuzkaestchen stehen bei jeder
        Einreichung gleich und sagen ueber diese eine nichts."""
        text = text_aus_dokument(dokument)
        assert text.startswith("Item 1.01")
        assert "Washington, D.C. 20549" not in text[:200]

    def test_der_versteckte_xbrl_kopf_faellt_weg(self, dokument):
        """Sonst beginnt jede Meldung mit "exch:XNYS us-gaap:CommonStockMember"."""
        text = text_aus_dokument(dokument)
        assert "us-gaap:" not in text
        assert "exch:XNYS" not in text

    def test_der_inhalt_bleibt_stehen(self, dokument):
        text = text_aus_dokument(dokument)
        assert "Three-Year Credit Agreement" in text
        assert len(text) > 500

    def test_ohne_erkennbare_stelle_kommt_alles_zurueck(self):
        """Lieber zuviel als nichts - und was zuviel ist, sieht man ihm an."""
        assert text_aus_dokument("<p>Eine Meldung ohne Deckblatt.</p>") == \
            "Eine Meldung ohne Deckblatt."

    def test_nichts_bleibt_nichts(self):
        assert text_aus_dokument(None) is None
        assert text_aus_dokument("") is None


class TestSchlagzeile:
    def test_punkt_und_erster_satz_ergeben_die_zeile(self, liste, dokument):
        """Die Einreichung traegt zwei tragende Punkte - beide stehen davor."""
        eintrag = next(e for e in einreichungen(liste, IBM_CIK) if e.punkte.startswith("1.01"))
        zeile = schlagzeile(eintrag, text_aus_dokument(dokument))
        assert zeile.startswith("Wesentliche Vertragsvereinbarung, Neue finanzielle Verpflichtung: ")
        assert "extended the maturity" in zeile

    def test_die_englische_gattungsueberschrift_faellt_weg(self, liste, dokument):
        """"Entry into a Material Definitive Agreement." steht schon uebersetzt davor.

        Zweimal dieselbe Auskunft in einer Zeile waere keine Schlagzeile,
        sondern eine Wiederholung.
        """
        eintrag = next(e for e in einreichungen(liste, IBM_CIK) if e.punkte.startswith("1.01"))
        zeile = schlagzeile(eintrag, text_aus_dokument(dokument))
        assert "Entry into a Material Definitive Agreement" not in zeile
        assert "On June 22, 2026" in zeile

    def test_ohne_text_bleibt_der_punkt(self, liste):
        eintrag = einreichungen(liste, IBM_CIK)[0]
        assert schlagzeile(eintrag, None)

    def test_eine_ueberlange_zeile_wird_gekuerzt(self, liste, dokument):
        eintrag = next(e for e in einreichungen(liste, IBM_CIK) if e.punkte.startswith("1.01"))
        assert len(schlagzeile(eintrag, text_aus_dokument(dokument))) <= 200


class GespielteEdgarQuelle:
    """Antwortet aus den gespeicherten Dateien und schreibt mit."""

    def __init__(self, liste: dict, dokument: str) -> None:
        self._liste = liste
        self._dokument = dokument
        self.probleme: list[str] = []
        self.gefragte_ciks: list[int] = []
        self.geholte_adressen: list[str] = []

    def einreichungsliste(self, cik: int) -> dict:
        self.gefragte_ciks.append(cik)
        return self._liste

    def dokument(self, adresse: str) -> str:
        self.geholte_adressen.append(adresse)
        return self._dokument


class TestQuelle:
    def test_die_quelle_erfuellt_die_schnittstelle(self, liste, dokument):
        quelle = SecMeldungsquelle("Wer Auch Immer wer@example.com", {},
                                   quelle=GespielteEdgarQuelle(liste, dokument))
        assert isinstance(quelle, Nachrichtenquelle)

    def test_meldungen_tragen_ihren_volltext(self, liste, dokument):
        quelle = SecMeldungsquelle("x x@example.com", {"ibm": IBM_CIK},
                                   quelle=GespielteEdgarQuelle(liste, dokument))
        meldungen = quelle.nachrichten_zu(
            [Nachrichtenauftrag(isin="US4592001014", name="IBM", firmen_id="ibm")])
        assert meldungen
        assert all(m.volltext for m in meldungen)
        assert all(m.quelle == "sec_edgar" for m in meldungen)
        assert all(m.anbieter == "SEC EDGAR" for m in meldungen)

    def test_die_kennung_haengt_an_der_einreichung(self, liste, dokument):
        """Dieselbe Einreichung beim naechsten Lauf ist dieselbe Zeile."""
        quelle = SecMeldungsquelle("x x@example.com", {"ibm": IBM_CIK},
                                   quelle=GespielteEdgarQuelle(liste, dokument))
        auftrag = [Nachrichtenauftrag(isin="US4592001014", name="IBM", firmen_id="ibm")]
        erste = {m.nachricht_id for m in quelle.nachrichten_zu(auftrag)}
        zweite = {m.nachricht_id for m in quelle.nachrichten_zu(auftrag)}
        assert erste == zweite

    def test_ohne_cik_wird_nichts_geraten(self, liste, dokument):
        """Eine falsche CIK fuehrte die Meldungen einer fremden Firma unter
        der eigenen - und niemandem muesste das auffallen."""
        gespielt = GespielteEdgarQuelle(liste, dokument)
        quelle = SecMeldungsquelle("x x@example.com", {"ibm": IBM_CIK}, quelle=gespielt)
        meldungen = quelle.nachrichten_zu([
            Nachrichtenauftrag(isin="FR0000000000", name="Drone Volt", firmen_id="drone_volt")])
        assert meldungen == []
        assert gespielt.gefragte_ciks == []

    def test_der_kontakt_muss_erreichbar_sein(self):
        """Die SEC verlangt eine Adresse im Kopf, und erfunden wird keine."""
        with pytest.raises(ValueError):
            SecMeldungsquelle("Niemand", {"ibm": IBM_CIK})
