"""Datentypen der Durchschau.

Alle Betraege sind Decimal. Gleitkommazahlen haben in einer Rechenschicht, die
deterministisch sein soll, nichts verloren: 0.1 + 0.2 ist dort nicht 0.3, und
genau solche Abweichungen wuerden als Fondsrest erscheinen.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal
from enum import StrEnum


class Restgrund(StrEnum):
    """Warum ein Teil des Depots nicht auf Firmen aufgeloest werden konnte."""

    SWAPBASIERT = "swapbasiert"
    BESTAND_FEHLT = "bestand_fehlt"
    FONDSREST = "fondsrest"
    KASSE = "kasse"
    DERIVAT = "derivat"
    SICHERHEIT = "sicherheit"
    SONSTIGES = "sonstiges"
    UNBEKANNTE_FIRMA = "unbekannte_firma"
    UEBERDECKUNG = "ueberdeckung"


@dataclass(frozen=True)
class Fondszeile:
    """Eine Zeile aus der Bestandsdatei eines Emittenten."""

    rohtext_name: str
    gewicht: Decimal
    firmen_id: str | None = None
    topf: str | None = None
    sicher: bool = True
    zuordnungsart: str = "unbekannt"


@dataclass(frozen=True)
class Fondsbestand:
    """Die veroeffentlichte Zusammensetzung eines Fonds zu einem Stichtag."""

    fonds_isin: str
    stichtag: date
    zeilen: tuple[Fondszeile, ...]
    quelle: str = "emittent"

    @property
    def summe_gewichte(self) -> Decimal:
        return sum((z.gewicht for z in self.zeilen), Decimal(0))


@dataclass(frozen=True)
class Depotposition:
    """Eine Position im eigenen Depot."""

    isin: str
    rohtext_name: str
    wert_eur: Decimal
    art: str = "aktie"
    firmen_id: str | None = None
    replikationsart: str | None = None
    index_name: str | None = None
    topf: str | None = None


@dataclass(frozen=True)
class Beitrag:
    """Woher ein Teil eines Klumpens stammt."""

    quelle_isin: str
    quelle_name: str
    wert_eur: Decimal
    gewicht_in_quelle: Decimal | None = None
    ueber_index: bool = False
    sicher: bool = True
    #: Wie die Firma zu diesem Beitrag gefunden wurde. Wandert bis in die
    #: Auswertung durch, damit sich beziffern laesst, wieviel des Depots auf
    #: einer ISIN steht und wieviel auf einem Namensvergleich.
    zuordnungsart: str = "unbekannt"


@dataclass
class Klumpen:
    """Das effektive Engagement in einer Firma ueber alle Quellen hinweg."""

    schluessel: str
    bezeichnung: str
    wert_eur: Decimal = Decimal(0)
    beitraege: list[Beitrag] = field(default_factory=list)

    @property
    def unsicher(self) -> bool:
        """Wahr, sobald ein Beitrag aus einer unscharfen Zuordnung stammt."""
        return any(not b.sicher for b in self.beitraege)

    @property
    def quellenzahl(self) -> int:
        return len({b.quelle_isin for b in self.beitraege})


@dataclass
class Restposten:
    """Ein Teil des Depots, der bewusst nicht auf Firmen verteilt wurde."""

    grund: Restgrund
    bezeichnung: str
    wert_eur: Decimal
    isin: str | None = None
    erlaeuterung: str = ""


@dataclass
class Durchschauergebnis:
    stichtag: date
    gesamtwert_eur: Decimal
    klumpen: list[Klumpen]
    rest: list[Restposten]

    @property
    def aufgeloest_eur(self) -> Decimal:
        return sum((k.wert_eur for k in self.klumpen), Decimal(0))

    @property
    def nicht_aufgeloest_eur(self) -> Decimal:
        return sum((r.wert_eur for r in self.rest), Decimal(0))

    @property
    def aufloesungsquote(self) -> Decimal:
        if not self.gesamtwert_eur:
            return Decimal(0)
        return self.aufgeloest_eur / self.gesamtwert_eur

    def gewicht(self, klumpen: Klumpen) -> Decimal:
        if not self.gesamtwert_eur:
            return Decimal(0)
        return klumpen.wert_eur / self.gesamtwert_eur

    @property
    def geht_auf(self) -> bool:
        """Aufgeloest plus nicht aufgeloest muss den Gesamtwert ergeben.

        Das ist die Ehrlichkeitsprobe des ganzen Moduls. Eine Durchschau, die
        immer aufgeht, luegt - aber eine, deren Teile sich nicht zum Ganzen
        addieren, rechnet falsch.
        """
        return self.aufgeloest_eur + self.nicht_aufgeloest_eur == self.gesamtwert_eur
