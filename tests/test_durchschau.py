"""Prueflauf der Durchschau. Laeuft ohne Datenbank.

Geprueft wird nicht nur, ob die Formel rechnet, sondern ob sie ehrlich bleibt:
swapbasierte Fonds bleiben ungerechnet, Fondsreste bleiben Rest, und die Teile
addieren sich exakt zum Ganzen.
"""

from __future__ import annotations

from datetime import date
from decimal import Decimal

import pytest

from beispieldaten import KLASSIFIKATION, index
from portfolio_agent.durchschau import (
    Depotposition,
    Fondsbestand,
    Fondszeile,
    Restgrund,
    rechne_abweichung,
    rechne_durchschau,
    verdichte,
)
from portfolio_agent.durchschau.verdichtung import OHNE_ANGABE
from portfolio_agent.zuordnung import ordne_zu

STICHTAG = date(2026, 9, 10)


def zeile(rohtext: str, gewicht: str, isin: str | None = None) -> Fondszeile:
    """Baut eine Fondszeile ueber die echte Zuordnung, nicht ueber Handarbeit.

    So prueft der Durchschautest zugleich, dass Zuordnung und Rechnung
    zusammenpassen.
    """
    z = ordne_zu(rohtext, index(), isin)
    return Fondszeile(
        rohtext_name=rohtext,
        gewicht=Decimal(gewicht),
        firmen_id=z.firmen_id,
        topf=z.topf.value if z.topf else None,
        sicher=z.sicher,
        zuordnungsart=z.art.value,
    )


@pytest.fixture
def depot() -> dict:
    """Ein Depot ueber 10.000 EUR mit absichtlich unvollstaendigen Bestaenden."""
    positionen = [
        Depotposition("IE00B4L5Y983", "iShares Core MSCI World", Decimal("4000"),
                      art="fonds", replikationsart="physisch"),
        Depotposition("IE00B5BMR087", "iShares Core S&P 500", Decimal("3000"),
                      art="fonds", replikationsart="physisch"),
        Depotposition("LU0274208692", "Xtrackers MSCI World Swap", Decimal("2000"),
                      art="fonds", replikationsart="swap", index_name="MSCI World"),
        Depotposition("US67066G1040", "NVIDIA CORP", Decimal("1000"),
                      art="aktie", firmen_id="nvidia"),
    ]
    bestaende = {
        "IE00B4L5Y983": Fondsbestand(
            "IE00B4L5Y983", STICHTAG,
            (
                zeile("NVIDIA CORP", "0.05", "US67066G1040"),
                zeile("ALPHABET INC CLASS A", "0.03", "US02079K3059"),
                zeile("ALPHABET INC CLASS C", "0.02", "US02079K1079"),
                zeile("MICROSOFT CORP", "0.06", "US5949181045"),
                zeile("NESTLE SA REG SHS", "0.02", "CH0038863350"),
                zeile("USD CASH", "0.005"),
                zeile("MSCI WORLD INDEX FUTURE SEP 25", "0.005"),
            ),
        ),
        "IE00B5BMR087": Fondsbestand(
            "IE00B5BMR087", STICHTAG,
            (
                zeile("NVIDIA", "0.08"),
                zeile("Apple Inc.", "0.07", "US0378331005"),
                zeile("Alphabet Inc. Class A", "0.02", "US02079K3059"),
                zeile("NET OTHER ASSETS/(LIABILITIES)", "0.01"),
            ),
        ),
    }
    return {"positionen": positionen, "bestaende": bestaende}


# --- Der Kernfall -----------------------------------------------------------

def test_dieselbe_firma_ueber_mehrere_etfs_ist_ein_klumpen(depot: dict) -> None:
    """NVIDIA steckt in zwei ETFs und im Direktbestand - das ist ein Klumpen."""
    ergebnis = rechne_durchschau(depot["positionen"], depot["bestaende"],
                                 stichtag=STICHTAG)
    nvidia = next(k for k in ergebnis.klumpen if k.schluessel == "nvidia")

    # 4000 x 5 % + 3000 x 8 % + 1000 Direktbestand = 1440
    assert nvidia.wert_eur == Decimal("1440.00")
    assert ergebnis.gewicht(nvidia) == Decimal("0.144")
    assert nvidia.quellenzahl == 3


def test_alphabet_a_und_c_zaehlen_als_eine_firma(depot: dict) -> None:
    ergebnis = rechne_durchschau(depot["positionen"], depot["bestaende"],
                                 stichtag=STICHTAG)
    alphabet = next(k for k in ergebnis.klumpen if k.schluessel == "alphabet")

    # 4000 x (3 % + 2 %) + 3000 x 2 % = 260
    assert alphabet.wert_eur == Decimal("260.00")
    assert len(alphabet.beitraege) == 3


# --- Ehrlichkeit ------------------------------------------------------------

def test_swapbasierter_fonds_wird_nicht_durchgerechnet(depot: dict) -> None:
    """Der Traegerkorb ist nicht das Indexexposure."""
    ergebnis = rechne_durchschau(depot["positionen"], depot["bestaende"],
                                 stichtag=STICHTAG)
    swap = [r for r in ergebnis.rest if r.grund is Restgrund.SWAPBASIERT]

    assert len(swap) == 1
    assert swap[0].wert_eur == Decimal("2000")
    assert swap[0].isin == "LU0274208692"
    assert "Trägerkorb" in swap[0].erlaeuterung


def test_swapfonds_wird_ueber_index_aufgeloest(depot: dict) -> None:
    """Mit hinterlegter Indexzusammensetzung ist die Durchschau moeglich."""
    indizes = {
        "MSCI World": Fondsbestand(
            "MSCI World", STICHTAG,
            (zeile("NVIDIA CORP", "0.05", "US67066G1040"),
             zeile("Microsoft Corporation", "0.04", "US5949181045")),
            quelle="indexanbieter",
        )
    }
    ergebnis = rechne_durchschau(depot["positionen"], depot["bestaende"],
                                 indizes, stichtag=STICHTAG)

    assert not [r for r in ergebnis.rest if r.grund is Restgrund.SWAPBASIERT]
    nvidia = next(k for k in ergebnis.klumpen if k.schluessel == "nvidia")
    # zusaetzlich 2000 x 5 % = 100
    assert nvidia.wert_eur == Decimal("1540.00")
    assert any(b.ueber_index for b in nvidia.beitraege)


def test_quoten_werden_nicht_auf_hundert_prozent_schoengerechnet(depot: dict) -> None:
    """Eine Durchschau, die immer aufgeht, luegt."""
    ergebnis = rechne_durchschau(depot["positionen"], depot["bestaende"],
                                 stichtag=STICHTAG)

    assert ergebnis.aufloesungsquote < Decimal("0.5")
    assert ergebnis.nicht_aufgeloest_eur > 0
    reste = {r.grund for r in ergebnis.rest}
    assert Restgrund.FONDSREST in reste
    assert Restgrund.SWAPBASIERT in reste
    assert Restgrund.KASSE in reste
    assert Restgrund.DERIVAT in reste


def test_fondsrest_entspricht_der_luecke_in_der_bestandsdatei(depot: dict) -> None:
    ergebnis = rechne_durchschau(depot["positionen"], depot["bestaende"],
                                 stichtag=STICHTAG)
    reste = {
        r.isin: r for r in ergebnis.rest if r.grund is Restgrund.FONDSREST
    }
    # Bestandsdatei deckt 19 % ab, es fehlen 81 % von 4000 EUR.
    assert reste["IE00B4L5Y983"].wert_eur == Decimal("3240.000")
    # Zweiter Fonds deckt 18 % ab, es fehlen 82 % von 3000 EUR.
    assert reste["IE00B5BMR087"].wert_eur == Decimal("2460.000")


def test_teile_addieren_sich_exakt_zum_ganzen(depot: dict) -> None:
    """Die Ehrlichkeitsprobe: nichts verschwindet, nichts entsteht."""
    ergebnis = rechne_durchschau(depot["positionen"], depot["bestaende"],
                                 stichtag=STICHTAG)

    assert ergebnis.geht_auf
    assert (ergebnis.aufgeloest_eur + ergebnis.nicht_aufgeloest_eur
            == Decimal("10000"))


def test_fehlender_fondsbestand_wird_ausgewiesen() -> None:
    positionen = [
        Depotposition("IE00B4L5Y983", "iShares Core MSCI World", Decimal("1000"),
                      art="fonds", replikationsart="physisch")
    ]
    ergebnis = rechne_durchschau(positionen, {})

    assert ergebnis.aufloesungsquote == 0
    assert ergebnis.rest[0].grund is Restgrund.BESTAND_FEHLT


def test_ueberdeckung_wird_als_datenfehler_gemeldet() -> None:
    """Gewichte ueber 100 % werden gezeigt, nicht weggerundet."""
    positionen = [
        Depotposition("IE00B4L5Y983", "Fonds mit Doppelzeile", Decimal("1000"),
                      art="fonds", replikationsart="physisch")
    ]
    bestaende = {
        "IE00B4L5Y983": Fondsbestand(
            "IE00B4L5Y983", STICHTAG,
            (zeile("NVIDIA CORP", "0.7", "US67066G1040"),
             zeile("Apple Inc.", "0.5", "US0378331005")),
        )
    }
    ergebnis = rechne_durchschau(positionen, bestaende)

    ueberdeckung = [r for r in ergebnis.rest if r.grund is Restgrund.UEBERDECKUNG]
    assert ueberdeckung and ueberdeckung[0].wert_eur == Decimal("-200.0")
    assert ergebnis.geht_auf


# --- Verdichtung ------------------------------------------------------------

def test_fehlende_klassifikation_wird_gesagt_statt_genullt(depot: dict) -> None:
    ergebnis = rechne_durchschau(depot["positionen"], depot["bestaende"],
                                 stichtag=STICHTAG)
    # Nestle ohne Sektorangabe im Test-Klassifikationssatz? Nein - stattdessen
    # eine Firma bewusst ohne Eintrag.
    ohne = dict(KLASSIFIKATION)
    ohne.pop("nestle")
    verdichtung = verdichte(ergebnis, "sektor", ohne)

    schluessel = {g.schluessel for g in verdichtung.gruppen}
    assert OHNE_ANGABE in schluessel
    assert verdichtung.ohne_klassifikation_eur == Decimal("80.00")
    assert "ohne hinterlegte Angabe" in verdichtung.hinweis


def test_verdichtung_nennt_den_nicht_aufgeloesten_anteil(depot: dict) -> None:
    ergebnis = rechne_durchschau(depot["positionen"], depot["bestaende"],
                                 stichtag=STICHTAG)
    verdichtung = verdichte(ergebnis, "sektor", KLASSIFIKATION)

    summe = sum(g.wert_eur for g in verdichtung.gruppen)
    assert summe + verdichtung.nicht_aufgeloest_eur == Decimal("10000")
    assert "nicht auf Firmen aufgelöst" in verdichtung.hinweis


# --- Abweichung -------------------------------------------------------------

def test_abweichung_von_der_zielallokation(depot: dict) -> None:
    ergebnis = rechne_durchschau(depot["positionen"], depot["bestaende"],
                                 stichtag=STICHTAG)
    verdichtung = verdichte(ergebnis, "sektor", KLASSIFIKATION)
    bericht = rechne_abweichung(
        verdichtung, {"Technologie": Decimal("0.30"), "Gesundheit": Decimal("0.10")}
    )

    technologie = next(z for z in bericht.zeilen if z.schluessel == "Technologie")
    # 1440 (NVIDIA) + 260 (Alphabet) + 240 (Microsoft) + 210 (Apple) = 2150
    assert technologie.ist_gewicht == Decimal("0.215")
    assert technologie.abweichung == Decimal("-0.085")
    assert technologie.abweichung_eur == Decimal("-850.000")


def test_abweichung_weist_auf_nicht_aufgeloesten_anteil_hin(depot: dict) -> None:
    """Die Istquoten sind Untergrenzen, solange nicht alles aufgeloest ist."""
    ergebnis = rechne_durchschau(depot["positionen"], depot["bestaende"],
                                 stichtag=STICHTAG)
    verdichtung = verdichte(ergebnis, "sektor", KLASSIFIKATION)
    bericht = rechne_abweichung(verdichtung, {"Technologie": Decimal("1.0")})

    assert "Untergrenzen" in bericht.hinweis


def test_gemischte_klassifikationsquellen_werden_gemeldet(depot: dict) -> None:
    """Zwei Quellen benennen dieselbe Sache verschieden.

    Der Broker sagt "Computer & Netzwerk", der Emittent "IT". Summiert man
    beides, entsteht eine Aufteilung, die keine der beiden Einteilungen
    wiedergibt - das muss dabeistehen.
    """
    ergebnis = rechne_durchschau(depot["positionen"], depot["bestaende"],
                                 stichtag=STICHTAG)
    gemischt = {
        "nvidia": {"sektor": "Computer & Netzwerk", "quelle": "Trade Republic"},
        "alphabet": {"sektor": "Kommunikation", "quelle": "Bestandsdatei"},
        "microsoft": {"sektor": "IT", "quelle": "Bestandsdatei"},
        "apple": {"sektor": "IT", "quelle": "Bestandsdatei"},
        "nestle": {"sektor": "Basiskonsum", "quelle": "Bestandsdatei"},
    }
    verdichtung = verdichte(ergebnis, "sektor", gemischt)

    assert verdichtung.quellen == ("Bestandsdatei", "Trade Republic")
    assert "mehreren Quellen" in verdichtung.hinweis
    assert "nicht ohne Weiteres addierbar" in verdichtung.hinweis


def test_eine_quelle_loest_keinen_hinweis_aus(depot: dict) -> None:
    ergebnis = rechne_durchschau(depot["positionen"], depot["bestaende"],
                                 stichtag=STICHTAG)
    einheitlich = {
        firma: {**werte, "quelle": "Bestandsdatei"}
        for firma, werte in KLASSIFIKATION.items()
    }
    verdichtung = verdichte(ergebnis, "sektor", einheitlich)

    assert verdichtung.quellen == ("Bestandsdatei",)
    assert "mehreren Quellen" not in verdichtung.hinweis
