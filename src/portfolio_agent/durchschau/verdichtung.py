"""Verdichtung der Durchschau auf Sektor, Land oder Waehrung.

Wo die Klassifikation fehlt, wird das gesagt statt eine Null ausgegeben. Eine
Firma ohne Sektor unter "Sonstige" zu buchen erzeugt einen Sektor, den es nicht
gibt; sie wegzulassen verschiebt alle uebrigen Quoten nach oben.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from decimal import Decimal

from .modelle import Durchschauergebnis

ACHSEN = ("firma", "sektor", "groessenklasse", "land", "waehrung")

#: Eigener Schluessel, damit fehlende Klassifikation als Menge sichtbar bleibt
#: und nicht als Sektor durchgeht.
OHNE_ANGABE = "(nicht klassifiziert)"


@dataclass
class Gruppe:
    schluessel: str
    wert_eur: Decimal = Decimal(0)
    gewicht: Decimal = Decimal(0)
    firmen: list[str] = field(default_factory=list)
    unsicher: bool = False


@dataclass
class Verdichtung:
    achse: str
    gesamtwert_eur: Decimal
    gruppen: list[Gruppe]
    nicht_aufgeloest_eur: Decimal
    ohne_klassifikation_eur: Decimal
    #: Woher die verwendeten Klassifikationen stammen. Mehr als eine Quelle
    #: heisst: die Gruppen sind nicht vergleichbar.
    quellen: tuple[str, ...]
    hinweis: str


def verdichte(
    ergebnis: Durchschauergebnis,
    achse: str,
    klassifikationen: Mapping[str, Mapping[str, str | None]] | None = None,
) -> Verdichtung:
    """Fasst die Klumpen entlang einer Achse zusammen."""
    if achse not in ACHSEN:
        raise ValueError(f"Achse {achse!r} unbekannt; erlaubt: {', '.join(ACHSEN)}")

    merkmale = klassifikationen or {}
    gruppen: dict[str, Gruppe] = {}
    ohne_angabe = Decimal(0)
    quellen: set[str] = set()

    for klumpen in ergebnis.klumpen:
        if achse == "firma":
            schluessel = klumpen.bezeichnung
        else:
            eintrag = merkmale.get(klumpen.schluessel) or {}
            schluessel = eintrag.get(achse) or OHNE_ANGABE
            if schluessel == OHNE_ANGABE:
                ohne_angabe += klumpen.wert_eur
            elif eintrag.get("quelle"):
                quellen.add(str(eintrag["quelle"]))

        gruppe = gruppen.setdefault(schluessel, Gruppe(schluessel=schluessel))
        gruppe.wert_eur += klumpen.wert_eur
        gruppe.firmen.append(klumpen.bezeichnung)
        gruppe.unsicher = gruppe.unsicher or klumpen.unsicher

    if ergebnis.gesamtwert_eur:
        for gruppe in gruppen.values():
            gruppe.gewicht = gruppe.wert_eur / ergebnis.gesamtwert_eur

    nicht_aufgeloest = ergebnis.nicht_aufgeloest_eur
    teile = [
        f"{nicht_aufgeloest / ergebnis.gesamtwert_eur:.2%} des Depots konnten nicht "
        "auf Firmen aufgelöst werden und sind in keiner Gruppe enthalten"
        if ergebnis.gesamtwert_eur
        else "Depotwert ist null"
    ]
    if ohne_angabe:
        teile.append(
            f"{ohne_angabe / ergebnis.gesamtwert_eur:.2%} entfallen auf Firmen ohne "
            f"hinterlegte Angabe zur Achse {achse!r} und stehen unter {OHNE_ANGABE!r}"
        )
    if len(quellen) > 1:
        # Zwei Quellen benennen dieselbe Sache verschieden: der Broker sagt
        # "Computer & Netzwerk", der Emittent "IT". Summiert man beides, entsteht
        # eine Aufteilung, die keine der beiden Einteilungen wiedergibt.
        teile.append(
            f"die Klassifikation stammt aus mehreren Quellen ({', '.join(sorted(quellen))}), "
            "deren Benennungen sich nicht decken - gleichartige Gruppen können "
            "deshalb getrennt erscheinen und sind nicht ohne Weiteres addierbar"
        )

    return Verdichtung(
        achse=achse,
        gesamtwert_eur=ergebnis.gesamtwert_eur,
        gruppen=sorted(gruppen.values(), key=lambda g: g.wert_eur, reverse=True),
        nicht_aufgeloest_eur=nicht_aufgeloest,
        ohne_klassifikation_eur=ohne_angabe,
        quellen=tuple(sorted(quellen)),
        hinweis="; ".join(teile),
    )
