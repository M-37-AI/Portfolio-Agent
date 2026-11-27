"""FIFO-Lage je Position: welche Tranche bei einem Teilverkauf zuerst dran waere.

Bei gleichartigen Wertpapieren im selben Depot gilt die Reihenfolge des Erwerbs
(§ 20 Abs. 4 Satz 7 EStG). Die Frage "was kostet ein Teilverkauf" hat damit
genau eine richtige Antwort - und die haengt daran, welche Stuecke zuerst
dran sind, nicht am Durchschnittskurs.

Das Modul rechnet auf uebergebenen Buchungen und kennt keine Datenbank.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from decimal import ROUND_HALF_UP, Decimal

from ..darstellung import deutsch

_CENT = Decimal("0.01")


@dataclass(frozen=True)
class Buchung:
    """Ein Kauf oder Verkauf eines bestimmten Papiers."""

    transaktion_id: str
    datum: date
    art: str  # 'kauf' oder 'verkauf'
    stueck: Decimal
    kurs: Decimal
    gebuehren: Decimal = Decimal(0)
    #: Fuer die FIFO-Lage entbehrlich - sie betrachtet ohnehin ein Papier.
    #: Die depotweite Zeitreihe braucht sie, um Bestaende zu fuehren.
    isin: str = ""


@dataclass
class Tranche:
    """Ein Erwerbsvorgang mit dem, was davon noch im Depot liegt."""

    transaktion_id: str
    datum: date
    stueck_urspruenglich: Decimal
    stueck_offen: Decimal
    kurs: Decimal
    #: Anschaffungsnebenkosten gehoeren zu den Anschaffungskosten und werden
    #: deshalb je Stueck umgelegt, nicht separat abgezogen.
    kosten_je_stueck: Decimal

    @property
    def anschaffungskosten_offen(self) -> Decimal:
        return self.stueck_offen * self.kosten_je_stueck

    @property
    def haltedauer_tage(self) -> int:
        return (date.today() - self.datum).days


@dataclass
class Fifolage:
    tranchen: list[Tranche]
    warnungen: list[str] = field(default_factory=list)

    @property
    def stueck(self) -> Decimal:
        return sum((t.stueck_offen for t in self.tranchen), Decimal(0))

    @property
    def anschaffungskosten(self) -> Decimal:
        return sum((t.anschaffungskosten_offen for t in self.tranchen), Decimal(0))

    @property
    def durchschnittskurs(self) -> Decimal | None:
        if not self.stueck:
            return None
        return self.anschaffungskosten / self.stueck


def bilde_fifolage(buchungen: list[Buchung]) -> Fifolage:
    """Baut aus der Buchungshistorie die offenen Tranchen.

    Frueher verkaufte Stuecke verbrauchen die aeltesten Tranchen. Was uebrig
    bleibt, ist die Lage von heute.
    """
    chronologisch = sorted(buchungen, key=lambda b: (b.datum, b.transaktion_id))
    tranchen: list[Tranche] = []
    warnungen: list[str] = []

    for buchung in chronologisch:
        stueck = abs(buchung.stueck)
        if not stueck:
            continue

        if buchung.art == "kauf":
            tranchen.append(
                Tranche(
                    transaktion_id=buchung.transaktion_id,
                    datum=buchung.datum,
                    stueck_urspruenglich=stueck,
                    stueck_offen=stueck,
                    kurs=buchung.kurs,
                    kosten_je_stueck=buchung.kurs + (buchung.gebuehren / stueck),
                )
            )
            continue

        if buchung.art != "verkauf":
            continue

        offen = stueck
        for tranche in tranchen:
            if offen <= 0:
                break
            entnommen = min(tranche.stueck_offen, offen)
            tranche.stueck_offen -= entnommen
            offen -= entnommen

        if offen > 0:
            # Mehr verkauft als gekauft: der Bestand vor dem ersten erfassten
            # Kauf fehlt. Das darf nicht stillschweigend durchgehen, sonst
            # rechnet die FIFO-Lage mit falschen Anschaffungskosten weiter.
            warnungen.append(
                f"Verkauf {buchung.transaktion_id} vom {buchung.datum} übersteigt "
                f"die erfassten Käufe um {deutsch(offen, 4)} Stück. Die "
                "Historie ist unvollständig; die Anschaffungskosten der "
                "ältesten Tranchen sind damit nicht belastbar."
            )

    return Fifolage(
        tranchen=[t for t in tranchen if t.stueck_offen > 0], warnungen=warnungen
    )


@dataclass(frozen=True)
class Zuteilung:
    """Wieviel eines Teilverkaufs auf welche Tranche entfaellt."""

    transaktion_id: str
    kaufdatum: date
    stueck: Decimal
    kaufkurs: Decimal
    anschaffungskosten: Decimal
    erloes: Decimal
    haltedauer_tage: int

    @property
    def gewinn(self) -> Decimal:
        return self.erloes - self.anschaffungskosten


@dataclass
class Teilverkauf:
    """Was ein Teilverkauf nach FIFO auslöst - vor Steuer."""

    stueck: Decimal
    kurs: Decimal
    erloes_brutto: Decimal
    veraeusserungskosten: Decimal
    zuteilungen: list[Zuteilung]
    warnungen: list[str] = field(default_factory=list)

    @property
    def anschaffungskosten(self) -> Decimal:
        return sum((z.anschaffungskosten for z in self.zuteilungen), Decimal(0))

    @property
    def erloes_netto(self) -> Decimal:
        return self.erloes_brutto - self.veraeusserungskosten

    @property
    def gewinn(self) -> Decimal:
        """Veraeusserungsgewinn vor Teilfreistellung und Steuer."""
        return self.erloes_netto - self.anschaffungskosten


def rechne_teilverkauf(
    lage: Fifolage,
    stueck: Decimal,
    kurs: Decimal,
    veraeusserungskosten: Decimal = Decimal(0),
) -> Teilverkauf:
    """Teilt einen Verkauf nach FIFO auf die offenen Tranchen auf."""
    if stueck <= 0:
        raise ValueError("Stückzahl eines Teilverkaufs muss größer als null sein.")

    warnungen = list(lage.warnungen)
    if stueck > lage.stueck:
        # Jede Stueckzahl mit ihrer Einheit: so laesst sie sich in der
        # Oberflaeche verbergen, ohne den Satz zu zerschneiden.
        warnungen.append(
            f"Angefragt sind {deutsch(stueck, 4)} Stück, im Bestand liegen "
            f"{deutsch(lage.stueck, 4)} Stück. Gerechnet wird mit dem "
            "vorhandenen Bestand."
        )
        stueck = lage.stueck

    erloes_brutto = stueck * kurs
    # Veraeusserungskosten mindern den Gewinn und werden anteilig auf die
    # Tranchen verteilt, damit jede Zuteilung fuer sich stimmt.
    kosten_je_stueck = veraeusserungskosten / stueck if stueck else Decimal(0)

    zuteilungen: list[Zuteilung] = []
    offen = stueck
    for tranche in lage.tranchen:
        if offen <= 0:
            break
        entnommen = min(tranche.stueck_offen, offen)
        offen -= entnommen
        zuteilungen.append(
            Zuteilung(
                transaktion_id=tranche.transaktion_id,
                kaufdatum=tranche.datum,
                stueck=entnommen,
                kaufkurs=tranche.kurs,
                anschaffungskosten=entnommen * tranche.kosten_je_stueck,
                erloes=entnommen * (kurs - kosten_je_stueck),
                haltedauer_tage=(date.today() - tranche.datum).days,
            )
        )

    return Teilverkauf(
        stueck=stueck,
        kurs=kurs,
        erloes_brutto=erloes_brutto,
        veraeusserungskosten=veraeusserungskosten,
        zuteilungen=zuteilungen,
        warnungen=warnungen,
    )


def runde(wert: Decimal) -> Decimal:
    return wert.quantize(_CENT, rounding=ROUND_HALF_UP)
