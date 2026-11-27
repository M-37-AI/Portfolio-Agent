"""Abgeltungsteuer, Soli und Kirchensteuer auf einen Kapitalertrag.

Die Kirchensteuer ist der Grund, warum das kein Dreisatz ist: sie ist als
Sonderausgabe abziehbar, weshalb sie die Bemessungsgrundlage der
Kapitalertragsteuer selbst mindert. Nach § 32d Abs. 1 Satz 3 EStG gilt

    Kapitalertragsteuer = (Ertrag - 4 x anrechenbare Quellensteuer) / (4 + k)

mit k als Kirchensteuersatz. Ohne Kirchensteuer faellt das auf Ertrag / 4
zusammen, also die bekannten 25 %.
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal

from .saetze import Steuersaetze

_CENT = Decimal("0.01")


def _cent(wert: Decimal) -> Decimal:
    return wert.quantize(_CENT, rounding=ROUND_HALF_UP)


@dataclass(frozen=True)
class Steuerbetrag:
    """Aufteilung der Abzuege auf einen steuerpflichtigen Ertrag."""

    bemessungsgrundlage: Decimal
    kapitalertragsteuer: Decimal
    solidaritaetszuschlag: Decimal
    kirchensteuer: Decimal
    angerechnete_quellensteuer: Decimal = Decimal(0)

    @property
    def gesamt(self) -> Decimal:
        return (
            self.kapitalertragsteuer
            + self.solidaritaetszuschlag
            + self.kirchensteuer
        )

    @property
    def netto(self) -> Decimal:
        return self.bemessungsgrundlage - self.gesamt

    @property
    def belastung(self) -> Decimal:
        """Tatsaechlicher Steuersatz auf den Ertrag."""
        if not self.bemessungsgrundlage:
            return Decimal(0)
        return self.gesamt / self.bemessungsgrundlage


def rechne_abgeltungsteuer(
    ertrag: Decimal,
    saetze: Steuersaetze,
    anrechenbare_quellensteuer: Decimal = Decimal(0),
) -> Steuerbetrag:
    """Abzuege auf einen bereits um Freibetrag und Teilfreistellung gekuerzten Ertrag."""
    if ertrag <= 0:
        return Steuerbetrag(Decimal(0), Decimal(0), Decimal(0), Decimal(0))

    k = saetze.kirchensteuer
    if k:
        # Der Kirchensteuersatz wirkt auf die eigene Bemessungsgrundlage
        # zurueck; deshalb der Nenner (4 + k) statt einer glatten Division.
        kest = (ertrag - 4 * anrechenbare_quellensteuer) / (4 + k)
    else:
        kest = ertrag / 4 - anrechenbare_quellensteuer

    kest = max(_cent(kest), Decimal(0))
    kirche = _cent(kest * k)
    soli = _cent(kest * saetze.solidaritaetszuschlag)

    return Steuerbetrag(
        bemessungsgrundlage=_cent(ertrag),
        kapitalertragsteuer=kest,
        solidaritaetszuschlag=soli,
        kirchensteuer=kirche,
        angerechnete_quellensteuer=_cent(anrechenbare_quellensteuer),
    )
