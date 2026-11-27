"""Konzentration und Ergebnisbeitrag - die zwei Fragen vor der Rendite.

Ein Depotauszug beantwortet keine davon:

* **Konzentration.** Die Anzahl der Namen sagt nichts. Ein Depot aus 181 Firmen,
  von denen eine 23 % traegt, ist konzentrierter als eines aus zwanzig
  gleichgewichteten. Die effektive Anzahl (Kehrwert des Herfindahl-Index) sagt,
  wieviele gleich grosse Positionen dieselbe Streuung ergaeben.
* **Beitrag.** Nicht die Rendite je Position, sondern ihr Anteil am Ergebnis.
  Eine 5-Prozent-Position mit +100 % bewegt weniger als eine 25-Prozent-Position
  mit +30 %. Die Beitraege addieren sich zur Gesamtrendite - das ist ihre Probe.

Das Modul rechnet auf uebergebenen Werten und kennt keine Datenbank.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from decimal import Decimal


@dataclass
class Konzentration:
    """Wie stark sich das Gewicht auf wenige Namen buendelt."""

    anzahl: int
    groesste: Decimal
    top_fuenf: Decimal
    top_zehn: Decimal
    herfindahl: Decimal
    #: Kehrwert des Herfindahl-Index: so viele gleich grosse Positionen
    #: ergaeben dieselbe Streuung. Die anschaulichere der beiden Zahlen.
    effektive_anzahl: Decimal


def rechne_konzentration(gewichte: list[Decimal]) -> Konzentration | None:
    """Konzentrationskennzahlen aus einer Liste von Gewichten (Anteile, 0..1)."""
    anteile = sorted((g for g in gewichte if g > 0), reverse=True)
    if not anteile:
        return None

    herfindahl = sum((g * g for g in anteile), Decimal(0))
    return Konzentration(
        anzahl=len(anteile),
        groesste=anteile[0],
        top_fuenf=sum(anteile[:5], Decimal(0)),
        top_zehn=sum(anteile[:10], Decimal(0)),
        herfindahl=herfindahl,
        effektive_anzahl=Decimal(1) / herfindahl if herfindahl else Decimal(0),
    )


@dataclass(frozen=True)
class Beitrag:
    """Was eine Position zum Ergebnis des Ganzen beigetragen hat."""

    name: str
    schluessel: str
    einstand_eur: Decimal
    gewinn_eur: Decimal
    #: Anteil am Gesamteinsatz - so viel Prozentpunkte der Gesamtrendite
    #: gehen auf diese Position zurueck.
    beitrag: Decimal
    #: Die eigene Rendite der Position. Eine hohe Rendite auf kleinem Einsatz
    #: bewegt wenig; deshalb stehen beide Zahlen nebeneinander.
    rendite: Decimal


@dataclass
class Ergebnisbeitraege:
    beitraege: list[Beitrag]
    einstand_gesamt: Decimal
    gewinn_gesamt: Decimal
    #: Anteil des Depotwerts, der ueberhaupt einen Einstand hat. Ohne diese
    #: Angabe waere die Summe eine Aussage ueber ein Depot, das es nicht gibt.
    abgedeckt: Decimal | None = None
    warnungen: list[str] = field(default_factory=list)

    @property
    def rendite_gesamt(self) -> Decimal | None:
        if not self.einstand_gesamt:
            return None
        return self.gewinn_gesamt / self.einstand_gesamt

    @property
    def probe_geht_auf(self) -> bool:
        """Die Beitraege muessen die Gesamtrendite ergeben.

        Sonst misst die Aufteilung etwas anderes als die Summe - und eine
        Aufteilung, die sich nicht zum Ganzen addiert, ist keine.
        """
        if self.rendite_gesamt is None:
            return not self.beitraege
        summe = sum((b.beitrag for b in self.beitraege), Decimal(0))
        return abs(summe - self.rendite_gesamt) < Decimal("0.0000001")


def rechne_beitraege(
    posten: list[tuple[str, str, Decimal, Decimal]],
    depotwert: Decimal | None = None,
    gedeckter_wert: Decimal | None = None,
) -> Ergebnisbeitraege:
    """Zerlegt die Gesamtrendite in die Beitraege der einzelnen Posten.

    ``posten`` ist eine Liste aus (Schluessel, Name, Einstand, Gewinn). Nur
    Posten mit einem Einstand gehoeren hinein; was keinen hat, ist kein Beitrag
    von null, sondern eine Luecke - und die wird ueber ``gedeckter_wert``
    ausgewiesen, nicht stillschweigend als Beitrag null verbucht.
    """
    einstand_gesamt = sum((p[2] for p in posten), Decimal(0))
    gewinn_gesamt = sum((p[3] for p in posten), Decimal(0))

    beitraege = [
        Beitrag(
            schluessel=schluessel,
            name=name,
            einstand_eur=einstand,
            gewinn_eur=gewinn,
            beitrag=gewinn / einstand_gesamt if einstand_gesamt else Decimal(0),
            rendite=gewinn / einstand if einstand else Decimal(0),
        )
        for schluessel, name, einstand, gewinn in posten
    ]
    beitraege.sort(key=lambda b: b.beitrag, reverse=True)

    warnungen = []
    abgedeckt = None
    if depotwert and gedeckter_wert is not None:
        abgedeckt = gedeckter_wert / depotwert
        if abgedeckt < 1:
            warnungen.append(
                f"Die Beiträge decken {abgedeckt:.1%} des Depotwerts ab. Zum "
                "Rest ist kein Einstand erfasst; er taucht in keiner Zeile auf."
            )

    return Ergebnisbeitraege(
        beitraege=beitraege,
        einstand_gesamt=einstand_gesamt,
        gewinn_gesamt=gewinn_gesamt,
        abgedeckt=abgedeckt,
        warnungen=warnungen,
    )


def aktives_gewicht(
    ist: dict[str, Decimal], soll: dict[str, Decimal]
) -> Decimal | None:
    """Wie weit das Depot von der Sollstruktur abweicht, als eine Zahl.

    Die halbe Summe der absoluten Abweichungen - der uebliche Massstab fuer
    "wie anders ist es". Null heisst deckungsgleich, eins heisst kein
    gemeinsamer Titel.

    Ohne Sollvorgabe gibt es keine Abweichung, sondern keine Aussage.
    """
    if not soll:
        return None
    schluessel = set(ist) | set(soll)
    summe = sum(
        (abs(ist.get(k, Decimal(0)) - soll.get(k, Decimal(0))) for k in schluessel),
        Decimal(0),
    )
    return summe / 2
