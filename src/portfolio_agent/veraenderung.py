"""Was sich zwischen zwei Staenden geaendert hat - und woran es lag.

Ein Depotwert von heute ist eine Zahl. Ein Depotwert von heute neben dem von
gestern ist eine Auskunft. Das eigentliche Blatt eines Depots beantwortet nicht
"wieviel ist da", sondern "was ist seit dem letzten Blick passiert" - und
darauf gab es bisher nirgends eine Antwort.

**Kurs und Stueck werden getrennt.** Eine Position, die 200 Euro mehr wert ist,
kann gestiegen sein oder nachgekauft worden - das ist derselbe Betrag und eine
voellig andere Nachricht. Wo sich die Stueckzahl geaendert hat, wird der Teil,
der auf den Kauf zurueckgeht, vom Teil getrennt, der auf den Kurs zurueckgeht:

    Kursanteil  = stueck_vorher * (kurs_nachher - kurs_vorher)
    Mengenanteil = (stueck_nachher - stueck_vorher) * kurs_nachher

Die beiden addieren sich exakt zur Wertaenderung. Das ist keine Naeherung,
sondern eine Zerlegung - und die Probe darauf steht in den Tests.

**Was nicht in beiden Staenden steht, ist zugegangen oder abgegangen.** Ein
Papier ohne Vorgaenger ist neu, eines ohne Nachfolger verkauft. Beides wird
benannt und nicht als Kurssprung verbucht.

Rein: kein Netz, keine Datenbank. Zwei Listen herein, eine Aufstellung heraus.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from decimal import Decimal
from typing import Any

#: Ab welcher Wertaenderung eine Position ueberhaupt genannt wird. Darunter ist
#: es Rundung: bei 181 Firmen bewegt sich immer irgendwo ein Cent, und eine
#: Liste, in der alles steht, sagt nichts.
NENNSCHWELLE_EUR = Decimal("1")

#: Ab welcher Stueckaenderung von einem Kauf oder Verkauf die Rede ist.
#: Bruchstuecke aus Sparplaenen liegen darunter und sind kein Ereignis.
STUECKSCHWELLE = Decimal("0.0001")


@dataclass(frozen=True)
class Stand:
    """Eine Position zu einem Stichtag, so wie sie im Bestand steht."""

    isin: str
    name: str
    stueck: Decimal
    kurs: Decimal | None
    wert_eur: Decimal


ARTEN = ("zugang", "abgang", "aufstockung", "abbau", "kurs")


@dataclass(frozen=True)
class Wandel:
    """Was mit einer Position passiert ist, in Euro und in Stueck."""

    isin: str
    name: str
    #: Eine der ``ARTEN``. Zugang und Abgang sind ganze Positionen,
    #: Aufstockung und Abbau Teilbewegungen, Kurs ist alles Uebrige.
    art: str
    wert_vorher: Decimal
    wert_nachher: Decimal
    stueck_vorher: Decimal
    stueck_nachher: Decimal
    #: Der Teil der Wertaenderung, der auf den Kurs zurueckgeht.
    kursanteil: Decimal
    #: Der Teil, der auf eine geaenderte Stueckzahl zurueckgeht.
    mengenanteil: Decimal

    @property
    def wertaenderung(self) -> Decimal:
        return self.wert_nachher - self.wert_vorher

    @property
    def bewegt(self) -> bool:
        """Ob sich die Stueckzahl geaendert hat - Kauf, Verkauf, Sparplan."""
        return self.art in ("zugang", "abgang", "aufstockung", "abbau")

    @property
    def kursquote(self) -> Decimal | None:
        """Die Kursbewegung als Quote auf den vorherigen Wert.

        Nur wo es einen vorherigen Wert gibt: eine Rendite auf null ist keine
        Zahl, sondern eine Division.
        """
        if not self.wert_vorher:
            return None
        return self.kursanteil / self.wert_vorher


@dataclass
class Veraenderung:
    """Zwei Staende nebeneinander, aufgeschluesselt."""

    wert_vorher: Decimal = Decimal(0)
    wert_nachher: Decimal = Decimal(0)
    #: Alles, was ueber der Nennschwelle liegt, groesste Bewegung zuerst.
    wandel: list[Wandel] = field(default_factory=list)
    #: Wieviele Positionen sich nur unterhalb der Schwelle bewegt haben.
    unter_schwelle: int = 0

    @property
    def wertaenderung(self) -> Decimal:
        return self.wert_nachher - self.wert_vorher

    @property
    def quote(self) -> Decimal | None:
        if not self.wert_vorher:
            return None
        return self.wertaenderung / self.wert_vorher

    @property
    def kursanteil(self) -> Decimal:
        """Wieviel der Veraenderung der Markt gemacht hat."""
        return sum((w.kursanteil for w in self.wandel), Decimal(0))

    @property
    def mengenanteil(self) -> Decimal:
        """Wieviel davon eigenes Zutun war: Kaeufe und Verkaeufe."""
        return sum((w.mengenanteil for w in self.wandel), Decimal(0))

    @property
    def bewegungen(self) -> list[Wandel]:
        return [w for w in self.wandel if w.bewegt]

    @property
    def treiber(self) -> list[Wandel]:
        """Die Positionen, die den Kursanteil getragen haben - groesste zuerst."""
        mit = [w for w in self.wandel if w.kursanteil]
        return sorted(mit, key=lambda w: -abs(w.kursanteil))


def _kurs_aus(stand: Stand) -> Decimal:
    """Der Kurs, notfalls aus Wert und Stueck zurueckgerechnet.

    Manche Quellen liefern den Kurs nicht mit. Ihn aus Wert durch Stueck zu
    rechnen ist keine Annahme, sondern dieselbe Groesse von der anderen Seite.
    """
    if stand.kurs is not None:
        return stand.kurs
    if stand.stueck:
        return stand.wert_eur / stand.stueck
    return Decimal(0)


def _art(stueck_vorher: Decimal, stueck_nachher: Decimal,
         neu: bool, weg: bool) -> str:
    if neu:
        return "zugang"
    if weg:
        return "abgang"
    unterschied = stueck_nachher - stueck_vorher
    if abs(unterschied) < STUECKSCHWELLE:
        return "kurs"
    return "aufstockung" if unterschied > 0 else "abbau"


def vergleiche(vorher: list[Stand], nachher: list[Stand],
               schwelle: Decimal = NENNSCHWELLE_EUR) -> Veraenderung:
    """Zwei Bestaende nebeneinander, nach Ursache aufgeschluesselt.

    >>> from decimal import Decimal as D
    >>> a = [Stand("X", "Alpha", D(10), D(100), D(1000))]
    >>> b = [Stand("X", "Alpha", D(10), D(110), D(1100))]
    >>> v = vergleiche(a, b)
    >>> v.wandel[0].art, v.kursanteil, v.mengenanteil
    ('kurs', Decimal('100'), Decimal('0'))
    """
    alt = {s.isin: s for s in vorher}
    jung = {s.isin: s for s in nachher}

    ergebnis = Veraenderung(
        wert_vorher=sum((s.wert_eur for s in vorher), Decimal(0)),
        wert_nachher=sum((s.wert_eur for s in nachher), Decimal(0)),
    )

    for isin in sorted(set(alt) | set(jung)):
        a, b = alt.get(isin), jung.get(isin)
        stueck_vorher = a.stueck if a else Decimal(0)
        stueck_nachher = b.stueck if b else Decimal(0)
        wert_vorher = a.wert_eur if a else Decimal(0)
        wert_nachher = b.wert_eur if b else Decimal(0)
        kurs_vorher = _kurs_aus(a) if a else Decimal(0)
        kurs_nachher = _kurs_aus(b) if b else Decimal(0)

        # Ein Zugang hat keinen Kursanteil - er war vorher nicht da und kann
        # nicht gestiegen sein. Ein Abgang ebenso wenig: was der Kurs zwischen
        # den Staenden gemacht hat, weiss nur die Abrechnung, nicht der
        # Bestandsvergleich.
        if a is None or b is None:
            kursanteil = Decimal(0)
            mengenanteil = wert_nachher - wert_vorher
        else:
            kursanteil = stueck_vorher * (kurs_nachher - kurs_vorher)
            mengenanteil = (stueck_nachher - stueck_vorher) * kurs_nachher
            # Die Zerlegung muss die Wertaenderung treffen. Wo gerundete Kurse
            # sie um Cent verfehlen, traegt der Kursanteil den Rest: er ist
            # der Posten, der ohnehin aus einer Differenz entsteht.
            kursanteil += (wert_nachher - wert_vorher) - kursanteil - mengenanteil

        if abs(wert_nachher - wert_vorher) < schwelle:
            ergebnis.unter_schwelle += 1
            continue

        ergebnis.wandel.append(Wandel(
            isin=isin,
            name=(b or a).name,
            art=_art(stueck_vorher, stueck_nachher, a is None, b is None),
            wert_vorher=wert_vorher, wert_nachher=wert_nachher,
            stueck_vorher=stueck_vorher, stueck_nachher=stueck_nachher,
            kursanteil=kursanteil, mengenanteil=mengenanteil,
        ))

    ergebnis.wandel.sort(key=lambda w: -abs(w.wertaenderung))
    return ergebnis


def als_json(v: Veraenderung, hoechstzahl: int = 12) -> dict[str, Any]:
    """Fuer die Oberflaeche - Betraege als Zahl, Quoten als Quote."""
    def zahl(d: Decimal | None) -> float | None:
        return None if d is None else float(round(d, 2))

    return {
        "wert_vorher": zahl(v.wert_vorher),
        "wert_nachher": zahl(v.wert_nachher),
        "wertaenderung": zahl(v.wertaenderung),
        "quote": None if v.quote is None else float(v.quote),
        "kursanteil": zahl(v.kursanteil),
        "mengenanteil": zahl(v.mengenanteil),
        "unter_schwelle": v.unter_schwelle,
        "bewegungen": [{
            "isin": w.isin, "name": w.name, "art": w.art,
            "wertaenderung": zahl(w.wertaenderung),
            "stueck_vorher": float(w.stueck_vorher),
            "stueck_nachher": float(w.stueck_nachher),
        } for w in v.bewegungen],
        "treiber": [{
            "isin": w.isin, "name": w.name,
            "kursanteil": zahl(w.kursanteil),
            "kursquote": None if w.kursquote is None else float(w.kursquote),
            "wert_nachher": zahl(w.wert_nachher),
        } for w in v.treiber[:hoechstzahl]],
    }
