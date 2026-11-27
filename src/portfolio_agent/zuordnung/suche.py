"""Von einem getippten Namen zu dem, was schon bekannt ist.

Wer eine Position durchrechnen will, tippt "Nestlé" oder "Rocket Lab", nicht
"CH0038863350". Eine ISIN nachzuschlagen, um eine Frage zu stellen, ist eine
Huerde vor der Frage.

Gesucht wird in dem, was das Depot ohnehin kennt: die Firmen der Durchschau,
ihre Aliasnamen, und die Wertpapiere samt Fonds. Verglichen wird ueber die
Stammform - dieselbe, mit der die Zuordnung Bestandszeilen auf Firmen
abbildet. "Rocket Lab Corp", "ROCKET LAB CORPORATION" und "rocket lab" haben
dieselbe, und deshalb findet der eine den anderen.

**Was hier nicht passiert: raten.** Wer nichts trifft, bekommt nichts
zurueck, und die Simulation rechnet dann mit dem, was von Hand eingetragen
wurde. Eine Firma zu erfinden, die zufaellig aehnlich heisst, waere schlimmer
als ein leeres Feld - die Rechnung sieht danach genauso aus, ist aber falsch.

Rein: kein Netz, keine Datenbank. Die Kandidaten kommen als Argument herein.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from .normalisierung import stammform
from .namenssuche import namen_passen


@dataclass(frozen=True)
class Fund:
    """Ein Treffer, mit allem, was ihn belegt."""

    name: str
    #: "firma" oder "wertpapier" - woher der Name stammt.
    herkunft: str
    firmen_id: str | None = None
    isin: str | None = None
    art: str | None = None
    #: Wie gut: 0 = Stammform gleich, 1 = Praefix, 2 = Teilzeichenkette.
    guete: int = 2

    @property
    def genau(self) -> bool:
        return self.guete == 0


def finde(begriff: str, kandidaten: list[dict[str, Any]],
          hoechstzahl: int = 8) -> list[Fund]:
    """Die besten Treffer zu einem getippten Namen, beste zuerst.

    Drei Stufen, in dieser Reihenfolge:

    1. Gleiche Stammform - "Rocket Lab Corp" trifft "ROCKET LAB".
    2. Praefix in beide Richtungen, nach der Regel der Namenssuche: ein
       einzelnes Wort muss ganz sein, mehrere Woerter nicht.
    3. Enthaltene Zeichenkette, damit auch ein Tippanfang etwas findet -
       "rock" zeigt Rocket Lab, ohne dass es als Treffer gilt.

    >>> kandidaten = [{"name": "Rocket Lab", "herkunft": "firma", "firmen_id": "rl"}]
    >>> finde("rocket lab corp", kandidaten)[0].firmen_id
    'rl'
    >>> finde("rock", kandidaten)[0].guete
    2
    >>> finde("Nestlé", kandidaten)
    []
    """
    gesucht = stammform(begriff or "")
    roh = (begriff or "").strip().casefold()
    if not gesucht and not roh:
        return []

    gefunden: list[Fund] = []
    for kandidat in kandidaten:
        name = kandidat.get("name") or ""
        if not name:
            continue
        stamm = stammform(name)
        if gesucht and stamm == gesucht:
            guete = 0
        elif gesucht and namen_passen(stamm, gesucht):
            guete = 1
        elif len(roh) >= 3 and roh in name.casefold():
            guete = 2
        else:
            continue
        gefunden.append(Fund(
            name=name, herkunft=kandidat.get("herkunft") or "firma",
            firmen_id=kandidat.get("firmen_id"), isin=kandidat.get("isin"),
            art=kandidat.get("art"), guete=guete,
        ))

    # Dieselbe Firma kann als Firma und als Wertpapier auftauchen. Der Eintrag
    # mit ISIN gewinnt: an ihm haengen Beta und, bei einem Fonds, der Bestand.
    beste: dict[str, Fund] = {}
    for fund in gefunden:
        schluessel = fund.firmen_id or fund.isin or fund.name.casefold()
        vorhanden = beste.get(schluessel)
        if vorhanden is None or _besser(fund, vorhanden):
            beste[schluessel] = fund

    return sorted(beste.values(),
                  key=lambda f: (f.guete, f.isin is None, len(f.name)))[:hoechstzahl]


def _besser(neu: Fund, alt: Fund) -> bool:
    if neu.guete != alt.guete:
        return neu.guete < alt.guete
    return alt.isin is None and neu.isin is not None


def eindeutig(treffer: list[Fund]) -> Fund | None:
    """Der eine Treffer, wenn es einen gibt - sonst nichts.

    Eindeutig heisst: genau ein Treffer, oder genau ein genauer Treffer unter
    mehreren. Zwei gleich gute Namen ergeben keine Auswahl, sondern eine
    Rueckfrage; eine davon zu nehmen waere geraten.

    >>> from dataclasses import replace
    >>> a = Fund("Rocket Lab", "firma", guete=0)
    >>> b = Fund("Rocket Lab USA", "firma", guete=1)
    >>> eindeutig([a, b]).name
    'Rocket Lab'
    >>> eindeutig([replace(a, guete=1), b]) is None
    True
    """
    if not treffer:
        return None
    if len(treffer) == 1:
        return treffer[0]
    genaue = [t for t in treffer if t.genau]
    if len(genaue) == 1:
        return genaue[0]
    return None
