"""Die Zeitachse: Depotwert im Verlauf, Rendite, groesster Rueckgang.

Ohne Zeit gibt es keine Rendite, sondern nur eine Momentaufnahme. Dieses Modul
macht aus Buchungen und Kursreihen eine Wertreihe und daraus die drei Zahlen,
die eine Wertentwicklung ausmachen.

**Zwei Renditen, und sie beantworten verschiedene Fragen.**

* Die *zeitgewichtete* Rendite misst die Entwicklung des Depots unabhaengig
  davon, wann Geld hinein- oder herausging. Sie beantwortet: wie gut war die
  Auswahl?
* Die *geldgewichtete* Rendite gewichtet jede Periode mit dem Kapital, das
  gerade darin steckte. Sie beantwortet: was ist bei mir angekommen?

Wer per Sparplan einzahlt, bekommt regelmaessig zwei verschiedene Zahlen. Die
eine ist nicht richtiger als die andere; sie messen Verschiedenes, und deshalb
stehen hier beide.

**Was als Zufluss zaehlt.** Gemessen wird das Wertpapierdepot ohne
Verrechnungskonto. Ein Kauf ist deshalb ein Zufluss in das Depot, ein Verkauf
ein Abfluss - nicht die Ueberweisung auf das Konto. Wer das verwechselt,
bekommt Renditespruenge an den Tagen, an denen Geld eingezahlt und noch nicht
angelegt wurde.

Das Modul rechnet auf uebergebenen Werten und kennt keine Datenbank.
"""

from __future__ import annotations

from bisect import bisect_right
from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal

from .steuer.fifo import Buchung

#: Genauigkeit und Grenzen der Nullstellensuche fuer die geldgewichtete
#: Rendite. -99 % bis +1000 % jaehrlich deckt jeden realen Fall ab.
_IRR_GENAUIGKEIT = Decimal("0.0000001")
_IRR_SCHRITTE = 200
_IRR_UNTEN = Decimal("-0.9999")
_IRR_OBEN = Decimal("10")


@dataclass(frozen=True)
class Punkt:
    """Ein Stichtag der Zeitreihe."""

    datum: date
    wert: Decimal
    #: Netto-Zufluss in das Wertpapierdepot seit dem vorigen Stichtag:
    #: Kaeufe abzueglich Verkaeufe.
    fluss: Decimal
    #: Auf 1 normierter Verlauf der zeitgewichteten Rendite. Der Rueckgang
    #: wird hierauf gemessen und nicht auf dem Wert - sonst saehe eine
    #: Einzahlung wie eine Erholung aus.
    index: Decimal
    #: Wahr, wenn zu jedem gehaltenen Papier ein Kurs vorlag. An einem
    #: unvollstaendigen Stichtag ist der Wert zu klein, und die Rendite ueber
    #: ihn hinweg waere erfunden.
    vollstaendig: bool = True


@dataclass
class Zeitreihe:
    punkte: list[Punkt]
    warnungen: list[str] = field(default_factory=list)

    @property
    def gemessen_ab(self) -> date | None:
        """Ab wann die Rendite ueberhaupt gemessen werden kann.

        Solange zu einem gehaltenen Papier die Kursreihe fehlt, ist der
        Depotwert zu klein. Setzt die Reihe spaeter ein, taucht das Papier
        ohne Zufluss im Wert auf - und ein Scheingewinn in dieser Hoehe waere
        die Folge. Deshalb beginnt die Messung dort, wo die Reihe vollstaendig
        wird, und nicht dort, wo Daten anfangen.
        """
        vollstaendige = [p for p in self.punkte if p.vollstaendig]
        return vollstaendige[0].datum if vollstaendige else None

    @property
    def zeitgewichtet(self) -> Decimal | None:
        """Rendite ueber den messbaren Zeitraum, unabhaengig von den Zufluessen."""
        vollstaendige = [p for p in self.punkte if p.vollstaendig]
        if len(vollstaendige) < 2:
            return None
        return vollstaendige[-1].index / vollstaendige[0].index - 1

    @property
    def groesster_rueckgang(self) -> tuple[Decimal, date, date] | None:
        """Tiefster Rueckgang vom Hoechststand, mit Datum von Gipfel und Tal."""
        if len(self.punkte) < 2:
            return None
        messbar = [p for p in self.punkte if p.vollstaendig]
        if len(messbar) < 2:
            return None
        gipfel = messbar[0].index
        gipfel_am = messbar[0].datum
        schlimmster = Decimal(0)
        von = bis = messbar[0].datum
        for punkt in messbar:
            if punkt.index > gipfel:
                gipfel, gipfel_am = punkt.index, punkt.datum
            if gipfel > 0:
                rueckgang = (punkt.index - gipfel) / gipfel
                if rueckgang < schlimmster:
                    schlimmster, von, bis = rueckgang, gipfel_am, punkt.datum
        return (schlimmster, von, bis) if schlimmster < 0 else None


def _kurs_am(reihe: list[tuple[date, Decimal]], tag: date) -> Decimal | None:
    """Letzter bekannter Kurs bis einschliesslich ``tag``.

    Fortgeschrieben, nicht interpoliert: an einem Feiertag gilt der Kurs von
    gestern, und einen Kurs zu erfinden, den es nie gab, waere schlimmer als
    ein Tag ohne Bewegung.
    """
    if not reihe:
        return None
    stelle = bisect_right([d for d, _ in reihe], tag)
    return reihe[stelle - 1][1] if stelle else None


def rechne_zeitreihe(
    buchungen: list[Buchung],
    kurse: dict[str, list[tuple[date, Decimal]]],
    stichtage: list[date],
) -> Zeitreihe:
    """Baut die Wertreihe des Depots ueber die uebergebenen Stichtage."""
    if not stichtage:
        return Zeitreihe(punkte=[], warnungen=["Keine Stichtage übergeben."])

    tage = sorted(stichtage)
    chronologisch = sorted(buchungen, key=lambda b: (b.datum, b.transaktion_id))
    warnungen: list[str] = []
    ohne_kurs: set[str] = set()

    punkte: list[Punkt] = []
    bestand: dict[str, Decimal] = {}
    index = Decimal(1)
    voriger_wert: Decimal | None = None
    voriger_vollstaendig = True
    naechste = 0

    for tag in tage:
        fluss = Decimal(0)
        while naechste < len(chronologisch) and chronologisch[naechste].datum <= tag:
            buchung = chronologisch[naechste]
            naechste += 1
            stueck = abs(buchung.stueck)
            betrag = stueck * buchung.kurs
            if buchung.art == "kauf":
                bestand[buchung.isin] = (
                    bestand.get(buchung.isin, Decimal(0)) + stueck
                )
                fluss += betrag + buchung.gebuehren
            elif buchung.art == "verkauf":
                bestand[buchung.isin] = (
                    bestand.get(buchung.isin, Decimal(0)) - stueck
                )
                fluss -= betrag - buchung.gebuehren

        wert = Decimal(0)
        vollstaendig = True
        for isin, stueck in bestand.items():
            if stueck <= 0:
                continue
            kurs = _kurs_am(kurse.get(isin, []), tag)
            if kurs is None:
                ohne_kurs.add(isin)
                vollstaendig = False
                continue
            wert += stueck * kurs

        # Rendite der Periode. Zwei Faelle werden uebersprungen: ohne Kapital
        # am Anfang war nichts zu verzinsen, und ueber einen unvollstaendigen
        # Stichtag hinweg waere die Rendite erfunden - dort taucht ein Papier
        # ohne Zufluss im Wert auf, sobald seine Kursreihe einsetzt.
        messbar = vollstaendig and voriger_vollstaendig
        if messbar and voriger_wert and voriger_wert > 0:
            index *= (wert - fluss) / voriger_wert
        punkte.append(Punkt(datum=tag, wert=wert, fluss=fluss, index=index,
                            vollstaendig=vollstaendig))
        voriger_wert = wert
        voriger_vollstaendig = vollstaendig

    reihe = Zeitreihe(punkte=punkte, warnungen=warnungen)
    if ohne_kurs:
        ab = reihe.gemessen_ab
        warnungen.append(
            f"Zu {len(ohne_kurs)} Papieren fehlte zeitweise die Kursreihe "
            f"({', '.join(sorted(ohne_kurs)[:4])}"
            + (" …" if len(ohne_kurs) > 4 else "")
            + "). Über diese Stichtage hinweg wird keine Rendite gerechnet"
            + (f"; gemessen wird ab {ab}." if ab else " - es bleibt keine übrig.")
        )
    return reihe


def geldgewichtet(
    fluesse: list[tuple[date, Decimal]], endwert: Decimal, ende: date
) -> Decimal | None:
    """Interner Zinsfuss ueber die Zahlungsreihe, jaehrlich.

    Die Zahlungen sind aus Sicht des Anlegers: ein Kauf ist negativ, ein
    Verkauf positiv, und am Ende steht der Depotwert als fiktiver Rueckfluss.

    Gesucht wird die Nullstelle durch Intervallhalbierung - langsam, aber ohne
    Startwert, ohne Ableitung und ohne die Moeglichkeit, davonzulaufen.
    """
    zahlungen = [(t, -f) for t, f in fluesse if f] + [(ende, endwert)]
    if len(zahlungen) < 2 or endwert <= 0:
        return None
    if all(z >= 0 for _, z in zahlungen) or all(z <= 0 for _, z in zahlungen):
        return None

    beginn = min(t for t, _ in zahlungen)

    def barwert(zins: Decimal) -> Decimal:
        summe = Decimal(0)
        for tag, betrag in zahlungen:
            jahre = Decimal((tag - beginn).days) / Decimal(365)
            summe += betrag / (1 + zins) ** jahre
        return summe

    unten, oben = _IRR_UNTEN, _IRR_OBEN
    if barwert(unten) * barwert(oben) > 0:
        return None

    for _ in range(_IRR_SCHRITTE):
        mitte = (unten + oben) / 2
        wert = barwert(mitte)
        if abs(wert) < _IRR_GENAUIGKEIT or (oben - unten) < _IRR_GENAUIGKEIT:
            return mitte
        if barwert(unten) * wert < 0:
            oben = mitte
        else:
            unten = mitte
    return (unten + oben) / 2


def auf_jahr(rendite: Decimal | None, tage: int) -> Decimal | None:
    """Rechnet eine Gesamtrendite auf ein Jahr um.

    Unter einem Jahr wird nicht hochgerechnet: aus drei guten Monaten eine
    Jahresrendite zu machen ist eine Behauptung ueber neun Monate, die es
    nicht gab.
    """
    if rendite is None or tage < 365:
        return None
    jahre = Decimal(tage) / Decimal(365)
    return (1 + rendite) ** (1 / jahre) - 1
