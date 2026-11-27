"""Prueflauf der Befunde. Laeuft ohne Datenbank.

Geprueft wird vor allem, was NICHT drinsteht: Befunde nennen Zahlen und die
Schwelle, ab der sie erscheinen. Ein Rat waere etwas anderes und liesse sich
nicht nachrechnen.
"""

from __future__ import annotations

from datetime import date
from decimal import Decimal

import pytest

from beispieldaten import KLASSIFIKATION, index
from portfolio_agent.befunde import (
    KLUMPEN_SCHWELLE, Bereich, Dringlichkeit, betriebsbefunde, depotbefunde,
    regelwerk, sortiere, steuerbefunde,
)
from portfolio_agent.durchschau import (
    Depotposition, Fondsbestand, Fondszeile, rechne_durchschau, verdichte,
)
from portfolio_agent.zuordnung import ordne_zu

D = Decimal
STICHTAG = date(2026, 9, 10)

# Woerter, die einen Rat ausmachen. Sie duerfen in keinem Befund vorkommen.
_RATSCHLAEGE = (
    "kaufen", "verkaufen", "umschichten", "reduzieren", "aufstocken",
    "empfehl", "sollten sie", "raten wir", "besser waere", "lohnt sich",
)


def zeile(rohtext: str, gewicht: str, isin: str | None = None) -> Fondszeile:
    z = ordne_zu(rohtext, index(), isin)
    return Fondszeile(rohtext_name=rohtext, gewicht=D(gewicht),
                      firmen_id=z.firmen_id,
                      topf=z.topf.value if z.topf else None, sicher=z.sicher)


@pytest.fixture
def ergebnis():
    positionen = [
        Depotposition("IE00B4L5Y983", "MSCI World", D("6000"), art="fonds",
                      replikationsart="physisch"),
        Depotposition("US67066G1040", "NVIDIA CORP", D("4000"), art="aktie",
                      firmen_id="nvidia"),
    ]
    bestaende = {
        "IE00B4L5Y983": Fondsbestand(
            "IE00B4L5Y983", STICHTAG,
            (zeile("NVIDIA CORP", "0.10", "US67066G1040"),
             zeile("Apple Inc.", "0.05", "US0378331005"),
             zeile("USD CASH", "0.01")),
        )
    }
    # Namen mitgeben wie im echten Aufruf - sonst faellt die Bezeichnung auf
    # die Firmen-ID zurueck und der Befundtext liest sich anders als im Betrieb.
    return rechne_durchschau(
        positionen, bestaende, stichtag=STICHTAG,
        namen={"nvidia": "NVIDIA Corporation", "apple": "Apple Inc."},
    )


# --- Was Befunde sind -------------------------------------------------------

def test_klumpen_wird_gemeldet(ergebnis) -> None:
    """4000 direkt plus 10 % von 6000 = 4600 von 10000."""
    befunde = depotbefunde(ergebnis)
    nvidia = next(b for b in befunde if "NVIDIA" in b.titel)

    assert nvidia.zahlen["gewicht"] == 46.0
    assert nvidia.zahlen["quellen"] == 2
    assert "2 Quellen" in nvidia.text


def test_jeder_befund_nennt_seine_schwelle(ergebnis) -> None:
    """Ohne Schwelle waere ein Befund eine Behauptung darueber, was viel ist."""
    for befund in depotbefunde(ergebnis):
        if befund.bereich is Bereich.DEPOT:
            assert befund.schwelle, f"{befund.titel} nennt keine Schwelle"


def test_kleines_gewicht_reisst_keine_schwelle() -> None:
    positionen = [
        Depotposition("IE00B4L5Y983", "MSCI World", D("10000"), art="fonds",
                      replikationsart="physisch")
    ]
    bestaende = {
        "IE00B4L5Y983": Fondsbestand(
            "IE00B4L5Y983", STICHTAG,
            tuple(zeile(n, "0.01") for n in ("NVIDIA CORP", "Apple Inc.")),
        )
    }
    klumpen = [
        b for b in depotbefunde(rechne_durchschau(positionen, bestaende))
        if b.bereich is Bereich.DEPOT
    ]
    assert not klumpen


def test_niedrige_aufloesung_macht_alle_zahlen_zu_untergrenzen() -> None:
    positionen = [
        Depotposition("LU0274208692", "Swapper", D("10000"), art="fonds",
                      replikationsart="swap", index_name="MSCI World")
    ]
    befunde = depotbefunde(rechne_durchschau(positionen, {}))
    quote = next(b for b in befunde if "durchgeschaut" in b.titel)

    assert quote.bereich is Bereich.BETRIEB
    assert "Untergrenzen" in quote.text
    assert quote.naechster_schritt


# --- Was Befunde nicht sind -------------------------------------------------

def test_kein_befund_erteilt_einen_rat(ergebnis) -> None:
    """Der Kern: Zahlen und Schwellen, keine Handlungsanweisung."""
    verdichtung = verdichte(ergebnis, "sektor", KLASSIFIKATION)
    alle = (
        depotbefunde(ergebnis, verdichtung)
        + steuerbefunde(2026, D("500"), D("1000"), True, D("100"), D("50"),
                        heute=date(2026, 11, 1))
        + betriebsbefunde(STICHTAG, [("IE00X", "Ein Fonds")], 2, heute=STICHTAG)
    )
    assert alle
    for befund in alle:
        text = f"{befund.titel} {befund.text}".casefold()
        for wort in _RATSCHLAEGE:
            assert wort not in text, f"{befund.titel!r} enthält {wort!r}"


def test_nur_betriebsbefunde_nennen_einen_naechsten_schritt(ergebnis) -> None:
    """Ein naechster Schritt betrifft die Datenlage, nicht das Geld."""
    alle = depotbefunde(ergebnis) + steuerbefunde(
        2026, D("500"), D("1000"), True, D("100"), D("50"), heute=date(2026, 11, 1)
    )
    for befund in alle:
        if befund.naechster_schritt:
            assert befund.bereich is Bereich.BETRIEB, befund.titel


# --- Steuer -----------------------------------------------------------------

def test_freibetrag_ist_eine_frist() -> None:
    befunde = steuerbefunde(2026, D("687.60"), D("1000"), True, D("0"), D("0"),
                            heute=date(2026, 11, 1))
    freibetrag = next(b for b in befunde if "Sparerpauschbetrag" in b.titel)

    assert freibetrag.dringlichkeit is Dringlichkeit.FRIST
    assert freibetrag.zahlen["resttage"] == 60
    assert "verfällt" in freibetrag.text


def test_freibetrag_frueh_im_jahr_ist_keine_frist() -> None:
    befunde = steuerbefunde(2026, D("1000"), D("1000"), True, D("0"), D("0"),
                            heute=date(2026, 3, 1))
    assert not [b for b in befunde if "Sparerpauschbetrag" in b.titel]


def test_ungemeldeter_freibetrag_wird_als_ungeprueft_ausgewiesen() -> None:
    befunde = steuerbefunde(2026, D("1000"), D("1000"), False, D("0"), D("0"),
                            heute=date(2026, 11, 1))
    freibetrag = next(b for b in befunde if "Sparerpauschbetrag" in b.titel)
    assert "keine Meldung des Brokers" in freibetrag.text


def test_aktientopf_nennt_seine_beschraenkung() -> None:
    befunde = steuerbefunde(2026, D("0"), D("1000"), True, D("450"), D("0"))
    topf = next(b for b in befunde if "Aktien" in b.titel)
    assert "nur mit Gewinnen aus Aktienverkäufen" in topf.text


# --- Betrieb ----------------------------------------------------------------

def test_alter_schnappschuss_wird_gemeldet() -> None:
    befunde = betriebsbefunde(date(2026, 9, 1), [], 0, heute=date(2026, 9, 10))
    alt = next(b for b in befunde if "Tage alt" in b.titel)
    assert alt.zahlen["alter_tage"] == 9


def test_frischer_schnappschuss_ist_kein_befund() -> None:
    assert not betriebsbefunde(date(2026, 9, 9), [], 0, heute=date(2026, 9, 10))


def test_fehlender_schnappschuss_ist_eine_frist() -> None:
    befunde = betriebsbefunde(None, [], 0, heute=STICHTAG)
    assert befunde[0].dringlichkeit is Dringlichkeit.FRIST


def test_fonds_ohne_bestandsquelle_wird_gemeldet() -> None:
    befunde = betriebsbefunde(STICHTAG, [("IE00B4L5Y983", "MSCI World")], 0,
                              heute=STICHTAG)
    fonds = next(b for b in befunde if "MSCI World" in b.titel)
    assert "nicht durchgeschaut" in fonds.text
    assert "bestandsquelle" in fonds.naechster_schritt.lower()


# --- Reihenfolge ------------------------------------------------------------

def test_fristen_stehen_oben() -> None:
    """Fristen laufen ab, Hinweise koennen warten."""
    befunde = sortiere(
        betriebsbefunde(None, [("IE00X", "Fonds")], 3, heute=STICHTAG)
    )
    assert befunde[0].dringlichkeit is Dringlichkeit.FRIST
    assert befunde[-1].dringlichkeit is Dringlichkeit.HINWEIS


def test_schwellen_sind_einstellbar_und_wirken(ergebnis) -> None:
    """Die Schwelle ist eine Konvention - dieselben Zahlen, andere Befunde."""
    import portfolio_agent.befunde as modul

    vorher = len([b for b in depotbefunde(ergebnis) if b.bereich is Bereich.DEPOT])
    modul.KLUMPEN_SCHWELLE = D("0.60")
    try:
        nachher = len([b for b in depotbefunde(ergebnis) if b.bereich is Bereich.DEPOT])
    finally:
        modul.KLUMPEN_SCHWELLE = KLUMPEN_SCHWELLE
    assert vorher > nachher == 0


# --- Regelwerk --------------------------------------------------------------

def _regeln(ergebnis, **mehr):
    vorgaben = dict(jahr=2026, freibetrag_offen=D(0), topf_aktien=D(0), topf_sonstige=D(0),
                    stichtag=STICHTAG, fonds_gesamt=1, fonds_ohne_quelle=0,
                    faellige_prognosen=0, letzter_fehler=None, heute=STICHTAG)
    vorgaben.update(mehr)
    return {r.schluessel: r for r in regelwerk(ergebnis, **vorgaben)}


def test_das_regelwerk_nennt_auch_was_nicht_anschlaegt(ergebnis) -> None:
    """Ein Befund sagt, was auffaellt; das Regelwerk sagt, was geprueft wurde."""
    regeln = _regeln(ergebnis)
    assert regeln["klumpen"].bestanden is False       # NVIDIA traegt 46 %
    # Der Beispielfonds nennt nur drei Zeilen; 49 % des Depots bleiben offen.
    assert regeln["aufloesung"].bestanden is False and regeln["aufloesung"].wert == 49.0
    assert regeln["schnappschuss"].bestanden is True
    assert regeln["bestandsquellen"].bestanden is True
    assert all(r.name and r.schwelle and r.ist for r in regeln.values())


def test_eine_regel_ohne_ziel_ist_nicht_pruefbar_statt_erfuellt(ergebnis) -> None:
    """Kein gepflegtes Ziel heisst "nicht geprueft", nicht "alles im Lot"."""
    assert _regeln(ergebnis)["ziel"].bestanden is None


def test_das_regelwerk_haelt_dieselben_schwellen_wie_die_befunde(ergebnis) -> None:
    regeln = _regeln(ergebnis)
    assert regeln["klumpen"].grenze == float(KLUMPEN_SCHWELLE * 100)
    befunde = depotbefunde(ergebnis)
    assert any("NVIDIA" in b.titel for b in befunde) == (regeln["klumpen"].bestanden is False)


def test_alter_schnappschuss_reisst_die_regel() -> None:
    regeln = _regeln(None, stichtag=date(2026, 9, 1))
    assert regeln["schnappschuss"].bestanden is False
    assert regeln["schnappschuss"].wert == 9

