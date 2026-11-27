"""Bestandsdateien der Emittenten lesen.

Die Fondsbestaende kommen von den Emittenten selbst, die sie taeglich als CSV
veroeffentlichen: strukturiert und offiziell, kein Scraping.

Gelesen wird ueber die Kopfzeile, nicht ueber Spaltenpositionen. Emittenten
schieben Spalten, benennen sie um und haengen neue an; ein Parser, der die
fuenfte Spalte liest, faellt beim naechsten Umbau lautlos auf falsche Zahlen.
Ein Parser, der seine Spalten sucht, bricht stattdessen laut ab - und das ist
das gewuenschte Verhalten.
"""

from __future__ import annotations

import csv
import io
import re
from dataclasses import dataclass, field
from decimal import Decimal, InvalidOperation

# Pflichtfelder. Ohne Bezeichnung und Gewicht ist eine Bestandszeile wertlos.
PFLICHTFELDER = ("bezeichnung", "gewicht")


@dataclass(frozen=True)
class Emittentenformat:
    """Beschreibt, wie ein Haus seine Bestandsdatei schreibt."""

    schluessel: str
    name: str
    trennzeichen: str = ","
    dezimaltrennzeichen: str = "."
    tausendertrennzeichen: str = ","
    kodierung: str = "utf-8-sig"
    #: Feld -> moegliche Ueberschriften. Mehrere, weil dieselbe Datei in
    #: deutscher und englischer Fassung erscheint.
    spalten: dict[str, tuple[str, ...]] = field(default_factory=dict)
    #: Gewichte stehen fast ueberall in Prozent, intern wird mit Anteilen
    #: gerechnet.
    gewicht_in_prozent: bool = True
    #: Obergrenze fuer die Summe aller Gewichte. Die Probe faengt eine falsch
    #: geratene Zahlenschreibweise: wird ein deutsches Dezimalkomma als
    #: Tausenderpunkt gelesen, kommt das Hundertfache heraus - und zwar
    #: lautlos, weil jede einzelne Zeile plausibel aussieht.
    gewichtssumme_max: Decimal = Decimal("1.5")


@dataclass(frozen=True)
class Bestandszeile:
    """Eine gelesene Zeile - noch ohne Zuordnung zu einer Firma."""

    bezeichnung: str
    gewicht: Decimal
    isin: str | None = None
    sektor: str | None = None
    anlageklasse: str | None = None
    land: str | None = None
    waehrung: str | None = None
    wert: Decimal | None = None


class Leseproblem(Exception):
    """Die Datei sieht nicht aus wie erwartet.

    Wird bewusst geworfen statt still zu ueberspringen: eine Bestandsdatei, die
    sich nicht lesen laesst, muss im Abrufprotokoll stehen, sonst faellt die
    Durchschau eines Fonds kommentarlos aus.
    """


_UEBERSCHRIFT_PUTZEN = re.compile(r"[^a-z0-9]+")


def _schluessel(ueberschrift: str) -> str:
    return _UEBERSCHRIFT_PUTZEN.sub("", ueberschrift.strip().lower())


def _zahl(text: str, fmt: Emittentenformat) -> Decimal | None:
    """Liest eine Zahl in der Schreibweise des Emittenten."""
    if text is None:
        return None
    roh = text.strip().replace("%", "").replace("\xa0", "").replace(" ", "")
    if not roh or roh in {"-", "--", "n/a", "N/A", "NaN"}:
        return None
    if fmt.tausendertrennzeichen:
        roh = roh.replace(fmt.tausendertrennzeichen, "")
    if fmt.dezimaltrennzeichen != ".":
        roh = roh.replace(fmt.dezimaltrennzeichen, ".")
    # Klammern statt Minus kommen in angelsaechsischen Dateien vor.
    if roh.startswith("(") and roh.endswith(")"):
        roh = "-" + roh[1:-1]
    try:
        return Decimal(roh)
    except InvalidOperation:
        return None


def _finde_kopfzeile(
    zeilen: list[list[str]], fmt: Emittentenformat
) -> tuple[int, dict[str, int]]:
    """Sucht die Kopfzeile und ordnet Feldnamen den Spaltennummern zu.

    Bestandsdateien beginnen mit Vorspann: Fondsname, Stand, Rechtshinweise.
    Die Kopfzeile ist die erste, in der sich alle Pflichtfelder wiederfinden.
    """
    # Reihenfolge der Aliasse bleibt erhalten: die erste passende Ueberschrift
    # gewinnt. Als Menge gespeichert waere die Rangfolge zufaellig, und ein
    # Parser koennte je nach Lauf die Namens- oder die Tickerspalte lesen.
    aliasse = {
        feld: tuple(_schluessel(a) for a in namen)
        for feld, namen in fmt.spalten.items()
    }

    for nummer, zeile in enumerate(zeilen[:60]):
        vorhanden = {_schluessel(z): i for i, z in enumerate(zeile) if z.strip()}
        if not vorhanden:
            continue
        zuordnung = {
            feld: next((vorhanden[a] for a in alias if a in vorhanden), None)
            for feld, alias in aliasse.items()
        }
        if all(zuordnung.get(feld) is not None for feld in PFLICHTFELDER):
            return nummer, {f: i for f, i in zuordnung.items() if i is not None}

    gesucht = ", ".join(
        f"{feld} ({'/'.join(fmt.spalten.get(feld, ()))})" for feld in PFLICHTFELDER
    )
    raise Leseproblem(
        f"Kopfzeile in der Bestandsdatei von {fmt.name} nicht gefunden. "
        f"Gesucht wurden: {gesucht}. Das Format hat sich vermutlich geaendert; "
        f"die Spaltennamen stehen in Emittentenformat.spalten."
    )


def lies_bestandsdatei(inhalt: bytes | str, fmt: Emittentenformat) -> list[Bestandszeile]:
    """Liest eine Bestandsdatei in Zeilen mit Gewichten als Anteil (0..1)."""
    if isinstance(inhalt, bytes):
        text = inhalt.decode(fmt.kodierung, errors="replace")
    else:
        text = inhalt

    zeilen = list(csv.reader(io.StringIO(text), delimiter=fmt.trennzeichen))
    kopf, spalten = _finde_kopfzeile(zeilen, fmt)

    hundert = Decimal(100) if fmt.gewicht_in_prozent else Decimal(1)
    ergebnis: list[Bestandszeile] = []

    def feld(zeile: list[str], name: str) -> str | None:
        nummer = spalten.get(name)
        if nummer is None or nummer >= len(zeile):
            return None
        wert = zeile[nummer].strip()
        return wert or None

    for zeile in zeilen[kopf + 1 :]:
        if not any(z.strip() for z in zeile):
            # Leerzeile: danach folgt in aller Regel der Rechtshinweis.
            break
        bezeichnung = feld(zeile, "bezeichnung")
        if not bezeichnung:
            continue
        gewicht = _zahl(zeile[spalten["gewicht"]], fmt)
        if gewicht is None:
            # Zeilen ohne Gewicht sind Summen- oder Fusszeilen.
            continue

        ergebnis.append(
            Bestandszeile(
                bezeichnung=bezeichnung,
                gewicht=gewicht / hundert,
                isin=(feld(zeile, "isin") or None),
                sektor=feld(zeile, "sektor"),
                anlageklasse=feld(zeile, "anlageklasse"),
                land=feld(zeile, "land"),
                waehrung=feld(zeile, "waehrung"),
                wert=_zahl(zeile[spalten["wert"]], fmt) if "wert" in spalten else None,
            )
        )

    if not ergebnis:
        raise Leseproblem(
            f"Bestandsdatei von {fmt.name} enthaelt hinter der Kopfzeile keine "
            "verwertbaren Zeilen."
        )

    # Die Summenprobe ist die einzige Pruefung, die eine falsch geratene
    # Zahlenschreibweise ueberhaupt bemerken kann. Ohne sie wuerde ein
    # Dezimalkomma, das als Tausenderpunkt gelesen wird, zu Gewichten fuehren,
    # die um den Faktor 100 daneben liegen - und die Durchschau haette Zahlen,
    # die aussehen wie ein Ergebnis und keines sind.
    summe = sum((z.gewicht for z in ergebnis), Decimal(0))
    if summe > fmt.gewichtssumme_max:
        raise Leseproblem(
            f"Gewichte der Bestandsdatei von {fmt.name} summieren auf "
            f"{summe:.2f} statt auf rund 1,00. Vermutlich stimmt die "
            f"Zahlenschreibweise nicht (Dezimalzeichen {fmt.dezimaltrennzeichen!r}, "
            f"Tausenderzeichen {fmt.tausendertrennzeichen!r})."
        )
    return ergebnis
