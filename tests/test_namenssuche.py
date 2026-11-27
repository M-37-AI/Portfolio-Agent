"""Die Namenssuche entscheidet oder schweigt - geprueft an echten Faellen.

Jeder Fall hier stammt aus einem Lauf gegen die Suche des Brokers mit den
Namen aus den Bestandsdateien der beiden Fonds im Depot. Erfundene Beispiele
haetten die interessanten Faelle nicht hergegeben: dass "TAKE" auch Takeda
findet, dass Broadcom zweimal Broadcom heisst, dass die Bestandsdatei bei 34
Zeichen abschneidet.
"""

from __future__ import annotations

import pytest

from portfolio_agent.zuordnung.namenssuche import (
    HOECHSTZAHL_ANFRAGEN,
    Kandidat,
    anfragen,
    gattung,
    laender_passen,
    waehle,
)


def k(name: str, isin: str, *laender: str, sitzland: str | None = None) -> Kandidat:
    return Kandidat(name=name, isin=isin, laender=frozenset(laender),
                    sitzland=sitzland)


# --- Die Anfragen ---------------------------------------------------------

def test_volle_stammform_steht_vorn():
    assert anfragen("COSTCO WHOLESALE CORP")[0] == "COSTCO WHOLESALE"


def test_kurze_namen_werden_gefragt_statt_uebersprungen():
    """"KLA" und "PDD" sind Namen, keine Fragmente.

    Eine Mindestlaenge, die auch fuer die volle Stammform gilt, wuerde genau
    die Firmen ueberspringen, deren Name kurz ist - und das ohne jeden Grund.
    """
    assert anfragen("KLA") == ["KLA"]
    assert anfragen("PDD HOLDINGS ADS") == ["PDD"]


def test_gekuerzt_wird_von_hinten_und_begrenzt():
    frage = anfragen("SPACE EXPLORATION TECHNOLOGIES COR")
    assert frage[0] == "SPACE EXPLORATION TECHNOLOGIES COR"
    assert len(frage) <= HOECHSTZAHL_ANFRAGEN
    # "SPACE" allein faengt nur noch Rauschen und wird nicht mehr gefragt.
    assert "SPACE" not in frage


def test_zu_kurze_kuerzungen_entfallen():
    """Aus "VA TECH WABAG" wird nicht "VA" - zwei Buchstaben treffen alles."""
    assert "VA" not in anfragen("VA TECH WABAG")


# --- Das Land -------------------------------------------------------------

@pytest.mark.parametrize("datei, broker", [
    ("Vereinigte Staaten", "USA"),
    ("Vereinigtes Königreich", "UK"),
    ("Niederlande", "Niederlande"),
])
def test_gleiche_laender_verschieden_geschrieben(datei, broker):
    assert laender_passen(datei, {broker})


def test_widerspruch_im_land_schliesst_aus():
    assert not laender_passen("Japan", {"Schweden"})


def test_fehlende_angabe_ist_kein_widerspruch():
    """Ohne Angabe gibt es kein Argument - weder dafuer noch dagegen."""
    assert laender_passen("Vereinigte Staaten", set())
    assert laender_passen("-", {"Frankreich"})
    assert laender_passen(None, {"Frankreich"})


def test_eine_passende_marke_genuegt():
    """Der Broker markiert ein ADR mit Sitzland und Handelsland zugleich."""
    assert laender_passen("Niederlande", {"Niederlande", "USA"})


# --- Die Gattung ----------------------------------------------------------

@pytest.mark.parametrize("bezeichnung, erwartet", [
    ("ALPHABET CLASS C", "C"),
    ("Alphabet (C)", "C"),
    ("AIRBNB CLASS A", "A"),
    ("Airbnb (A)", "A"),
    ("PDD HOLDINGS ADS", "ADR"),
    ("Pinduoduo (ADR)", "ADR"),
    ("ASML HOLDING ADR REPRESENTING", "ADR"),
    ("Broadcom", None),
    ("AMERICAN WATER WORKS", None),
])
def test_gattung_wird_beidseitig_gleich_gelesen(bezeichnung, erwartet):
    assert gattung(bezeichnung) == erwartet


# --- Die Auswahl ----------------------------------------------------------

def test_der_einfache_fall():
    treffer = waehle("AMERICAN WATER WORKS", "Vereinigte Staaten",
                     [k("American Water Works", "US0304201033", "USA")])
    assert treffer.isin == "US0304201033"
    assert treffer.genau


def test_leere_trefferliste_ergibt_keine_isin():
    treffer = waehle("ADVANCED MICRO DEVICES", "Vereinigte Staaten", [])
    assert not treffer.gefunden
    assert "fand nichts" in treffer.begruendung


def test_rangfolge_der_suche_entscheidet_nicht():
    """Der erste Treffer ist nicht der richtige, nur weil er der erste ist.

    Auf "KLA" antwortet der Broker mit KLA, Klarna, Klaveness. Ohne Pruefung
    haenge die Zuordnung daran, welche Rangfolge eine fremde Suche gerade
    liefert.
    """
    treffer = waehle("KLA", "Vereinigte Staaten", [
        k("Klarna Group", "GB00BMHVL512", "Schweden"),
        k("KLA", "US4824801009", "USA"),
        k("Klaveness", "NO0010833262", "Norwegen"),
    ])
    assert treffer.isin == "US4824801009"


def test_ein_einzelnes_wort_muss_ganz_sein():
    """"CORE" darf nicht auf CoreWeave passen - ein Wort belegt nichts."""
    treffer = waehle("CORE & MAIN INC CLASS A", "Vereinigte Staaten", [
        k("CoreWeave", "US21873S1087", "USA"),
        k("CoreCivic", "US21871N1019", "USA"),
    ])
    assert not treffer.gefunden


def test_mehrere_woerter_duerfen_mitten_im_wort_enden():
    """Der Broker kuerzt "Automatic Data Processing" zu "...Process".

    Drei Woerter am Stueck sind Beleg genug; auf die Wortgrenze zu bestehen
    hiesse hier, eine richtige Zuordnung wegen einer Schreibweise zu verwerfen.
    """
    treffer = waehle("AUTOMATIC DATA PROCESSING INC", "Vereinigte Staaten",
                     [k("Automatic Data Process", "US0530151036", "USA")])
    assert treffer.isin == "US0530151036"
    assert not treffer.genau


def test_gekuerzte_bestandsdatei_findet_trotzdem():
    """iShares schneidet bei 34 Zeichen ab; der Broker schreibt aus."""
    treffer = waehle("KURITA WATER INDUSTRIES", "Japan",
                     [k("Kurita Water", "JP3270000007")])
    assert treffer.isin == "JP3270000007"


def test_die_gattung_trennt_alphabet_a_von_c():
    kandidaten = [
        k("Alphabet (A)", "US02079K3059", "USA"),
        k("Alphabet (C)", "US02079K1079", "USA"),
    ]
    assert waehle("ALPHABET CLASS A", "Vereinigte Staaten", kandidaten).isin \
        == "US02079K3059"
    assert waehle("ALPHABET CLASS C", "Vereinigte Staaten", kandidaten).isin \
        == "US02079K1079"


def test_falsches_land_wirft_den_namensvetter_raus():
    treffer = waehle("ASTRAL", "Indien", [
        k("AstraZeneca", "GB0009895292", "UK"),
        k("Astronics", "US0464331083", "USA"),
    ])
    assert not treffer.gefunden


def test_ohne_sitzland_wird_nicht_geraten_sondern_nachgefragt():
    """Broadcom heisst zweimal Broadcom - Aktie und kanadisches CDR.

    Beide tragen denselben Namen, dasselbe Land und keinen Gattungszusatz.
    Hier auf gut Glueck eine ISIN zu nehmen hiesse, die Kennzahlen einer Firma
    an ein Papier zu haengen, das nur so heisst.
    """
    treffer = waehle("BROADCOM INC", "Vereinigte Staaten", [
        k("Broadcom", "US11135F1012", "USA"),
        k("Broadcom", "CA11134P1009", "USA"),
    ])
    assert not treffer.gefunden
    assert treffer.unentschieden == ("US11135F1012", "CA11134P1009")


def test_das_sitzland_trennt_aktie_vom_hinterlegungsschein():
    """Land der ISIN gleich Sitzland heisst Aktie, ungleich heisst Schein."""
    treffer = waehle("BROADCOM INC", "Vereinigte Staaten", [
        k("Broadcom", "US11135F1012", "USA", sitzland="US"),
        k("Broadcom", "CA11134P1009", "USA", sitzland="US"),
    ])
    assert treffer.isin == "US11135F1012"
    assert "Aktie" in treffer.begruendung


def test_wer_ein_adr_sucht_bekommt_das_adr():
    """Der Zusatz in der Bestandsdatei entscheidet schon vor dem Sitzland."""
    treffer = waehle("ASML HOLDING ADR REPRESENTING", "Niederlande", [
        k("ASML", "NL0010273215", "Niederlande", sitzland="NL"),
        k("ASML (ADR)", "USN070592100", "Niederlande", "USA", sitzland="NL"),
    ])
    assert treffer.isin == "USN070592100"
    assert "Gattung ADR" in treffer.begruendung


def test_ohne_zusatz_kein_hinterlegungsschein():
    """Die Bestandsdatei sagt "GEBERIT AG" und meint die Aktie, nicht das ADR.

    Kein Zusatz auf der einen Seite heisst: kein Zusatz auf der anderen. Ohne
    diese Regel bekaeme eine Schweizer Firma eine US-ISIN, und mit ihr die
    Kennzahlen eines Papiers, das nur auf sie lautet.
    """
    treffer = waehle("GEBERIT AG", "Schweiz", [
        k("Geberit (ADR)", "US36840V1098", "Schweiz", sitzland="CH"),
        k("Geberit", "CH0030170408", "Schweiz", sitzland="CH"),
    ])
    assert treffer.isin == "CH0030170408"


def test_der_ausweis_der_unsicherheit_bleibt_erhalten():
    """Ein Praefixtreffer ist belegt, aber nicht bewiesen - und sagt das."""
    genau = waehle("COSTCO", "Vereinigte Staaten",
                   [k("Costco", "US22160K1051", "USA")])
    unscharf = waehle("KURITA WATER INDUSTRIES", "Japan",
                      [k("Kurita Water", "JP3270000007")])
    assert genau.genau and not unscharf.genau


def test_begruendung_nennt_immer_einen_grund():
    """Auch die Ablehnung wird begruendet - sonst ist sie nicht nachpruefbar."""
    for treffer in (
        waehle("ADVANCED MICRO DEVICES", "Vereinigte Staaten", []),
        waehle("ASTRAL", "Indien", [k("AstraZeneca", "GB0009895292", "UK")]),
        waehle("CORE & MAIN INC CLASS A", "Vereinigte Staaten",
               [k("CoreWeave", "US21873S1087", "USA")]),
    ):
        assert treffer.begruendung


def test_begruendung_behauptet_nicht_mehr_als_geprueft_wurde():
    """Die Gattung steht nur dabei, wenn sie einen Mitbewerber ausschloss.

    Bei einem einzigen Treffer wird sie gar nicht geprueft. Sie trotzdem zu
    nennen hiesse, einen Schritt zu begruenden, den es nicht gab - und wer die
    Zuordnung spaeter nachvollzieht, sucht dann nach einer Pruefung, die nie
    stattgefunden hat.
    """
    einzeln = waehle("WATTS WATER TECHNOLOGIES CLASS A", "Vereinigte Staaten",
                     [k("Watts Water Technologies", "US9427491025", "USA")])
    assert einzeln.gefunden
    assert "Gattung" not in einzeln.begruendung

    entschieden = waehle("ALPHABET CLASS C", "Vereinigte Staaten", [
        k("Alphabet (A)", "US02079K3059", "USA"),
        k("Alphabet (C)", "US02079K1079", "USA"),
    ])
    assert "Gattung C" in entschieden.begruendung


def test_sitzland_und_notierungsland_sind_kein_widerspruch():
    """Seagate notiert in New York und sitzt in Irland - eine Firma.

    Die Bestandsdatei nennt das Land der Notierung, der Broker den Sitz. Bei
    exakt gleichem Namen ist das die naheliegende Erklaerung; "zwei Firmen
    gleichen Namens in zwei Laendern" ist die unwahrscheinlichere.
    """
    treffer = waehle("SEAGATE TECHNOLOGY HOLDINGS PLC", "Vereinigte Staaten",
                     [k("Seagate Technology", "IE00BKVD2N49", "Irland")])
    assert treffer.isin == "IE00BKVD2N49"
    assert "Land weicht ab" in treffer.begruendung


def test_beim_praefixtreffer_bleibt_das_land_ein_veto():
    """"Coca-Cola" ist nicht "Coca-Cola Europacific Partners".

    Hier trennt die beiden nur das Land - der Name allein wuerde die eine auf
    die andere buchen. Die Ausnahme fuer abweichende Sitzlaender gilt deshalb
    ausdruecklich nur bei exakter Namensgleichheit.
    """
    treffer = waehle("COCA COLA EUROPACIFIC PARTNERS PLC", "Niederlande",
                     [k("Coca-Cola", "US1912161007", "USA")])
    assert not treffer.gefunden


def test_zwei_namensgleiche_aus_falschen_laendern_entscheiden_nichts():
    treffer = waehle("PENTAIR", "Vereinigte Staaten", [
        k("Pentair", "IE00BLS09M33", "Irland"),
        k("Pentair", "GB00B1XXXX99", "UK"),
    ])
    assert not treffer.gefunden
    assert "namensgleich" in treffer.begruendung
