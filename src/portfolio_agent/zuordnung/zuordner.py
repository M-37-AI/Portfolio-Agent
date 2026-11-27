"""Die Zuordnung: von der Bestandszeile zur kanonischen Firma.

Reihenfolge der Verfahren, absteigend nach Verlaesslichkeit:

1. ISIN, wo der Emittent sie mitliefert - eindeutig, kein Raten.
2. Exakte Stammform nach Abzug von Rechtsform und Gattungszusatz.
3. Kuerzen von hinten, weil Firmennamen nach rechts wachsen.
4. Unscharf, fuer Tippfehler. Solche Treffer werden als unsicher markiert und
   nicht stillschweigend uebernommen.

Der Rohtext bleibt in jedem Ergebnis erhalten. Eine bessere Zuordnung laesst
sich damit spaeter nachrechnen, ohne die Bestandsdateien erneut abzurufen.
"""

from __future__ import annotations

from dataclasses import dataclass
from difflib import SequenceMatcher
from enum import StrEnum

from .index import FirmenIndex, ist_isin
from .normalisierung import praefixe, stammform
from .toepfe import Topf, erkenne_topf

# Ab dieser Aehnlichkeit gilt ein unscharfer Treffer als Kandidat.
_UNSCHARF_SCHWELLE = 0.88
# Der beste Kandidat muss den zweitbesten deutlich schlagen, sonst ist die
# Zuordnung eine Muenze und wird verworfen.
_UNSCHARF_ABSTAND = 0.04
# Unter dieser Laenge ist unscharfes Vergleichen sinnlos: bei vier Zeichen ist
# jeder Tippfehler ein anderer Name.
_UNSCHARF_MINDESTLAENGE = 5
# Ein einzelnes Token darf nur dann als gekuerzter Treffer gelten, wenn es
# unterscheidungskraeftig genug ist.
_KUERZUNG_MINDESTLAENGE = 4


class Zuordnungsart(StrEnum):
    ISIN = "isin"
    NAME_EXAKT = "name_exakt"
    NAME_GEKUERZT = "name_gekuerzt"
    NAME_UNSCHARF = "name_unscharf"
    KEINE_FIRMA = "keine_firma"
    UNBEKANNT = "unbekannt"


@dataclass(frozen=True)
class Zuordnung:
    """Ergebnis einer Zuordnung, samt Herkunft und Vorbehalt."""

    rohtext: str
    art: Zuordnungsart
    firmen_id: str | None = None
    topf: Topf | None = None
    #: Unscharfe Treffer sind nicht sicher. Wer sie weiterverarbeitet, muss das
    #: wissen koennen, ohne den Code der Zuordnung zu lesen.
    sicher: bool = True
    guete: float = 0.0
    stammform: str = ""
    begruendung: str = ""

    @property
    def ist_firma(self) -> bool:
        return self.firmen_id is not None


def _unscharf(stamm: str, index: FirmenIndex) -> tuple[str | None, float]:
    """Bester und zweitbester Aehnlichkeitswert ueber alle Stammformen."""
    bester: tuple[str, float] | None = None
    zweiter = 0.0
    for kandidat in index.stammformen:
        # Grobfilter: bei stark abweichender Laenge lohnt der Vergleich nicht.
        if abs(len(kandidat) - len(stamm)) > max(3, len(stamm) // 3):
            continue
        wert = SequenceMatcher(None, stamm, kandidat).ratio()
        if bester is None or wert > bester[1]:
            zweiter = bester[1] if bester else zweiter
            bester = (kandidat, wert)
        elif wert > zweiter:
            zweiter = wert

    if bester is None or bester[1] < _UNSCHARF_SCHWELLE:
        return None, bester[1] if bester else 0.0
    if bester[1] - zweiter < _UNSCHARF_ABSTAND:
        return None, bester[1]
    return index.per_stammform(bester[0]), bester[1]


def ordne_zu(
    bezeichnung: str,
    index: FirmenIndex,
    isin: str | None = None,
    anlageklasse: str | None = None,
) -> Zuordnung:
    """Ordnet eine Bestandszeile einer kanonischen Firma zu.

    Gibt immer ein Ergebnis zurueck, nie eine Ausnahme: eine nicht zuordenbare
    Zeile ist ein Befund, kein Fehler. Sie faellt in der Durchschau als nicht
    aufgeloest an und wird dort ausgewiesen.
    """
    rohtext = (bezeichnung or "").strip()
    isin_norm = isin.strip().upper() if isin else None

    # 1. ISIN - wo der Emittent sie mitliefert, ist alles andere ueberfluessig.
    if isin_norm and ist_isin(isin_norm):
        treffer = index.per_isin(isin_norm)
        if treffer:
            return Zuordnung(
                rohtext=rohtext,
                art=Zuordnungsart.ISIN,
                firmen_id=treffer,
                guete=1.0,
                stammform=stammform(rohtext),
                begruendung=f"ISIN {isin_norm} im Index hinterlegt",
            )

    # Kasse, Derivate und Sicherheiten sind keine Firmen. Der Test laeuft vor
    # der Namenssuche, damit "USD CASH" gar nicht erst gegen Firmen verglichen
    # wird.
    topf = erkenne_topf(rohtext, isin_norm, anlageklasse)
    if topf is not None:
        return Zuordnung(
            rohtext=rohtext,
            art=Zuordnungsart.KEINE_FIRMA,
            topf=topf,
            guete=1.0,
            stammform=stammform(rohtext),
            begruendung=f"als {topf.value} erkannt, nicht auf Firmen verteilt",
        )

    stamm = stammform(rohtext)
    if not stamm:
        return Zuordnung(
            rohtext=rohtext,
            art=Zuordnungsart.KEINE_FIRMA,
            topf=Topf.SONSTIGES,
            guete=1.0,
            begruendung="leere Bezeichnung",
        )

    # 2. Exakte Stammform.
    treffer = index.per_stammform(stamm)
    if treffer:
        return Zuordnung(
            rohtext=rohtext,
            art=Zuordnungsart.NAME_EXAKT,
            firmen_id=treffer,
            guete=1.0,
            stammform=stamm,
            begruendung=f"Stammform {stamm!r} exakt im Index",
        )

    # 3a. Anfrage ist Praefix eines laengeren Indexnamens.
    treffer = index.per_praefix(stamm)
    if treffer and (" " in stamm or len(stamm) >= _KUERZUNG_MINDESTLAENGE):
        return Zuordnung(
            rohtext=rohtext,
            art=Zuordnungsart.NAME_GEKUERZT,
            firmen_id=treffer,
            guete=0.9,
            stammform=stamm,
            begruendung=f"{stamm!r} ist eindeutiger Namensanfang im Index",
        )

    # 3b. Anfrage von hinten kuerzen. Der laengste Rest, der noch traegt,
    # gewinnt - kuerzer wird nur, wer muss.
    for kandidat in praefixe(stamm)[1:]:
        if " " not in kandidat and len(kandidat) < _KUERZUNG_MINDESTLAENGE:
            break
        treffer = index.per_stammform(kandidat) or index.per_praefix(kandidat)
        if treffer:
            weggefallen = stamm[len(kandidat) :].strip()
            return Zuordnung(
                rohtext=rohtext,
                art=Zuordnungsart.NAME_GEKUERZT,
                firmen_id=treffer,
                guete=0.8,
                stammform=stamm,
                begruendung=(
                    f"von hinten gekuerzt auf {kandidat!r}; "
                    f"weggefallen: {weggefallen!r}"
                ),
            )

    # 4. Unscharf - nur fuer Tippfehler, und ausdruecklich als unsicher.
    if len(stamm) >= _UNSCHARF_MINDESTLAENGE:
        treffer, wert = _unscharf(stamm, index)
        if treffer:
            return Zuordnung(
                rohtext=rohtext,
                art=Zuordnungsart.NAME_UNSCHARF,
                firmen_id=treffer,
                sicher=False,
                guete=round(wert, 4),
                stammform=stamm,
                begruendung=(
                    f"unscharfer Treffer bei Aehnlichkeit {wert:.3f} - "
                    "als unsicher markiert, nicht stillschweigend uebernommen"
                ),
            )

    return Zuordnung(
        rohtext=rohtext,
        art=Zuordnungsart.UNBEKANNT,
        sicher=False,
        guete=0.0,
        stammform=stamm,
        begruendung=f"keine Firma zu Stammform {stamm!r} gefunden",
    )
