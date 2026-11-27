"""Steuersaetze und Freibetraege - geladen, nicht einprogrammiert.

Saetze und Freibetraege stehen mit Gueltigkeitszeitraum in der Datenbank. Ein
Satz als Konstante im Code haelt bis zum naechsten Jahressteuergesetz; danach
rechnet er still falsch weiter, und niemand sieht es an den Zahlen.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal


class Steuerparameterfehlt(Exception):
    """Ein gebrauchter Parameter ist fuer den Stichtag nicht hinterlegt."""


@dataclass(frozen=True)
class Steuersaetze:
    """Alle Groessen, die eine Steuerrechnung braucht, zu einem Stichtag."""

    stichtag: date
    kapitalertragsteuer: Decimal
    solidaritaetszuschlag: Decimal
    kirchensteuer: Decimal
    sparerpauschbetrag: Decimal
    veranlagung: str = "einzel"
    teilfreistellung: dict[str, Decimal] = field(default_factory=dict)
    basiszins: dict[int, Decimal] = field(default_factory=dict)
    vorabpauschale_faktor: Decimal = Decimal("0.7")

    def teilfreistellungssatz(self, art: str | None) -> Decimal:
        """Teilfreistellung nach Fondsart; ohne Angabe null.

        Eine unbekannte Fondsart bekommt keine Teilfreistellung. Das rechnet zu
        hoch statt zu niedrig - der Fehler faellt beim Vergleich mit der
        Abrechnung auf, statt eine zu niedrige Steuer vorzuspiegeln.
        """
        return self.teilfreistellung.get(art or "keine", Decimal(0))

    def basiszins_fuer(self, jahr: int) -> Decimal:
        zins = self.basiszins.get(jahr)
        if zins is None:
            raise Steuerparameterfehlt(
                f"Basiszins für {jahr} ist nicht hinterlegt. Er wird jährlich "
                "vom Bundesministerium der Finanzen veröffentlicht und gehört "
                "als Parameter 'basiszins_{jahr}' in die Tabelle "
                "steuerparameter. Ohne ihn gibt es keine Vorabpauschale - eine "
                "geratene wäre schlimmer als keine."
            )
        return zins
