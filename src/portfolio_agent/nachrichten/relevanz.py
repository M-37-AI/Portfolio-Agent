"""Ob eine Meldung die Firma meint, nach der gesucht wurde.

Eine Suche nach "Arqit Quantum" bringt bei Google News auch "Quantum eMotion"
- die Suche ist unscharf, und das ist dort richtig, hier aber nicht. Eine
Meldung, die unter einer Firma steht, muss die Firma nennen. Sonst behauptet
die Zuordnung etwas, was der Text nicht hergibt.

Die Pruefung ist deshalb wortgenau und bewusst streng. Sie verwirft lieber
eine echte Meldung, in der die Firma nur mit ihrem Kuerzel steht, als dass sie
eine fremde durchlaesst - eine fehlende Meldung faellt nicht auf, eine
falsche schon, und sie kostet das Vertrauen in alle anderen.

Kein Netz, kein Zustand.
"""

from __future__ import annotations

import re

from ..zuordnung.normalisierung import RECHTSFORMEN

#: Woerter, die als erstes Wort eines Firmennamens nichts eingrenzen. "Rocket"
#: allein trifft jede Rakete, "Drone" jede Drohne. Steht ein solches Wort
#: vorn, muss die Meldung die ersten beiden Woerter nennen.
GENERISCH: frozenset[str] = frozenset({
    "AIR", "AMERICAN", "BIG", "BLUE", "CAPITAL", "COMPUTING", "DIGITAL",
    "DRONE", "ENERGY", "FIRST", "GENERAL", "GLOBAL", "GOLD", "GREEN",
    "GROUP", "INTERNATIONAL", "LAB", "LABS", "METALS", "MINING", "NATIONAL",
    "NEW", "OIL", "ONE", "POWER", "QUANTUM", "RED", "ROCKET", "SILVER",
    "SOLAR", "SPACE", "STAR", "SUN", "SYSTEMS", "TRUST", "UNITED", "WATER",
})

_GATTUNG = re.compile(r"\s*\((?:[A-Z]|ADR|ADS|NEW|OLD)\)\s*$", re.IGNORECASE)
_KEIN_WORT = re.compile(r"[^0-9A-Za-zÄÖÜäöüß]+")


def suchname(name: str) -> str:
    """Der Name, wie man ihn in eine Suche tippt.

    Weg mit Gattung und Rechtsform: "Coinbase Global (A)" wird zu
    "Coinbase Global", "Drone Volt Saca" zu "Drone Volt". Die Schreibung
    bleibt, wie sie ist - gesucht wird bei einem Dienst, der Gross- und
    Kleinschreibung ohnehin nicht unterscheidet, und angezeigt wird der Name
    nirgends in dieser Form.
    """
    ohne_gattung = _GATTUNG.sub("", name.strip())
    woerter = ohne_gattung.split()
    while len(woerter) > 1 and _schluessel(woerter[-1]) in RECHTSFORMEN:
        woerter.pop()
    return " ".join(woerter) or name.strip()


def _schluessel(wort: str) -> str:
    return _KEIN_WORT.sub("", wort).upper()


def _woerter(text: str) -> list[str]:
    return [w for w in (_schluessel(t) for t in _KEIN_WORT.split(text)) if w]


def kennwort(name: str) -> str:
    """Das Stueck des Namens, das eine Meldung nennen muss.

    In Schlagzeilen steht "Keysight", nicht "Keysight Technologies", und
    "Coinbase", nicht "Coinbase Global". Verlangt wird deshalb das erste
    Wort - es sei denn, es ist eines, das nichts eingrenzt (siehe
    GENERISCH), dann die ersten beiden. Ein Initial wie das "B." in
    "B. Riley" bleibt an seinem Nachbarn haengen, allein waere es kein Wort.
    """
    woerter = _woerter(suchname(name))
    if not woerter:
        return ""
    kern: list[str] = []
    for wort in woerter:
        kern.append(wort)
        if len(wort) >= 3:
            break
    if kern[-1] in GENERISCH and len(woerter) > len(kern):
        kern.append(woerter[len(kern)])
    return " ".join(kern)


def nennt_firma(text: str | None, name: str) -> bool:
    """Steht das Kennwort der Firma als eigenes Wort im Text?

    Als eigenes Wort, nicht als Teil eines anderen: "Spire" steckt in
    "inspired", "IBM" in nichts Gewoehnlichem - aber die Regel muss fuer
    beide gelten. Bindestriche und Anhaengsel wie "Rocket Lab-Aktie" trennen
    Woerter und schaden deshalb nicht.
    """
    if not text:
        return False
    gesucht = kennwort(name)
    if not gesucht:
        return False
    vorhanden = " ".join(_woerter(text))
    return f" {gesucht} " in f" {vorhanden} "
