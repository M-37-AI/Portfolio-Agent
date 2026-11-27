"""Abweichung von der Zielallokation.

Die Zielallokation kommt von Hand. Sie ist die eine Eingabe, die kein Modell
treffen darf - deshalb wird sie hier nur gelesen und nirgends hergeleitet.

Die Abweichung wird auf den Gesamtwert bezogen, nicht auf den aufgeloesten
Teil. Wer auf den aufgeloesten Teil normiert, rechnet die Zielquoten auf einer
Basis aus, die je nach Datenlage schwankt, und bekommt bei besserer Datenlage
eine andere Abweichung, ohne dass sich das Depot geaendert hat.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from decimal import Decimal

from .verdichtung import Verdichtung


@dataclass
class Abweichungszeile:
    schluessel: str
    ist_gewicht: Decimal
    soll_gewicht: Decimal
    abweichung: Decimal
    abweichung_eur: Decimal
    #: Ohne Sollvorgabe ist die Position nicht zu bewerten, nur zu melden.
    ohne_ziel: bool = False


@dataclass
class Abweichungsbericht:
    achse: str
    gesamtwert_eur: Decimal
    zeilen: list[Abweichungszeile]
    summe_soll: Decimal
    nicht_aufgeloest_gewicht: Decimal
    hinweis: str


def rechne_abweichung(
    verdichtung: Verdichtung,
    zielallokation: Mapping[str, Decimal],
) -> Abweichungsbericht:
    """Stellt Ist- und Sollgewichte gegenueber.

    Positive Abweichung heisst Uebergewicht, negative Untergewicht. Der
    EUR-Betrag ist das, was zum Erreichen der Sollquote zu verschieben waere -
    nicht als Empfehlung, sondern als Groessenordnung.
    """
    gesamtwert = verdichtung.gesamtwert_eur
    ist = {g.schluessel: g.gewicht for g in verdichtung.gruppen}
    zeilen: list[Abweichungszeile] = []

    for schluessel in sorted(set(ist) | set(zielallokation)):
        ist_gewicht = ist.get(schluessel, Decimal(0))
        soll = zielallokation.get(schluessel)
        soll_gewicht = soll if soll is not None else Decimal(0)
        abweichung = ist_gewicht - soll_gewicht
        zeilen.append(
            Abweichungszeile(
                schluessel=schluessel,
                ist_gewicht=ist_gewicht,
                soll_gewicht=soll_gewicht,
                abweichung=abweichung,
                abweichung_eur=abweichung * gesamtwert,
                ohne_ziel=soll is None,
            )
        )

    zeilen.sort(key=lambda z: abs(z.abweichung), reverse=True)
    summe_soll = sum(zielallokation.values(), Decimal(0))
    nicht_aufgeloest = (
        verdichtung.nicht_aufgeloest_eur / gesamtwert if gesamtwert else Decimal(0)
    )

    hinweise = []
    if summe_soll != Decimal(1):
        hinweise.append(
            f"Zielallokation summiert auf {summe_soll:.2%}, nicht auf 100 % - "
            "die Abweichungen sind entsprechend zu lesen"
        )
    if nicht_aufgeloest:
        hinweise.append(
            f"{nicht_aufgeloest:.2%} des Depots sind nicht aufgelöst und daher "
            "in keinem Istgewicht enthalten; die Istquoten sind Untergrenzen"
        )
    ohne_ziel = [z.schluessel for z in zeilen if z.ohne_ziel and z.ist_gewicht]
    if ohne_ziel:
        hinweise.append(
            f"ohne Sollvorgabe im Depot: {', '.join(ohne_ziel[:10])}"
            + (" ..." if len(ohne_ziel) > 10 else "")
        )

    return Abweichungsbericht(
        achse=verdichtung.achse,
        gesamtwert_eur=gesamtwert,
        zeilen=zeilen,
        summe_soll=summe_soll,
        nicht_aufgeloest_gewicht=nicht_aufgeloest,
        hinweis="; ".join(hinweise) if hinweise else "keine Auffälligkeiten",
    )
