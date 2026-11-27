"""Auswertung faelliger Prognosen und die eigene Trefferquote.

Nach Ablauf wird ausgewertet, was daraus geworden ist. Ein Werkzeug, das ueber
die eigene Trefferquote Buch fuehrt, ist der Punkt der Uebung.

Die Auswertung rechnet auf uebergebenen Werten und kennt keine Datenbank.
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
from enum import StrEnum

from .falsifizierbarkeit import Richtung


class Status(StrEnum):
    OFFEN = "offen"
    EINGETROFFEN = "eingetroffen"
    VERFEHLT = "verfehlt"
    NICHT_PRUEFBAR = "nicht_pruefbar"


@dataclass(frozen=True)
class Auswertung:
    status: Status
    istwert: Decimal | None
    schwelle_effektiv: Decimal | None
    begruendung: str


def werte_aus(
    richtung: Richtung,
    istwert: Decimal | None,
    schwelle: Decimal | None = None,
    schwelle_prozent: Decimal | None = None,
    kursstand: Decimal | None = None,
    inklusive: bool = False,
) -> Auswertung:
    """Entscheidet, ob eine Aussage eingetroffen ist.

    Bei Richtungsaussagen ohne festen Wert ist der Kursstand bei Erstellung der
    Bezugspunkt. Fehlt er, ist die Aussage nicht pruefbar - und das wird gesagt,
    nicht geraten.
    """
    if istwert is None:
        return Auswertung(
            Status.NICHT_PRUEFBAR, None, None,
            "Zum Prüfdatum liegt kein Kurs vor. Die Aussage bleibt "
            "unentschieden; als verfehlt zu buchen wäre ebenso falsch wie als "
            "eingetroffen.",
        )

    schwelle_effektiv = schwelle
    if schwelle_effektiv is None:
        if kursstand is None:
            return Auswertung(
                Status.NICHT_PRUEFBAR, istwert, None,
                "Die Aussage bezieht sich auf den Kurs bei Eintragung, der "
                "nicht erfasst ist. Ohne Bezugspunkt ist sie nicht prüfbar.",
            )
        faktor = (
            Decimal(1) + (schwelle_prozent or Decimal(0)) / 100
            if richtung in (Richtung.STEIGT, Richtung.UEBER)
            else Decimal(1) - (schwelle_prozent or Decimal(0)) / 100
        )
        schwelle_effektiv = kursstand * faktor

    if richtung in (Richtung.UNTER, Richtung.FAELLT):
        eingetroffen = istwert <= schwelle_effektiv if inklusive else istwert < schwelle_effektiv
        vergleich = "hoechstens" if inklusive else "unter"
    else:
        eingetroffen = istwert >= schwelle_effektiv if inklusive else istwert > schwelle_effektiv
        vergleich = "mindestens" if inklusive else "über"

    return Auswertung(
        status=Status.EINGETROFFEN if eingetroffen else Status.VERFEHLT,
        istwert=istwert,
        schwelle_effektiv=schwelle_effektiv,
        begruendung=(
            f"Istwert {istwert} liegt "
            f"{'' if eingetroffen else 'nicht '}{vergleich} "
            f"{schwelle_effektiv.quantize(Decimal('0.0001'))}."
        ),
    )


@dataclass
class Trefferbilanz:
    """Bilanz ueber alle ausgewerteten Prognosen."""

    eingetroffen: int = 0
    verfehlt: int = 0
    offen: int = 0
    nicht_pruefbar: int = 0
    abgelehnt: int = 0

    @property
    def ausgewertet(self) -> int:
        return self.eingetroffen + self.verfehlt

    @property
    def trefferquote(self) -> Decimal | None:
        """Anteil eingetroffener an ausgewerteten Prognosen.

        Nicht pruefbare zaehlen nicht mit: sie sind weder Treffer noch
        Fehlschlag. Sie werden aber ausgewiesen, weil eine hohe Zahl davon die
        Trefferquote wertlos macht.
        """
        if not self.ausgewertet:
            return None
        return Decimal(self.eingetroffen) / Decimal(self.ausgewertet)

    @property
    def hinweis(self) -> str:
        teile = []
        if not self.ausgewertet:
            teile.append("Noch keine Prognose ausgewertet - es gibt keine Quote.")
        elif self.ausgewertet < 10:
            teile.append(
                f"Nur {self.ausgewertet} ausgewertete Prognosen. Eine Quote aus "
                "so wenigen Fällen sagt über die Treffsicherheit nichts."
            )
        if self.nicht_pruefbar:
            teile.append(
                f"{self.nicht_pruefbar} Prognose(n) blieben unprüfbar und "
                "zählen nicht in die Quote."
            )
        if self.abgelehnt:
            teile.append(
                f"{self.abgelehnt} Aussage(n) wurden als nicht falsifizierbar "
                "abgelehnt und tauchen in keiner Quote auf."
            )
        return " ".join(teile) if teile else "Die Quote beruht auf ausgewerteten Fällen."
