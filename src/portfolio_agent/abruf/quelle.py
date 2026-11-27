"""Die Schnittstelle zum Depot - austauschbar gehalten.

Es gibt keine offizielle Schnittstelle bei Trade Republic. Nutzbar ist die
interne ueber pytr. Eine interne Schnittstelle kann sich jederzeit drehen,
deshalb haengt hier nichts an ihr: alles Weitere haengt an den Tabellen.

Faellt der Zugang weg, wird eine andere Quelle eingesetzt - CSV-Import,
regulaerer Kursanbieter - und die Durchschau funktioniert unveraendert.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime
from decimal import Decimal
from typing import Protocol, runtime_checkable


@dataclass(frozen=True)
class RohPosition:
    """Eine Depotposition, wie die Quelle sie liefert - vor jeder Deutung.

    Die Fondsmerkmale sind neutral benannt, nicht nach den Feldern eines
    bestimmten Brokers. Was Trade Republic 'method' nennt und was ein
    CSV-Import gar nicht kennt, heisst hier beides 'replikationsart' - sonst
    waere die Quelle nicht austauschbar, sondern nur scheinbar austauschbar.
    """

    isin: str
    bezeichnung: str
    stueck: Decimal
    kurs: Decimal | None = None
    waehrung: str | None = None
    wert_eur: Decimal | None = None
    art: str | None = None
    #: Merkmale, die ueber die Durchschaubarkeit entscheiden. Wo die Quelle sie
    #: mitliefert, muss sie niemand von Hand nachtragen.
    emittent: str | None = None
    replikationsart: str | None = None
    index_name: str | None = None
    teilfreistellung_art: str | None = None
    ter: Decimal | None = None
    #: Klassifikation, wie die Quelle sie kennt. Die Benennung ist die der
    #: Quelle - eine Vereinheitlichung ueber Quellen hinweg findet hier nicht
    #: statt, weil sie eine Zuordnungsentscheidung waere und keine Uebernahme.
    sektor: str | None = None
    land: str | None = None
    klassifikationsquelle: str | None = None
    #: Marktkapitalisierung in EUR. Die Groessenklasse wird daraus gerechnet
    #: und nicht mitgeliefert: ihre Grenzen sind eine Konvention.
    marktkapitalisierung_eur: Decimal | None = None
    wkn: str | None = None
    ticker: str | None = None
    beschreibung: str | None = None
    #: Indizes, in denen das Papier gefuehrt wird: (id, name).
    indizes: tuple[tuple[str, str], ...] = ()
    #: Link auf das Basisinformationsblatt - der Text, aus dem das Modell die
    #: Kostenangaben liest.
    bib_url: str | None = None
    rohdaten: dict = field(default_factory=dict)


@dataclass(frozen=True)
class RohTransaktion:
    transaktion_id: str
    datum: date
    art: str
    betrag_eur: Decimal
    isin: str | None = None
    stueck: Decimal | None = None
    kurs: Decimal | None = None
    gebuehren_eur: Decimal = Decimal(0)
    steuern_eur: Decimal = Decimal(0)
    waehrung: str | None = None
    rohtext: str = ""


@dataclass(frozen=True)
class RohKurs:
    isin: str
    datum: date
    kurs: Decimal
    waehrung: str


@dataclass(frozen=True)
class RohNachricht:
    """Eine Meldung zu einem Wertpapier, wie die Quelle sie liefert."""

    nachricht_id: str
    isin: str
    veroeffentlicht_am: datetime
    schlagzeile: str
    zusammenfassung: str | None = None
    #: Der Verlag oder Dienst, der die Meldung geschrieben hat.
    anbieter: str | None = None
    url: str | None = None
    #: Der gelesene Text der Meldung, wo es einen gibt. Bei Presse-Feeds
    #: leer: sie liefern eine Schlagzeile und einen Verweis, mehr nicht.
    #: Bei Pflichtmeldungen der SEC steht hier die Meldung selbst.
    volltext: str | None = None
    #: Ueber welchen Weg sie hierher kam - der Broker, Google News. Nicht
    #: dasselbe wie der Anbieter: Reuters ueber den Broker und Reuters ueber
    #: Google News sind zwei Wege zu einem Verlag.
    quelle: str = "trade_republic"
    sprache: str | None = None


@dataclass(frozen=True)
class RohEreignis:
    """Ein Termin im Unternehmenskalender.

    Der Termin ist die Auskunft, nicht die Zahl. Wann Quartalszahlen
    veroeffentlicht wurden, ist eine Tatsache; was darin stand, steht im Text
    und wird gelesen, nicht aus einem Feld genommen.
    """

    ereignis_id: str
    isin: str
    art: str
    zeitpunkt: date
    titel: str
    beschreibung: str | None = None
    webcast_url: str | None = None


@dataclass(frozen=True)
class RohDokument:
    dokument_id: str
    titel: str
    datum: date | None = None
    isin: str | None = None
    art: str | None = None
    pfad: str | None = None
    text_inhalt: str | None = None


@dataclass(frozen=True)
class RohKurspunkt:
    """Ein Punkt der Kurshistorie.

    ``bereinigt`` ist um Splits und Ausschuettungen korrigiert und die einzige
    Reihe, mit der sich Renditen rechnen lassen. ``schluss`` ist der Kurs, wie
    er an dem Tag an der Tafel stand.
    """

    isin: str
    datum: date
    schluss: Decimal
    bereinigt: Decimal | None = None
    waehrung: str | None = None


@dataclass(frozen=True)
class RohSuchtreffer:
    """Ein Treffer der Namenssuche - ein Vorschlag, keine Zuordnung."""

    name: str
    isin: str
    #: Laender, mit denen die Quelle den Treffer markiert. Ein Hinterlegungs-
    #: schein traegt oft zwei: Sitzland und Handelsland.
    laender: frozenset[str] = frozenset()


@dataclass(frozen=True)
class RohStammdaten:
    """Was eine Quelle zu einer ISIN weiss, ohne dass sie im Depot liegt."""

    isin: str
    name: str | None = None
    #: Sitzland, zweistellig nach ISO 3166 ("US"). Trennt die Aktie vom
    #: Hinterlegungsschein: der wird in einem anderen Land begeben.
    sitzland: str | None = None
    sektor: str | None = None
    land: str | None = None
    waehrung: str | None = None
    klassifikationsquelle: str | None = None
    marktkapitalisierung_eur: Decimal | None = None
    wkn: str | None = None
    ticker: str | None = None
    beschreibung: str | None = None
    indizes: tuple[tuple[str, str], ...] = ()


@runtime_checkable
class Namensquelle(Protocol):
    """Eine Quelle, die auch ohne ISIN Auskunft geben kann.

    Bewusst von ``Depotquelle`` getrennt und nicht darin: ein CSV-Import kann
    nicht nach Namen suchen, und eine Schnittstelle, die jede Quelle erfuellen
    muesste, waere entweder leer oder gelogen. Wer suchen kann, sagt es hier;
    der Aufrufer fragt nach und laesst es sonst.

    Gebraucht wird das fuer Firmen, die nur ueber einen Fonds im Depot liegen:
    Bestandsdateien nennen Namen, keine ISINs.
    """

    def suche(self, begriffe: list[str]) -> dict[str, list[RohSuchtreffer]]: ...

    def stammdaten(self, isins: list[str]) -> dict[str, RohStammdaten]: ...


@runtime_checkable
class Depotquelle(Protocol):
    """Was eine Depotquelle koennen muss.

    Bewusst schmal: nur Lesevorgaenge, kein Schreiben. Der Server handelt
    nicht, deshalb hat die Schnittstelle keine Stelle, an der man es koennte.
    """

    schluessel: str

    def positionen(self) -> list[RohPosition]: ...

    def transaktionen(self, seit: date | None = None) -> list[RohTransaktion]: ...

    def kurse(self, isins: list[str]) -> list[RohKurs]: ...

    def dokumente(self, seit: date | None = None) -> list[RohDokument]: ...

    def nachrichten(self, isins: list[str]) -> list[RohNachricht]: ...

    def ereignisse(self, isins: list[str]) -> list[RohEreignis]: ...

    def kurshistorie(self, isins: list[str]) -> list[RohKurspunkt]: ...


@dataclass(frozen=True)
class Nachrichtenauftrag:
    """Zu welcher Firma Nachrichten gesucht werden - und unter welchem Namen.

    Der Name ist der, unter dem die Presse schreibt, nicht die Bezeichnung
    aus der Bestandsdatei: "Rocket Lab", nicht "ROCKET LAB CORP".
    """

    isin: str
    name: str
    firmen_id: str | None = None


@runtime_checkable
class Nachrichtenquelle(Protocol):
    """Eine Quelle, die zu Firmen Meldungen findet.

    Getrennt von der Depotquelle: der Broker ist eine, Google News eine
    andere, und ein CSV-Import ist gar keine. ``probleme`` traegt, was
    unterwegs schiefging, ohne den Lauf abzubrechen.
    """

    schluessel: str
    probleme: list[str]

    def nachrichten_zu(self, auftraege: list[Nachrichtenauftrag]) -> list[RohNachricht]: ...


@dataclass(frozen=True)
class RohDividende:
    """Eine gezahlte Dividende je Aktie, wie der Broker sie fuehrt."""

    isin: str
    ex_datum: date
    betrag: Decimal
    waehrung: str | None = None
    zahltag: date | None = None


@dataclass(frozen=True)
class RohKennzahl:
    """Die Kennzahlen eines Einzelwerts am Tag des Abrufs.

    Momentaufnahmen: KGV und Dividendenrendite haengen am Kurs von heute und
    sind morgen andere. Deshalb tragen sie ein Datum und werden je Tag
    weggeschrieben. Kursziele und Analystenurteile, die derselbe Aufruf
    mitliefert, sind hier absichtlich nicht vorgesehen - das sind Prognosen.
    """

    isin: str
    stand: date
    rechtsname: str | None = None
    kgv: Decimal | None = None
    kbv: Decimal | None = None
    dividendenrendite: Decimal | None = None
    marktkapitalisierung: Decimal | None = None
    waehrung: str | None = None
    beta: Decimal | None = None
    gewinn_je_aktie: Decimal | None = None
    gewinn_je_aktie_waehrung: str | None = None
    mitarbeiter: int | None = None
    gruendungsjahr: int | None = None
    dividenden: tuple[RohDividende, ...] = ()


@dataclass(frozen=True)
class RohAbschlusswert:
    """Ein Wert aus einem eingereichten Abschluss, wie die SEC ihn bereitstellt.

    ``kennzahl`` ist die eigene Bezeichnung (umsatz, nettoergebnis), ``konzept``
    das XBRL-Konzept, aus dem sie gelesen wurde - beides, damit sich jede Zahl
    bis zum Bericht zurueckverfolgen laesst.
    """

    cik: int
    kennzahl: str
    konzept: str
    taxonomie: str
    einheit: str
    periode_art: str  # quartal | jahr | stichtag
    periode_ende: date
    wert: Decimal
    periode_start: date | None = None
    rahmen: str | None = None
    formular: str | None = None
    eingereicht_am: date | None = None

