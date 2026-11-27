"""Aufbereitung von Rechenergebnissen fuer die Ausgabe an das Modell.

Gerechnet wird mit Decimal, ausgegeben wird gerundet. Die Rundung passiert
ausschliesslich hier, an der Aussenkante - damit keine Zwischenrechnung auf
gerundeten Werten weiterarbeitet.
"""

from __future__ import annotations

from decimal import ROUND_HALF_UP, Decimal

_EUR = Decimal("0.01")
_QUOTE = Decimal("0.000001")


def eur(wert: Decimal | int | float | None) -> float | None:
    """Betrag auf Cent gerundet."""
    if wert is None:
        return None
    return float(Decimal(wert).quantize(_EUR, rounding=ROUND_HALF_UP))


def quote(wert: Decimal | int | float | None) -> float | None:
    """Anteil als Dezimalzahl (0.144 = 14,4 %), auf sechs Stellen gerundet."""
    if wert is None:
        return None
    return float(Decimal(wert).quantize(_QUOTE, rounding=ROUND_HALF_UP))


def prozent(wert: Decimal | int | float | None, stellen: int = 2) -> str:
    """Anteil als lesbarer Prozenttext - fuer Hinweise, nicht zum Weiterrechnen."""
    if wert is None:
        return "unbekannt"
    return f"{Decimal(wert) * 100:.{stellen}f} %".replace(".", ",")


def deutsch(wert: Decimal | int | float | None, stellen: int = 2) -> str:
    """Zahl in deutscher Schreibweise: Punkt als Tausender, Komma als Dezimal."""
    if wert is None:
        return "unbekannt"
    text = f"{Decimal(wert):,.{stellen}f}"
    # Ueber einen Platzhalter, sonst zerlegt der zweite Austausch den ersten.
    return text.replace(",", "\x00").replace(".", ",").replace("\x00", ".")
