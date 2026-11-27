"""Vorabpauschale nach § 18 InvStG.

Der Posten, der zum Jahreswechsel faellig wird und den man im Dezember noch
beeinflussen kann - deshalb steht er hier und nicht in einer Jahresauswertung.

    Basisertrag      = Ruecknahmepreis am Jahresanfang x Basiszins x 0,7
    Vorabpauschale   = Basisertrag - Ausschuettungen des Jahres
    hoechstens jedoch die Wertsteigerung des Jahres
    im Erwerbsjahr gemindert um 1/12 je vollem Monat vor dem Erwerbsmonat

Ist der Basiszins null oder negativ, faellt keine Vorabpauschale an. Das war in
den Jahren 2021 und 2022 der Fall und ist kein Sonderfall, sondern Rechtslage.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from decimal import ROUND_HALF_UP, Decimal

from .saetze import Steuersaetze

_CENT = Decimal("0.01")


def _cent(wert: Decimal) -> Decimal:
    return wert.quantize(_CENT, rounding=ROUND_HALF_UP)


@dataclass
class Vorabpauschalenrechnung:
    isin: str
    jahr: int
    stueck: Decimal
    preis_anfang: Decimal
    preis_ende: Decimal
    basiszins: Decimal
    basisertrag: Decimal
    wertsteigerung: Decimal
    ausschuettung: Decimal
    #: Monate, um die im Erwerbsjahr zu kuerzen ist.
    gekuerzte_monate: int
    betrag: Decimal
    teilfreistellungssatz: Decimal
    teilfreistellung_eur: Decimal
    steuerpflichtig: Decimal
    begruendung: str


def rechne_vorabpauschale(
    isin: str,
    jahr: int,
    stueck: Decimal,
    preis_anfang: Decimal,
    preis_ende: Decimal,
    saetze: Steuersaetze,
    ausschuettung: Decimal = Decimal(0),
    teilfreistellung_art: str | None = None,
    erwerbsdatum: date | None = None,
) -> Vorabpauschalenrechnung:
    """Rechnet die Vorabpauschale eines Fonds fuer ein Kalenderjahr."""
    zins = saetze.basiszins_fuer(jahr)

    basisertrag = preis_anfang * zins * saetze.vorabpauschale_faktor * stueck
    wertsteigerung = max(Decimal(0), (preis_ende - preis_anfang) * stueck)

    # Im Erwerbsjahr faellt fuer jeden vollen Monat vor dem Erwerbsmonat ein
    # Zwoelftel weg (§ 18 Abs. 4 InvStG).
    gekuerzte_monate = 0
    if erwerbsdatum and erwerbsdatum.year == jahr:
        gekuerzte_monate = erwerbsdatum.month - 1

    if zins <= 0:
        betrag = Decimal(0)
        begruendung = (
            f"Basiszins {jahr} beträgt {zins:.4%} und ist nicht positiv - "
            "es fällt keine Vorabpauschale an."
        )
    else:
        betrag = max(Decimal(0), basisertrag - ausschuettung)
        gedeckelt = min(betrag, wertsteigerung)
        teile = [
            f"Basisertrag {_cent(basisertrag)} EUR "
            f"({_cent(preis_anfang)} x {zins:.4%} x {saetze.vorabpauschale_faktor} "
            f"x {stueck} Stück)"
        ]
        if ausschuettung:
            teile.append(f"abzüglich Ausschüttungen {_cent(ausschuettung)} EUR")
        if gedeckelt < betrag:
            teile.append(
                f"gedeckelt auf die Wertsteigerung des Jahres "
                f"{_cent(wertsteigerung)} EUR"
            )
        betrag = gedeckelt
        if gekuerzte_monate:
            betrag = betrag * (12 - gekuerzte_monate) / 12
            teile.append(
                f"im Erwerbsjahr gekürzt um {gekuerzte_monate}/12 "
                f"(Erwerb im {erwerbsdatum.month}. Monat)"
            )
        begruendung = "; ".join(teile)

    betrag = _cent(betrag)
    satz = saetze.teilfreistellungssatz(teilfreistellung_art)
    freigestellt = _cent(betrag * satz)

    return Vorabpauschalenrechnung(
        isin=isin,
        jahr=jahr,
        stueck=stueck,
        preis_anfang=preis_anfang,
        preis_ende=preis_ende,
        basiszins=zins,
        basisertrag=_cent(basisertrag),
        wertsteigerung=_cent(wertsteigerung),
        ausschuettung=_cent(ausschuettung),
        gekuerzte_monate=gekuerzte_monate,
        betrag=betrag,
        teilfreistellungssatz=satz,
        teilfreistellung_eur=freigestellt,
        steuerpflichtig=_cent(betrag - freigestellt),
        begruendung=begruendung,
    )
