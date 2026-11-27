"""Der Firmenindex: die kanonische Einheit der Analyse.

Die kanonische Einheit ist die Firma, nicht das Wertpapier. Alphabet A und
Alphabet C sind zwei ISINs und ein Klumpenrisiko; wer auf ISIN-Ebene
aggregiert, misst genau das falsch, worum es geht.

Der Index ist eine reine Datenstruktur. Er wird aus einer Liste uebergeben und
weiss nichts von Postgres - deshalb laesst sich die Zuordnung ohne Datenbank
pruefen.
"""

from __future__ import annotations

import re
from collections import defaultdict
from dataclasses import dataclass, field

from .normalisierung import praefixe, stammform

_ISIN_MUSTER = re.compile(r"^[A-Z]{2}[A-Z0-9]{9}\d$")


def ist_isin(text: str | None) -> bool:
    """Prueft die Form einer ISIN (ohne Pruefziffernrechnung)."""
    return bool(text and _ISIN_MUSTER.match(text.strip().upper()))


@dataclass(frozen=True)
class Firma:
    """Ein Unternehmen - ueber alle Gattungen und Notierungen hinweg."""

    firmen_id: str
    name: str
    isins: frozenset[str] = frozenset()
    # Weitere belegte Schreibweisen. Sie kosten nichts und ersparen der
    # unscharfen Suche die Arbeit.
    aliasse: frozenset[str] = frozenset()
    sektor: str | None = None
    land: str | None = None
    waehrung: str | None = None


@dataclass
class FirmenIndex:
    """Nachschlagewerk ueber ISIN, Stammform und Namenspraefix."""

    firmen: list[Firma]
    _nach_id: dict[str, Firma] = field(default_factory=dict, init=False)
    _nach_isin: dict[str, str] = field(default_factory=dict, init=False)
    _nach_stamm: dict[str, set[str]] = field(default_factory=dict, init=False)
    _nach_praefix: dict[str, set[str]] = field(default_factory=dict, init=False)

    def __post_init__(self) -> None:
        nach_stamm: dict[str, set[str]] = defaultdict(set)
        nach_praefix: dict[str, set[str]] = defaultdict(set)

        for firma in self.firmen:
            self._nach_id[firma.firmen_id] = firma
            for isin in firma.isins:
                self._nach_isin[isin.strip().upper()] = firma.firmen_id

            for schreibweise in (firma.name, *firma.aliasse):
                stamm = stammform(schreibweise)
                if not stamm:
                    continue
                nach_stamm[stamm].add(firma.firmen_id)
                # Jeder Praefix wird vermerkt, damit eine gekuerzte Anfrage
                # ("NVIDIA") einen laengeren Indexeintrag ("NVIDIA CORPORATION
                # HOLDINGS") noch findet.
                for praefix in praefixe(stamm):
                    nach_praefix[praefix].add(firma.firmen_id)

        self._nach_stamm = dict(nach_stamm)
        self._nach_praefix = dict(nach_praefix)

    def firma(self, firmen_id: str) -> Firma | None:
        return self._nach_id.get(firmen_id)

    def per_isin(self, isin: str) -> str | None:
        return self._nach_isin.get(isin.strip().upper()) if isin else None

    def per_stammform(self, stamm: str) -> str | None:
        """Eindeutiger Treffer auf die volle Stammform, sonst None."""
        treffer = self._nach_stamm.get(stamm)
        return next(iter(treffer)) if treffer and len(treffer) == 1 else None

    def per_praefix(self, praefix: str) -> str | None:
        """Eindeutiger Treffer, bei dem die Anfrage Praefix eines Namens ist.

        Mehrdeutige Praefixe werden verworfen statt geraten: wenn "APPLE" auf
        zwei Firmen zeigt, ist das keine Zuordnung, sondern eine Muenze.
        """
        treffer = self._nach_praefix.get(praefix)
        return next(iter(treffer)) if treffer and len(treffer) == 1 else None

    @property
    def stammformen(self) -> list[str]:
        return list(self._nach_stamm)
