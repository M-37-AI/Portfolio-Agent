"""Wertentwicklung einer Position: was sie gekostet hat und was sie wert ist.

Der Einstand kommt aus der FIFO-Lage, nicht aus einem Durchschnittskurs: es
sind dieselben Anschaffungskosten, die auch ein Verkauf ansetzen wuerde. Damit
sagt der Buchgewinn dasselbe wie die Steuerrechnung, und nicht ungefaehr
dasselbe.

Zwei Dinge werden getrennt gehalten, weil sie verschiedene Fragen beantworten:

* Der **Buchgewinn** ist die Differenz zwischen heutigem Wert und Einstand der
  noch gehaltenen Stuecke. Er ist nicht realisiert.
* **Dividenden** sind geflossen. Sie mit dem Buchgewinn zu verrechnen ergibt
  die Gesamtwirkung der Position, verwischt aber, was davon schon auf dem
  Konto liegt - deshalb steht beides einzeln und die Summe daneben.

Wo die Kaufhistorie nicht zur gehaltenen Stueckzahl passt, gibt es keinen
Einstand. Dann wird nichts ausgegeben statt einer Zahl, die plausibel aussieht
und falsch ist.

Das Modul rechnet auf uebergebenen Werten und kennt keine Datenbank.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from decimal import ROUND_HALF_UP, Decimal

from .darstellung import deutsch
from .steuer.fifo import Fifolage

_CENT = Decimal("0.01")

#: Abweichung zwischen erfasster Historie und gehaltener Stueckzahl, ab der
#: der Einstand nicht mehr taugt. Bruchstuecke aus Sparplaenen erzeugen
#: Rundungsreste im zehntausendstel Bereich; alles darueber ist eine Luecke.
_STUECK_TOLERANZ = Decimal("0.0001")


def _cent(wert: Decimal) -> Decimal:
    return wert.quantize(_CENT, rounding=ROUND_HALF_UP)


@dataclass
class Wertentwicklung:
    """Was eine Position gekostet hat, was sie wert ist, was dazwischen liegt."""

    isin: str
    stueck: Decimal
    wert_eur: Decimal
    dividenden_eur: Decimal = Decimal(0)
    einstand_eur: Decimal | None = None
    #: Wahr, wenn die erfasste Kaufhistorie die gehaltene Stueckzahl deckt.
    einstand_belastbar: bool = True
    warnungen: list[str] = field(default_factory=list)

    @property
    def einstandskurs(self) -> Decimal | None:
        if self.einstand_eur is None or not self.stueck:
            return None
        return self.einstand_eur / self.stueck

    @property
    def buchgewinn_eur(self) -> Decimal | None:
        """Nicht realisiert: Wert minus Einstand der noch gehaltenen Stuecke."""
        if self.einstand_eur is None:
            return None
        return _cent(self.wert_eur - self.einstand_eur)

    @property
    def buchgewinn_quote(self) -> Decimal | None:
        if self.einstand_eur is None or not self.einstand_eur:
            return None
        return (self.wert_eur - self.einstand_eur) / self.einstand_eur

    @property
    def gesamt_eur(self) -> Decimal | None:
        """Buchgewinn plus geflossene Dividenden."""
        gewinn = self.buchgewinn_eur
        return None if gewinn is None else _cent(gewinn + self.dividenden_eur)


def rechne_wertentwicklung(
    isin: str,
    lage: Fifolage,
    stueck_im_bestand: Decimal,
    wert_eur: Decimal,
    dividenden_eur: Decimal = Decimal(0),
) -> Wertentwicklung:
    """Stellt Einstand und heutigen Wert einer Position gegenueber.

    ``lage`` ist die FIFO-Lage aus den erfassten Buchungen, ``stueck_im_bestand``
    die Stueckzahl aus dem Depotauszug. Weichen beide voneinander ab, fehlen
    Buchungen - und dann ist jeder Einstand geraten.
    """
    entwicklung = Wertentwicklung(
        isin=isin,
        stueck=stueck_im_bestand,
        wert_eur=wert_eur,
        dividenden_eur=dividenden_eur,
        warnungen=list(lage.warnungen),
    )

    if not lage.tranchen:
        entwicklung.einstand_belastbar = False
        entwicklung.warnungen.append(
            "Keine Kaufbuchungen erfasst - ohne Anschaffungskosten lässt sich "
            "kein Einstand und damit kein Gewinn ausweisen."
        )
        return entwicklung

    abweichung = abs(lage.stueck - stueck_im_bestand)
    if abweichung > _STUECK_TOLERANZ:
        entwicklung.einstand_belastbar = False
        entwicklung.warnungen.append(
            f"Die erfassten Buchungen ergeben {deutsch(lage.stueck, 4)} Stück, "
            f"im Depot liegen {deutsch(stueck_im_bestand, 4)} Stück. Ein "
            "Einstand daraus wäre geraten. Übliche Ursachen: Käufe vor dem "
            "Anfang der Zeitleiste des Brokers, ein Aktiensplit, oder ein "
            "Depotübertrag."
        )
        return entwicklung

    entwicklung.einstand_eur = _cent(lage.anschaffungskosten)
    return entwicklung
