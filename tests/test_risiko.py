"""Das Risikoprofil - fünf Felder, jedes mit seiner Skala.

Geprueft wird vor allem das, was ein Profil unehrlich machen wuerde: eine
fehlende Zahl, die als "ruhig" durchgeht, eine Gesamtnote, die ein nicht
messbares Feld mitzaehlt, und eine Einseitigkeit, die sich durch Streuung an
anderer Stelle kleinrechnen laesst.

Ohne Datenbank, ohne Netz.
"""

from __future__ import annotations

import pytest

from portfolio_agent.management.risiko import (
    SKALEN, STUFEN, Skala, als_json, risikoprofil)


def lage(**abweichungen):
    """Eine vollstaendige Managementlage, per Argument veraenderbar."""
    grund = {
        "vorhanden": True,
        "volatilitaet": {"depot": 0.373, "gewichteter_schnitt": 0.577,
                         "diversifikationsquote": 1.55, "abdeckung": 1.0, "wochen": 52},
        "beta": {"wert": 1.74, "abdeckung": 0.79},
        "verlustschreiber": {"gewicht": 0.51, "abdeckung": 1.0},
        "korrelationen": {"mittel": 0.22, "hoechste": [], "paare": 10},
        "groesstes_thema": {"name": "Satelliten", "gewicht": 0.413},
        "themen_gepflegt": True,
        "firmen": [], "reichweiten": [],
    }
    grund.update(abweichungen)
    return grund


KENNZAHLEN = {
    "effektive_anzahl": 12.0,
    "groesste_firma": {"name": "ViaSat", "gewicht": 0.229},
    "spitzen": {"land": {"name": "Vereinigte Staaten", "gewicht": 0.846},
                "sektor": {"name": "Telekommunikation", "gewicht": 0.287}},
}


class TestSkala:
    def test_die_enden_ergeben_null_und_hundert(self):
        s = Skala("Beispiel", ruhig=25, scharf=4)
        assert s.punkte(25) == 0.0
        assert s.punkte(4) == 100.0

    def test_ausserhalb_wird_gekappt(self):
        """Sonst ergaebe eine sehr breite Streuung negative Punkte, und eine
        sehr enge mehr als hundert - beides ist keine Auskunft."""
        s = Skala("Beispiel", ruhig=25, scharf=4)
        assert s.punkte(40) == 0.0
        assert s.punkte(1) == 100.0

    def test_die_mitte_liegt_in_der_mitte(self):
        s = Skala("Beispiel", ruhig=0.0, scharf=1.0)
        assert s.punkte(0.5) == 50.0

    def test_ohne_wert_gibt_es_keine_punkte(self):
        """Nicht null Punkte - keine. Das ist der Unterschied zwischen ruhig
        und unbekannt."""
        assert Skala("Beispiel", ruhig=0, scharf=1).punkte(None) is None

    def test_jede_skala_nennt_ihre_enden_im_klartext(self):
        for schluessel, skala in SKALEN.items():
            assert " bis " in skala.spanne_text(), schluessel


class TestProfil:
    def test_fuenf_felder_und_eine_gesamtnote(self):
        profil = risikoprofil(KENNZAHLEN, lage())
        assert len(profil.felder) == 5
        assert profil.gemessene_felder == 5
        assert 0 <= profil.punkte <= 100

    def test_die_gesamtnote_ist_der_schnitt_der_felder(self):
        """Gleich gewichtet - alles andere waere eine Behauptung ueber Risiko,
        die niemand belegen kann."""
        profil = risikoprofil(KENNZAHLEN, lage())
        einzeln = [f.punkte for f in profil.felder if f.punkte is not None]
        assert profil.punkte == round(sum(einzeln) / len(einzeln))

    def test_ein_feld_ohne_zahlen_faellt_aus_der_note_heraus(self):
        """Und wird nicht als ruhig gezaehlt."""
        ohne = risikoprofil(KENNZAHLEN, {"vorhanden": False})
        assert ohne.gemessene_felder < 5
        assert "Schwankung" in ohne.nicht_messbar
        assert ohne.punkte is not None  # was messbar war, zaehlt weiter

    def test_ganz_ohne_zahlen_gibt_es_keine_note(self):
        leer = risikoprofil({}, {})
        assert leer.punkte is None
        assert leer.stufe is None

    def test_jede_messung_nennt_ihre_herkunft(self):
        """Eine Punktzahl ohne Quelle laesst sich nicht widersprechen."""
        profil = risikoprofil(KENNZAHLEN, lage())
        for feld in profil.felder:
            for messung in feld.messungen:
                if messung.messbar:
                    assert messung.herkunft

    def test_hohe_werte_ergeben_hohe_punktzahl(self):
        """Die Richtung muss stimmen, sonst ist alles andere egal."""
        ruhig = risikoprofil(
            {"effektive_anzahl": 30.0, "groesste_firma": {"name": "x", "gewicht": 0.04},
             "spitzen": {"land": {"name": "x", "gewicht": 0.15}}},
            lage(volatilitaet={"depot": 0.08, "diversifikationsquote": 2.0, "abdeckung": 1.0},
                 beta={"wert": 0.5, "abdeckung": 1.0},
                 verlustschreiber={"gewicht": 0.0, "abdeckung": 1.0},
                 korrelationen={"mittel": 0.0}, groesstes_thema=None))
        scharf = risikoprofil(
            {"effektive_anzahl": 3.0, "groesste_firma": {"name": "x", "gewicht": 0.5},
             "spitzen": {"land": {"name": "x", "gewicht": 0.95}}},
            lage(volatilitaet={"depot": 0.8, "diversifikationsquote": 1.0, "abdeckung": 1.0},
                 beta={"wert": 2.5, "abdeckung": 1.0},
                 verlustschreiber={"gewicht": 0.9, "abdeckung": 1.0},
                 korrelationen={"mittel": 0.9}, groesstes_thema=None))
        assert ruhig.punkte == 0
        assert scharf.punkte == 100

    @pytest.mark.parametrize("punkte, erwartet", [(0, "niedrig"), (24, "niedrig"),
                                                  (25, "mittel"), (49, "mittel"),
                                                  (50, "erhöht"), (74, "erhöht"),
                                                  (75, "hoch"), (100, "hoch")])
    def test_die_stufen_greifen_an_ihren_grenzen(self, punkte, erwartet):
        """Die Stufen sind Konventionen und muessen wenigstens luekenlos sein."""
        stufe = next(wort for grenze, wort in STUFEN if punkte < grenze)
        assert stufe == erwartet


class TestEinseitigkeit:
    def test_die_groesste_gruppe_zaehlt_egal_nach_welcher_einteilung(self):
        """Eine Wette auf ein Land wird nicht dadurch kleiner, dass die
        Branchen gestreut sind. Deshalb der hoechste Wert, nicht das Mittel."""
        profil = risikoprofil(KENNZAHLEN, lage())
        feld = next(f for f in profil.felder if f.schluessel == "einseitigkeit")
        assert feld.messungen[0].wert == pytest.approx(0.846)
        assert "Vereinigte Staaten" in feld.messungen[0].herkunft

    def test_ein_thema_kann_die_spitze_sein(self):
        kennzahlen = {"spitzen": {"land": {"name": "Deutschland", "gewicht": 0.3}}}
        profil = risikoprofil(kennzahlen,
                              lage(groesstes_thema={"name": "Quantum", "gewicht": 0.62}))
        feld = next(f for f in profil.felder if f.schluessel == "einseitigkeit")
        assert feld.messungen[0].wert == pytest.approx(0.62)
        assert "Quantum" in feld.messungen[0].herkunft

    def test_ohne_gruppen_bleibt_das_feld_leer(self):
        profil = risikoprofil({}, lage(groesstes_thema=None))
        feld = next(f for f in profil.felder if f.schluessel == "einseitigkeit")
        assert not feld.messbar


class TestAbdeckung:
    def test_luecken_in_den_daten_stehen_als_hinweis_dabei(self):
        profil = risikoprofil(
            KENNZAHLEN,
            lage(volatilitaet={"depot": 0.3, "diversifikationsquote": 1.5, "abdeckung": 0.6}))
        assert any("60 %" in h for h in profil.hinweise)

    def test_ohne_themen_sagt_das_profil_was_ihm_fehlt(self):
        profil = risikoprofil(KENNZAHLEN, lage(themen_gepflegt=False))
        assert any("Themen" in h for h in profil.hinweise)


class TestAusgabe:
    def test_die_json_fassung_traegt_skala_und_herkunft(self):
        """Sonst steht auf der Seite eine Zahl ohne alles, was sie belegt."""
        daten = als_json(risikoprofil(KENNZAHLEN, lage()))
        for feld in daten["felder"]:
            for messung in feld["messungen"]:
                assert "skala" in messung and " bis " in messung["skala"]
                assert "wert_text" in messung

    def test_ohne_zahlen_bleibt_die_json_fassung_ehrlich(self):
        daten = als_json(risikoprofil({}, {}))
        assert daten["punkte"] is None
        assert daten["gemessene_felder"] == 0
        assert len(daten["nicht_messbar"]) == 5
