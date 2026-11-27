"""Was eine neue Position mit der Aufstellung macht.

Geprueft wird vor allem, was eine Simulation unehrlich machen wuerde: ein
Fonds, der als ein Posten durchgeht und dadurch die Streuung kaputtrechnet,
eine Zahl, die sich nicht aendern konnte und trotzdem wie ein Ergebnis
aussieht, und eine Firma, die zweimal gezaehlt wird, weil sie schon im Depot
liegt.

Ohne Datenbank, ohne Netz.
"""

from __future__ import annotations

import pytest

from portfolio_agent.management.simulation import (
    FELDLAGE, NeuePosition, Posten, als_json, simuliere, spielraum, zugang)


def depot() -> list[Posten]:
    """Ein kleines Depot mit allem, was die Rechnung braucht."""
    return [
        Posten("viasat", "ViaSat", 40_000, "Telekommunikation", "Vereinigte Staaten",
               "Satelliten", beta=1.2, verlust=True),
        Posten("ibm", "IBM", 30_000, "IT", "Vereinigte Staaten", "IT-Dienste",
               beta=0.7, verlust=False),
        Posten("sap", "SAP", 30_000, "IT", "Deutschland", None, beta=1.0, verlust=False),
    ]


#: Fuenf Laender, vier Sektoren, zwanzig gleich grosse Firmen: ein Depot, in
#: dem die Depotregeln erfuellt sind. Das kleine oben reisst sie alle, und
#: gegen ein Depot, in dem nichts mehr zu reissen ist, laesst sich kein
#: Spielraum messen.
def breites_depot() -> list[Posten]:
    laender = ("Vereinigte Staaten", "Deutschland", "Japan", "Frankreich", "Kanada")
    sektoren = ("IT", "Industrie", "Gesundheit", "Energie")
    return [
        Posten(f"f{i}", f"Firma {i}", 5_000, sektoren[i % 4], laender[i % 5],
               thema=None, beta=1.0, verlust=False)
        for i in range(20)
    ]


def wert(vergleich, name):
    return next(w for w in vergleich.werte if w.name == name)


class TestGrundrechnung:
    def test_der_depotwert_waechst_um_den_betrag(self):
        v = simuliere(depot(), NeuePosition("Neu", 50_000))
        assert wert(v, "Depotwert").vorher == 100_000
        assert wert(v, "Depotwert").nachher == 150_000

    def test_eine_neue_firma_verbreitert_die_streuung(self):
        v = simuliere(depot(), NeuePosition("Nestlé", 50_000, land="Schweiz"))
        streuung = wert(v, "Effektive Anzahl")
        assert streuung.nachher > streuung.vorher

    def test_ein_nachkauf_verengt_sie(self):
        """Dieselbe Firma nochmal ist keine neue Position, sondern mehr Gewicht."""
        v = simuliere(depot(), NeuePosition("ViaSat", 50_000, schluessel="viasat",
                                            land="Vereinigte Staaten"))
        assert wert(v, "Firmen").nachher == 3
        assert wert(v, "Effektive Anzahl").nachher < wert(v, "Effektive Anzahl").vorher
        assert wert(v, "Größte Position").nachher > wert(v, "Größte Position").vorher

    def test_ein_anderes_land_verduennt_die_laenderspitze(self):
        """70 von 100 Tausend liegen in den USA; 25 Tausend Schweiz machen
        daraus 70 von 125."""
        v = simuliere(depot(), NeuePosition("Nestlé", 25_000, land="Schweiz"))
        land = wert(v, "Größtes Land")
        assert land.bemerkung_vorher == "Vereinigte Staaten"
        assert land.bemerkung_nachher == "Vereinigte Staaten"
        assert land.vorher == pytest.approx(0.70)
        assert land.nachher == pytest.approx(0.56)

    def test_dasselbe_land_verstaerkt_sie(self):
        v = simuliere(depot(), NeuePosition("Apple", 100_000, land="Vereinigte Staaten"))
        assert wert(v, "Größtes Land").abstand > 0

    def test_ein_neues_land_kann_die_spitze_uebernehmen(self):
        v = simuliere(depot(), NeuePosition("Nestlé", 500_000, land="Schweiz"))
        assert wert(v, "Größtes Land").bemerkung_nachher == "Schweiz"


class TestFonds:
    def test_ein_bekannter_fonds_wird_durchgeschaut(self):
        fonds = NeuePosition(
            "Welt-ETF", 100_000, art="fonds",
            bestandteile=(
                Posten("apple", "Apple", 0.5, land="Vereinigte Staaten", sektor="IT"),
                Posten("nestle", "Nestlé", 0.3, land="Schweiz", sektor="Basiskonsum"),
                Posten("sap", "SAP", 0.2, land="Deutschland", sektor="IT"),
            ))
        v = simuliere(depot(), fonds)
        # SAP liegt schon im Depot und wird zusammengelegt, nicht doppelt gezählt.
        assert wert(v, "Firmen").nachher == 5
        assert any("durchgeschaut" in h for h in v.hinweise)

    def test_die_anteile_werden_auf_ihre_summe_normiert(self):
        """Ein unvollstaendiger Fondsbestand darf kein Geld verschwinden lassen."""
        halb = NeuePosition("Teil-ETF", 100_000, art="fonds", bestandteile=(
            Posten("a", "A", 0.3), Posten("b", "B", 0.2)))
        assert sum(p.wert_eur for p in zugang(halb)) == pytest.approx(100_000)

    def test_ein_unbekannter_fonds_zaehlt_als_ein_posten_und_sagt_es(self):
        v = simuliere(depot(), NeuePosition("Unbekannter ETF", 100_000, art="fonds"))
        assert wert(v, "Firmen").nachher == 4
        assert any("kein Bestand bekannt" in h for h in v.hinweise)

    def test_der_zugang_ist_nachvollziehbar(self):
        fonds = NeuePosition("Welt-ETF", 100_000, art="fonds", bestandteile=(
            Posten("apple", "Apple", 0.6, land="Vereinigte Staaten"),
            Posten("nestle", "Nestlé", 0.4, land="Schweiz")))
        daten = als_json(simuliere(depot(), fonds))
        assert [z["name"] for z in daten["zugang"]] == ["Apple", "Nestlé"]
        assert daten["zugang"][0]["betrag_eur"] == 60_000


class TestEhrlichkeit:
    def test_was_sich_nicht_rechnen_liess_steht_dabei(self):
        """Eine Zahl, die sich nicht aendern konnte, sieht sonst aus wie eine,
        bei der nichts geschah."""
        v = simuliere(depot(), NeuePosition("Neu", 10_000))
        assert any("Kursreihe" in h for h in v.hinweise)
        assert FELDLAGE["gleichlauf"] == "uebernommen"
        assert FELDLAGE["konzentration"] == "gerechnet"

    def test_ohne_beta_sagt_die_simulation_es(self):
        v = simuliere(depot(), NeuePosition("Neu", 10_000))
        assert any("Beta" in h for h in v.hinweise)

    def test_ohne_land_sagt_die_simulation_es(self):
        v = simuliere(depot(), NeuePosition("Neu", 10_000))
        assert any("Ohne Land" in h for h in v.hinweise)

    def test_unbekannte_gewinnlage_senkt_den_anteil_nur_rechnerisch(self):
        """Das Depot wird groesser, die Verlustschreiber bleiben dieselben."""
        v = simuliere(depot(), NeuePosition("Neu", 100_000))
        verlust = wert(v, "Firmen mit Jahresverlust")
        assert verlust.vorher == pytest.approx(0.4)
        assert verlust.nachher == pytest.approx(0.2)
        assert any("nicht bekannt" in h for h in v.hinweise)

    def test_ohne_depot_gibt_es_keinen_vergleich(self):
        v = simuliere([], NeuePosition("Neu", 1000))
        assert v.werte == []
        assert v.hinweise


class TestProfil:
    def test_beide_profile_kommen_mit(self):
        daten = als_json(simuliere(depot(), NeuePosition("Nestlé", 50_000, land="Schweiz",
                                                        beta=0.6, verlust=False)))
        assert daten["profil_vorher"]["punkte"] is not None
        assert daten["profil_nachher"]["punkte"] is not None

    def test_eine_breitere_aufstellung_senkt_die_punktzahl(self):
        breiter = NeuePosition("Nestlé", 300_000, land="Schweiz", sektor="Basiskonsum",
                               thema="Basiskonsum", beta=0.6, verlust=False)
        v = simuliere(depot(), breiter)
        assert v.profil_nachher["punkte"] < v.profil_vorher["punkte"]

    def test_ein_nachkauf_der_groessten_position_hebt_sie(self):
        v = simuliere(depot(), NeuePosition("ViaSat", 200_000, schluessel="viasat",
                                            land="Vereinigte Staaten",
                                            sektor="Telekommunikation",
                                            thema="Satelliten", beta=1.2, verlust=True))
        assert v.profil_nachher["punkte"] >= v.profil_vorher["punkte"]

    def test_die_felder_stehen_in_beiden_profilen_gleich(self):
        """Sonst laesst sich vorher und nachher nicht nebeneinanderlegen."""
        v = simuliere(depot(), NeuePosition("Neu", 10_000))
        assert ([f["schluessel"] for f in v.profil_vorher["felder"]]
                == [f["schluessel"] for f in v.profil_nachher["felder"]])


class TestBezugspunkt:
    """Der Betrag allein sagt nichts. Diese drei Zahlen ordnen ihn ein."""

    def test_das_gewicht_bezieht_sich_auf_das_gewachsene_depot(self):
        """50 zu 100 sind ein Drittel danach, nicht die Hälfte."""
        v = simuliere(depot(), NeuePosition("Nestlé", 50_000, land="Schweiz"))
        assert v.gewicht_danach == pytest.approx(1 / 3)

    def test_ein_nachkauf_fliesst_ganz_in_bekanntes(self):
        v = simuliere(depot(), NeuePosition("ViaSat", 10_000, schluessel="viasat"))
        assert v.ueberschneidung == pytest.approx(1.0)

    def test_eine_neue_firma_ueberschneidet_sich_nicht(self):
        v = simuliere(depot(), NeuePosition("Nestlé", 10_000, land="Schweiz"))
        assert v.ueberschneidung == 0.0

    def test_ein_fonds_zeigt_seinen_bekannten_teil(self):
        """Die Hälfte des Fonds ist IBM, die schon im Depot liegt - genau das
        ist bei einem ETF die Auskunft, die man nicht selbst ausrechnen will."""
        fonds = NeuePosition("Welt-ETF", 20_000, art="fonds", bestandteile=(
            Posten("ibm", "IBM", 0.5, land="Vereinigte Staaten"),
            Posten("nestle", "Nestlé", 0.5, land="Schweiz")))
        v = simuliere(depot(), fonds)
        assert v.ueberschneidung == pytest.approx(0.5)

    def test_die_annahme_frisches_geld_steht_dabei(self):
        """Wer umschichten will, liest dieselben Zahlen anders."""
        v = simuliere(depot(), NeuePosition("Nestlé", 10_000, land="Schweiz"))
        assert any("frischem Geld" in h for h in v.hinweise)


class TestRegelwirkung:
    def test_ein_klumpen_reisst_die_klumpenregel(self):
        """Im breiten Depot haelt keine Firma 10 %. Eine Position von einem
        Drittel tut es."""
        v = simuliere(breites_depot(), NeuePosition("Nestlé", 50_000,
                                                    land="Schweiz", sektor="Basiskonsum"))
        assert any("Keine Firma" in n for n in v.regeln_neu_gerissen)

    def test_ein_kleiner_kauf_verschiebt_nichts(self):
        v = simuliere(breites_depot(), NeuePosition("Nestlé", 500, land="Schweiz",
                                                    sektor="Basiskonsum"))
        assert v.regeln_neu_gerissen == []

    def test_gerissen_und_geheilt_schliessen_sich_aus(self):
        v = simuliere(depot(), NeuePosition("Nestlé", 60_000, land="Schweiz"))
        assert not set(v.regeln_neu_gerissen) & set(v.regeln_geheilt)
        assert not set(v.regeln_neu_gerissen) & set(v.regeln_weiter_gerissen)

    def test_uebernommene_regeln_werden_nicht_gemeldet(self):
        """Kassenreichweite und Gleichlauf rechnet die Simulation nicht nach.
        Sie als "bleibt gerissen" zu melden waere eine Aussage ueber etwas,
        das hier niemand geprueft hat."""
        management = {
            "vorhanden": True,
            "korrelationen": {"hoechste": [{"a": "IBM", "b": "SAP", "r": 0.95}]},
            "reichweiten": [("ViaSat", 3.0)],
        }
        v = simuliere(depot(), NeuePosition("Nestlé", 10_000, land="Schweiz"),
                      management)
        alle = v.regeln_neu_gerissen + v.regeln_geheilt + v.regeln_weiter_gerissen
        assert not any("Gleichlauf" in n or "Kassen" in n for n in alle)

    def test_die_laenderspitze_heilt_durch_ein_anderes_land(self):
        """70 % USA sind unter der Schwelle von 60 % nicht zu halten; genug
        Schweiz drueckt sie darunter."""
        v = simuliere(depot(), NeuePosition("Nestlé", 60_000, land="Schweiz"))
        assert any("Land" in n for n in v.regeln_geheilt)


class TestSpielraum:
    def test_er_nennt_den_betrag_ab_dem_es_kippt(self):
        v = simuliere(breites_depot(), NeuePosition("Nestlé", 1_000, land="Schweiz",
                                                    sektor="Basiskonsum"))
        klumpen = [e for e in v.spielraum if e["schluessel"] == "klumpen"]
        assert klumpen, "die Klumpenregel muss irgendwann kippen"
        assert klumpen[0]["ab_betrag_eur"] > 1_000

    def test_der_genannte_betrag_kippt_die_regel_wirklich(self):
        """Sonst waere die Zahl eine Behauptung ueber die eigene Rechnung."""
        v = simuliere(breites_depot(), NeuePosition("Nestlé", 1_000, land="Schweiz",
                                                    sektor="Basiskonsum"))
        assert v.spielraum
        for eintrag in v.spielraum:
            probe = simuliere(breites_depot(), NeuePosition(
                "Nestlé", eintrag["ab_betrag_eur"], land="Schweiz",
                sektor="Basiskonsum"))
            assert eintrag["regel"] in probe.regeln_neu_gerissen, eintrag

    def test_schon_gerissene_regeln_stehen_nicht_darin(self):
        """Fuer sie ist die Frage nicht "ab wann", sondern "wieviel schlimmer"."""
        eng = [Posten("viasat", "ViaSat", 100_000, "IT", "Vereinigte Staaten",
                      beta=1.2, verlust=False)]
        v = simuliere(eng, NeuePosition("Nestlé", 1_000, land="Schweiz"))
        assert not any(e["schluessel"] == "klumpen" for e in v.spielraum)

    def test_die_betraege_steigen(self):
        v = simuliere(breites_depot(), NeuePosition("Nestlé", 1_000, land="Schweiz",
                                                    sektor="Basiskonsum"))
        betraege = [e["ab_betrag_eur"] for e in v.spielraum]
        assert betraege == sorted(betraege)

    def test_ohne_depotwert_gibt_es_keinen_spielraum(self):
        assert spielraum([], NeuePosition("Nestlé", 1_000)) == []
