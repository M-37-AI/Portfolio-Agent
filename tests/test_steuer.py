"""Prueflauf der Steuerrechnung. Laeuft ohne Datenbank.

Die Saetze werden hier von Hand gesetzt statt geladen - genau deshalb laesst
sich pruefen, dass die Rechnung stimmt, und nicht nur, dass sie laeuft.
"""

from __future__ import annotations

from datetime import date
from decimal import Decimal

import pytest

from portfolio_agent.steuer.abgeltung import rechne_abgeltungsteuer
from portfolio_agent.steuer.fifo import Buchung, bilde_fifolage, rechne_teilverkauf
from portfolio_agent.steuer.saetze import Steuerparameterfehlt, Steuersaetze
from portfolio_agent.steuer.veranlagung import Topfstand, veranlage
from portfolio_agent.steuer.vorabpauschale import rechne_vorabpauschale

D = Decimal


def saetze(kirchensteuer: str = "0") -> Steuersaetze:
    return Steuersaetze(
        stichtag=date(2026, 9, 10),
        kapitalertragsteuer=D("0.25"),
        solidaritaetszuschlag=D("0.055"),
        kirchensteuer=D(kirchensteuer),
        sparerpauschbetrag=D("1000"),
        teilfreistellung={
            "keine": D("0"), "aktienfonds": D("0.30"), "mischfonds": D("0.15"),
            "immobilienfonds": D("0.60"),
        },
        basiszins={2024: D("0.0229"), 2025: D("0.0253"), 2022: D("-0.0005")},
    )


KAEUFE = [
    Buchung("t1", date(2023, 3, 15), "kauf", D("10"), D("80"), D("1")),
    Buchung("t2", date(2024, 11, 20), "kauf", D("10"), D("120"), D("1")),
    Buchung("t3", date(2025, 5, 2), "kauf", D("5"), D("180"), D("1")),
]


# --- Abgeltungsteuer --------------------------------------------------------

def test_belastung_ohne_kirchensteuer() -> None:
    """25 % plus 5,5 % Soli darauf ergeben 26,375 %."""
    betrag = rechne_abgeltungsteuer(D("1000"), saetze())
    assert betrag.kapitalertragsteuer == D("250.00")
    assert betrag.solidaritaetszuschlag == D("13.75")
    assert betrag.gesamt == D("263.75")


def test_kirchensteuer_mindert_die_eigene_bemessungsgrundlage() -> None:
    """Nach § 32d Abs. 1 Satz 3 EStG lautet der Nenner (4 + k), nicht 4."""
    betrag = rechne_abgeltungsteuer(D("1000"), saetze("0.09"))
    assert betrag.kapitalertragsteuer == D("244.50")
    assert betrag.kirchensteuer == D("22.01")
    assert betrag.solidaritaetszuschlag == D("13.45")
    # Gesamtbelastung 27,996 % statt der naiven 28,375 %.
    assert round(betrag.belastung * 100, 2) == D("28.00")


def test_verlust_loest_keine_steuer_aus() -> None:
    assert rechne_abgeltungsteuer(D("-500"), saetze()).gesamt == 0


# --- FIFO -------------------------------------------------------------------

def test_tranchen_bleiben_in_erwerbsreihenfolge() -> None:
    lage = bilde_fifolage(KAEUFE)
    assert [t.datum for t in lage.tranchen] == [
        date(2023, 3, 15), date(2024, 11, 20), date(2025, 5, 2)
    ]
    assert lage.stueck == D("25")


def test_gebuehren_gehoeren_zu_den_anschaffungskosten() -> None:
    lage = bilde_fifolage(KAEUFE[:1])
    assert lage.tranchen[0].kosten_je_stueck == D("80.1")


def test_frueherer_verkauf_verbraucht_die_aeltesten_tranchen() -> None:
    buchungen = [*KAEUFE, Buchung("v1", date(2025, 8, 1), "verkauf", D("12"), D("160"))]
    lage = bilde_fifolage(buchungen)

    assert lage.stueck == D("13")
    # Die Tranche von 2023 ist aufgebraucht, von 2024 sind 8 uebrig.
    assert lage.tranchen[0].datum == date(2024, 11, 20)
    assert lage.tranchen[0].stueck_offen == D("8")


def test_teilverkauf_greift_die_aelteste_tranche_zuerst() -> None:
    """Der Kern: was ein Teilverkauf kostet, haengt an der Erwerbsreihenfolge."""
    verkauf = rechne_teilverkauf(bilde_fifolage(KAEUFE), D("12"), D("150"), D("1"))

    assert [z.kaufdatum for z in verkauf.zuteilungen] == [
        date(2023, 3, 15), date(2024, 11, 20)
    ]
    assert [z.stueck for z in verkauf.zuteilungen] == [D("10"), D("2")]
    assert verkauf.anschaffungskosten == D("1041.2")
    assert verkauf.gewinn == D("757.8")


def test_teilverkauf_nach_durchschnitt_waere_ein_anderes_ergebnis() -> None:
    """Zur Abgrenzung: der Durchschnittskurs gaebe eine andere Zahl.

    Genau deshalb ist FIFO kein Detail, sondern die Rechnung.
    """
    lage = bilde_fifolage(KAEUFE)
    fifo = rechne_teilverkauf(lage, D("12"), D("150")).gewinn
    nach_durchschnitt = D("12") * (D("150") - lage.durchschnittskurs)

    assert fifo != nach_durchschnitt
    assert fifo > nach_durchschnitt


def test_luecke_in_der_historie_wird_gemeldet() -> None:
    """Mehr verkauft als gekauft heisst: die Anschaffungskosten stimmen nicht."""
    buchungen = [
        Buchung("k1", date(2024, 1, 1), "kauf", D("5"), D("100")),
        Buchung("v1", date(2024, 6, 1), "verkauf", D("8"), D("120")),
    ]
    lage = bilde_fifolage(buchungen)
    assert lage.warnungen and "unvollständig" in lage.warnungen[0]


def test_mehr_stueck_als_vorhanden_wird_gedeckelt() -> None:
    verkauf = rechne_teilverkauf(bilde_fifolage(KAEUFE), D("999"), D("150"))
    assert verkauf.stueck == D("25")
    assert verkauf.warnungen


# --- Veranlagung ------------------------------------------------------------

def test_teilfreistellung_bei_aktienfonds() -> None:
    rechnung = veranlage(
        D("1000"), saetze(), ist_aktie=False,
        teilfreistellung_art="aktienfonds", freibetrag_offen=D("0"),
    )
    assert rechnung.teilfreistellung_eur == D("300.00")
    assert rechnung.steuerpflichtiger_ertrag == D("700.00")


def test_aktie_bekommt_keine_teilfreistellung() -> None:
    rechnung = veranlage(D("1000"), saetze(), ist_aktie=True, freibetrag_offen=D("0"))
    assert rechnung.teilfreistellungssatz == 0
    assert rechnung.steuerpflichtiger_ertrag == D("1000.00")


def test_aktienverlust_geht_in_den_aktientopf() -> None:
    rechnung = veranlage(D("-500"), saetze(), ist_aktie=True)
    assert rechnung.neuer_topfstand.aktien == D("500.00")
    assert rechnung.neuer_topfstand.sonstige == 0
    assert rechnung.steuer_gesamt == 0


def test_fondsverlust_geht_in_den_sonstigen_topf() -> None:
    rechnung = veranlage(
        D("-1000"), saetze(), ist_aktie=False, teilfreistellung_art="aktienfonds"
    )
    # Die Teilfreistellung mindert auch den Verlust.
    assert rechnung.neuer_topfstand.sonstige == D("700.00")
    assert rechnung.neuer_topfstand.aktien == 0


def test_aktienverluste_sind_nicht_gegen_fondsgewinne_verrechenbar() -> None:
    """§ 20 Abs. 6 Satz 4 EStG - die Asymmetrie der beiden Toepfe."""
    rechnung = veranlage(
        D("1000"), saetze(), ist_aktie=False, teilfreistellung_art="keine",
        topfstand=Topfstand(aktien=D("800")), freibetrag_offen=D("0"),
    )
    assert rechnung.verrechnet_aus_aktientopf == 0
    assert rechnung.bemessungsgrundlage == D("1000.00")


def test_aktiengewinne_duerfen_aus_beiden_toepfen_zehren() -> None:
    rechnung = veranlage(
        D("1000"), saetze(), ist_aktie=True,
        topfstand=Topfstand(aktien=D("600"), sonstige=D("300")),
        freibetrag_offen=D("0"),
    )
    assert rechnung.verrechnet_aus_aktientopf == D("600")
    assert rechnung.verrechnet_aus_sonstigem_topf == D("300")
    assert rechnung.bemessungsgrundlage == D("100.00")


def test_sparerpauschbetrag_wirkt_nach_der_verlustverrechnung() -> None:
    rechnung = veranlage(
        D("1500"), saetze(), ist_aktie=True,
        topfstand=Topfstand(aktien=D("200")), freibetrag_offen=D("1000"),
    )
    assert rechnung.verrechnet_aus_aktientopf == D("200")
    assert rechnung.genutzter_freibetrag == D("1000")
    assert rechnung.bemessungsgrundlage == D("300.00")
    assert rechnung.verbleibender_freibetrag == 0


def test_vorabpauschalen_mindern_den_veraeusserungsgewinn() -> None:
    """Sonst waere dieselbe Wertsteigerung zweimal besteuert."""
    rechnung = veranlage(
        D("1000"), saetze(), ist_aktie=False, teilfreistellung_art="keine",
        angerechnete_vorabpauschalen=D("150"), freibetrag_offen=D("0"),
    )
    assert rechnung.steuerpflichtiger_ertrag == D("850.00")


def test_rechenweg_wird_mitgefuehrt() -> None:
    """Nachrechenbar heisst: die Schritte stehen dabei."""
    rechnung = veranlage(D("1000"), saetze(), ist_aktie=True, freibetrag_offen=D("400"))
    assert any("Sparerpauschbetrag" in s for s in rechnung.schritte)
    assert any("steuerpflichtig" in s for s in rechnung.schritte)


# --- Vorabpauschale ---------------------------------------------------------

def test_vorabpauschale_grundfall() -> None:
    rechnung = rechne_vorabpauschale(
        "IE00B4L5Y983", 2025, D("100"), D("90"), D("120"), saetze(),
        teilfreistellung_art="aktienfonds",
    )
    # 90 x 2,53 % x 0,7 x 100 Stueck = 159,39
    assert rechnung.basisertrag == D("159.39")
    assert rechnung.betrag == D("159.39")
    assert rechnung.teilfreistellung_eur == D("47.82")
    assert rechnung.steuerpflichtig == D("111.57")


def test_vorabpauschale_ist_auf_die_wertsteigerung_gedeckelt() -> None:
    rechnung = rechne_vorabpauschale(
        "IE00B4L5Y983", 2025, D("100"), D("90"), D("90.50"), saetze()
    )
    assert rechnung.betrag == D("50.00")
    assert "gedeckelt" in rechnung.begruendung


def test_kein_wertzuwachs_keine_vorabpauschale() -> None:
    rechnung = rechne_vorabpauschale(
        "IE00B4L5Y983", 2025, D("100"), D("90"), D("85"), saetze()
    )
    assert rechnung.betrag == 0


def test_ausschuettungen_mindern_die_vorabpauschale() -> None:
    rechnung = rechne_vorabpauschale(
        "IE00B4L5Y983", 2025, D("100"), D("90"), D("120"), saetze(),
        ausschuettung=D("100"),
    )
    assert rechnung.betrag == D("59.39")


def test_negativer_basiszins_ergibt_keine_vorabpauschale() -> None:
    """2021 und 2022 - kein Sonderfall, sondern Rechtslage."""
    rechnung = rechne_vorabpauschale(
        "IE00B4L5Y983", 2022, D("100"), D("90"), D("120"), saetze()
    )
    assert rechnung.betrag == 0
    assert "nicht positiv" in rechnung.begruendung


def test_erwerbsjahr_wird_zwoelftelweise_gekuerzt() -> None:
    """§ 18 Abs. 4 InvStG: ein Zwoelftel je vollem Monat vor dem Erwerbsmonat."""
    rechnung = rechne_vorabpauschale(
        "IE00B4L5Y983", 2025, D("100"), D("90"), D("120"), saetze(),
        erwerbsdatum=date(2025, 10, 15),
    )
    assert rechnung.gekuerzte_monate == 9
    assert rechnung.betrag == D("39.85")


def test_fehlender_basiszins_wird_nicht_geraten() -> None:
    """Eine geratene Vorabpauschale waere schlimmer als keine."""
    with pytest.raises(Steuerparameterfehlt, match="Basiszins für 2026"):
        rechne_vorabpauschale(
            "IE00B4L5Y983", 2026, D("100"), D("90"), D("120"), saetze()
        )


def test_warnungen_nennen_ihre_einheit_und_deutsche_zahlen() -> None:
    """Die Oberflaeche kann Stueckzahlen nur verbergen, wenn sie erkennbar sind.

    Eine Zahl ohne Einheit im Fliesstext laesst sich nicht von einer
    Jahreszahl unterscheiden - und eine in US-Schreibweise passt nicht zum
    Rest der Anzeige.
    """
    verkauf = rechne_teilverkauf(bilde_fifolage(KAEUFE), D("999"), D("150"))
    warnung = verkauf.warnungen[0]

    assert "Stück, im Bestand liegen" in warnung
    assert warnung.rstrip().endswith("Gerechnet wird mit dem vorhandenen Bestand.")
    # Deutsche Schreibweise, keine Nachkommanullen aus Decimal.
    assert "25,0000 Stück" in warnung
    assert "25.0000000000" not in warnung
