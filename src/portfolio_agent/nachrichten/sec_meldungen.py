"""Pflichtmeldungen an die SEC als Nachrichtenquelle - die Sache selbst.

Von hundert Meldungen eines Tages liess sich bei dreien der Inhalt lesen;
alle anderen waren Schlagzeilen mit einem Verweis, der hinter einer
Zustimmungsseite oder einer Bezahlschranke endet. Das ist der Preis dafuer,
Nachrichten *ueber* Ereignisse zu sammeln statt der Ereignisse selbst.

Fuer amerikanisch notierte Firmen gibt es die Ereignisse im Original. Ein
8-K ist die Pflichtmeldung ueber ein wesentliches Ereignis, ein 6-K
dasselbe fuer auslaendische Emittenten. Beide stehen bei EDGAR im Volltext,
ohne Schluessel, ohne Bezahlschranke, ohne Zustimmungsdialog - und die
Maschinerie dafuer steht in diesem Projekt schon, weil die Abschluesse
denselben Weg nehmen.

**Was hier besser ist als jede Nachrichten-API.** Die Meldung ist die
Quelle, nicht ein Bericht darueber. Sie kommt zum Zeitpunkt der
Veroeffentlichung, nicht wenn ein Verlag sie aufgreift. Und was fuer ein
Ereignis es ist, sagt die Einreichung selbst: das Feld ``items`` traegt die
Punkte des Formulars (1.01 Wesentliche Vertragsvereinbarung, 2.02
Geschaeftsergebnis), also eine Einordnung, die niemand raten muss.

**Wo die Grenze liegt.** Nur wer bei der SEC einreicht, steht hier. Von
fuenfzehn Einzelwerten im Depot sind das zwoelf; Drone Volt und MindBio
melden anderswo, Volatus ist eingetragen, reicht aber nichts ein. Fuer die
uebrigen bleibt der Presse-Feed die einzige Quelle - diese hier ersetzt ihn
nicht, sie stellt sich daneben.

**Warum der Deckungstext wegfaellt.** Jedes Formular beginnt mit zwei Seiten
Adresse, Boersenplatz und Ankreuzkaestchen. Das ist bei jeder Meldung
dasselbe und traegt nichts; gelesen wird ab der Stelle, an der die Meldung
anfaengt.
"""

from __future__ import annotations

import logging
import re
from dataclasses import dataclass
from datetime import date, datetime, timezone

from ..abruf.quelle import Nachrichtenauftrag, RohNachricht
from ..finanzen.edgar import EdgarQuelle
from .einordnung import punkt_beschreibung
from .lesen import ohne_html

protokoll = logging.getLogger(__name__)

#: Die Formulare, die ein Ereignis melden. 8-K fuer amerikanische, 6-K fuer
#: auslaendische Emittenten - im Depot betrifft das Arqit und SEALSQ, die
#: sonst ganz fehlen wuerden.
MELDEFORMULARE: tuple[str, ...] = ("8-K", "6-K")

#: Wieviele Einreichungen je Firma und Lauf hoechstens gelesen werden. Jede
#: kostet einen Abruf; ein Tag bringt selten mehr als eine.
HOECHSTZAHL_JE_FIRMA = 5

#: Wie lang der gespeicherte Volltext hoechstens wird. Ein 8-K hat nach dem
#: Deckblatt selten mehr als ein paar tausend Zeichen; was darueber liegt,
#: sind angehaengte Vertragswerke, und die liest kein Briefing.
VOLLTEXT_HOECHSTLAENGE = 12000

#: Wie lang die Schlagzeile hoechstens wird, die aus dem ersten Satz entsteht.
SCHLAGZEILE_HOECHSTLAENGE = 200

_IX_KOPF = re.compile(r"(?is)<ix:header.*?</ix:header>")
_PUNKT = re.compile(r"(?i)\bItem\s+\d\.\d\d")
#: Wo das Deckblatt endet, wenn es keine Punkte gibt (6-K). Die Reihenfolge
#: ist die Suchreihenfolge: das Ankreuzfeld steht ganz am Ende des Deckblatts.
#: Wie weit vorn im Text nach dem Ende des Deckblatts gesucht wird. Ein
#: Deckblatt ist kurz; was weiter hinten wie eines aussieht, ist Inhalt.
DECKBLATT_FENSTER = 4000

#: Hinter dem Ankreuzfeld stehen die Kreuze selbst - je nach Einreichung als
#: "x", "¨", "☒" oder "☐". Sie gehoeren zum Formular, nicht zur Meldung, und
#: werden deshalb gleich mitgenommen.
_DECKBLATT_ENDE = (
    re.compile(r"(?i)Form\s+40-F[^A-Za-z0-9]{0,8}"),
    re.compile(r"(?i)Employer Identification No\.?\)"),
    re.compile(r"(?i)\(Zip Code\)"),
)
_SATZENDE = re.compile(r"(?<=[.!?])\s+")

#: Abkuerzungen, deren Punkt kein Satzende ist. Ohne sie zerfaellt "IonQ,
#: Inc. (the "Company") issued a press release" in zwei Saetze, und die
#: Schlagzeile beginnt bei "(the "Company")".
_ABKUERZUNG = re.compile(
    r"\b(Inc|Corp|Ltd|Co|LLC|LLP|L\.P|plc|AG|SA|NV|No|Nos|St|Mr|Mrs|Ms|Dr|Prof"
    r"|Jr|Sr|vs|etc|approx|Ph|Rev|Sec|Cir|Div|Dept|Ass\'n|U\.S|U\.K|E\.U"
    r"|a\.m|p\.m|A\.M|P\.M|i\.e|e\.g|cf)\.")
#: Auch einzelne Grossbuchstaben mit Punkt: "N.A.", "J.P. Morgan", Initialen.
_INITIAL = re.compile(r"\b([A-Z])\.(?=[A-Z]\.|\s[A-Z])")
_MASKE = "\x00"


@dataclass(frozen=True)
class Einreichung:
    """Eine Pflichtmeldung, wie sie in der Einreichungsliste steht."""

    kennung: str
    formular: str
    eingereicht_am: datetime
    dokument_adresse: str
    #: Die Punkte des Formulars ("1.01,9.01"), leer bei 6-K.
    punkte: str = ""
    beschreibung: str | None = None


def _zeitpunkt(annahme: str | None, tag: str | None) -> datetime | None:
    """Der Zeitpunkt der Annahme, ersatzweise der Tag der Einreichung.

    Die Annahmezeit ist die genauere Angabe und die, die zaehlt: ein 8-K um
    16:05 Uhr ist die Meldung nach Boersenschluss. Fehlt sie, bleibt der Tag,
    und der beginnt um Mitternacht - lieber ungenau als erfunden.
    """
    for text, muster in ((annahme, "%Y-%m-%dT%H:%M:%S.%f%z"), (annahme, "%Y-%m-%dT%H:%M:%S%z")):
        if not text:
            continue
        try:
            return datetime.strptime(text, muster)
        except ValueError:
            continue
    if annahme:
        try:
            return datetime.fromisoformat(annahme.replace("Z", "+00:00"))
        except ValueError:
            pass
    if tag:
        try:
            return datetime.combine(date.fromisoformat(tag), datetime.min.time(),
                                    tzinfo=timezone.utc)
        except ValueError:
            return None
    return None


def einreichungen(submissions: dict, cik: int, *, seit: date | None = None,
                  formulare: tuple[str, ...] = MELDEFORMULARE,
                  hoechstzahl: int = HOECHSTZAHL_JE_FIRMA) -> list[Einreichung]:
    """Die juengsten Ereignismeldungen aus der Einreichungsliste einer Firma.

    Liest ``filings.recent``, dieselbe Antwort, aus der ``letzte_einreichung``
    schon den juengsten Abschluss holt. Rein: dieselbe Antwort ergibt dieselbe
    Liste.
    """
    juengste = (submissions.get("filings") or {}).get("recent") or {}
    formular_liste = juengste.get("form") or []
    gefunden: list[Einreichung] = []

    for i, formular in enumerate(formular_liste):
        if formular not in formulare:
            continue

        def feld(name: str) -> str | None:
            werte = juengste.get(name) or []
            return werte[i] if i < len(werte) else None

        zeitpunkt = _zeitpunkt(feld("acceptanceDateTime"), feld("filingDate"))
        if zeitpunkt is None:
            continue
        if seit and zeitpunkt.date() < seit:
            continue

        kennung = feld("accessionNumber") or ""
        dokument = feld("primaryDocument")
        if not kennung or not dokument:
            continue

        gefunden.append(Einreichung(
            kennung=kennung,
            formular=formular,
            eingereicht_am=zeitpunkt,
            dokument_adresse=(f"https://www.sec.gov/Archives/edgar/data/{cik}/"
                              f"{kennung.replace('-', '')}/{dokument}"),
            punkte=feld("items") or "",
            beschreibung=feld("primaryDocDescription"),
        ))
        if len(gefunden) >= hoechstzahl:
            break
    return gefunden


def text_aus_dokument(roh: str | None) -> str | None:
    """Der Meldungstext ohne Deckblatt und ohne versteckten XBRL-Kopf.

    Zwei Sorten Rauschen stehen vor der Meldung: der Inline-XBRL-Kopf, in dem
    die maschinenlesbaren Angaben doppelt stehen, und das Deckblatt mit
    Anschrift, Boersenplatz und Ankreuzkaestchen. Beides ist bei jeder
    Einreichung gleich und sagt ueber diese eine nichts.

    Bei einem 8-K faengt die Meldung bei "Item 1.01" an, und die Ueberschrift
    bleibt stehen, weil sie sagt, worum es geht. Bei einem 6-K gibt es keine
    Punkte; dort endet das Deckblatt hinter dem Ankreuzfeld fuer Form 20-F
    und 40-F.

    Findet sich keine dieser Stellen, kommt der ganze Text zurueck - lieber
    zuviel als nichts, und was zuviel ist, sieht man ihm an.
    """
    if not roh:
        return None
    text = ohne_html(_IX_KOPF.sub(" ", roh))
    if not text:
        return None

    treffer = _PUNKT.search(text)
    if treffer:
        text = text[treffer.start():]
    else:
        for muster in _DECKBLATT_ENDE:
            # Das letzte Vorkommen, nicht das erste: "Form 40-F" steht einmal
            # im Satz, der das Ankreuzfeld ankuendigt, und einmal am Feld
            # selbst. Das Deckblatt endet am zweiten.
            stellen = list(muster.finditer(text[:DECKBLATT_FENSTER]))
            if stellen:
                text = text[stellen[-1].end():].lstrip(" .:;")
                break
    return text[:VOLLTEXT_HOECHSTLAENGE].strip() or None


def schlagzeile(einreichung: Einreichung, text: str | None) -> str:
    """Worueber die Meldung geht, in einer Zeile.

    Ein 8-K bringt seine Einordnung mit: die Punkte des Formulars sagen, um
    welche Art Ereignis es geht. Der erste Satz sagt, was genau passiert ist.
    Beides zusammen ist die Schlagzeile, die das Formular nicht hat.

    Ein 6-K hat keine Punkte, dafuer faengt es direkt mit dem Sachverhalt an
    ("On August 21, 2026, WISeKey announced the appointment of ...").
    """
    punkte = punkt_beschreibung(einreichung.punkte)
    satz = _erster_satz(text)
    if punkte and satz:
        zeile = f"{punkte}: {satz}"
    elif punkte:
        zeile = punkte
    elif satz:
        zeile = satz
    else:
        zeile = f"SEC-Pflichtmeldung {einreichung.formular}"
    if len(zeile) > SCHLAGZEILE_HOECHSTLAENGE:
        zeile = zeile[:SCHLAGZEILE_HOECHSTLAENGE - 1].rstrip() + "…"
    return zeile


def _saetze(text: str) -> list[str]:
    """In Saetze zerlegen, ohne an Abkuerzungen zu zerbrechen.

    Der Punkt in "Inc." und "U.S." sieht aus wie ein Satzende und ist keins.
    Er wird vor dem Trennen maskiert und danach zurueckgesetzt - einfacher
    als eine Regel, die beides in einem Durchgang unterscheidet, und leichter
    zu ergaenzen, wenn eine Abkuerzung fehlt.
    """
    maskiert = _ABKUERZUNG.sub(lambda t: t.group(1) + _MASKE, text)
    maskiert = _INITIAL.sub(lambda t: t.group(1) + _MASKE, maskiert)
    teile = _SATZENDE.split(maskiert.strip(), maxsplit=6)
    return [t.replace(_MASKE, ".").strip() for t in teile if t.strip()]


def _erster_satz(text: str | None) -> str | None:
    """Der erste Satz, der etwas sagt.

    Ein 8-K beginnt mit der Nummer des Punktes und seiner englischen
    Ueberschrift ("Item 1.01. Entry into a Material Definitive Agreement."),
    und beides steht schon in der Einordnung. Der erste *inhaltliche* Satz
    kommt danach: "On June 22, 2026, International Business Machines ...".

    Erkannt wird die Ueberschrift daran, dass sie keine Zahl enthaelt. Eine
    Meldung nennt fast immer ein Datum, einen Betrag oder eine Menge; eine
    Ueberschrift nennt eine Gattung ("Departure of Directors or Certain
    Officers; Election of Directors"). Findet sich gar kein Satz mit Zahl,
    gilt der erste - lieber eine Gattung als gar keine Zeile.
    """
    if not text:
        return None
    saetze = _saetze(_PUNKT.sub("", text, count=1).lstrip(" .:"))
    lang_genug = [s for s in saetze if len(s) >= 40]
    for satz in lang_genug:
        if any(z.isdigit() for z in satz):
            return satz
    if lang_genug:
        return lang_genug[0]
    return saetze[0] if saetze else None


class SecMeldungsquelle:
    """Pflichtmeldungen bei EDGAR als Nachrichtenquelle.

    Braucht zu jeder Firma ihre CIK - die steht nach dem Abschlussabruf in
    ``firma_cik``. Firmen ohne CIK werden uebergangen, nicht geraten: eine
    falsche CIK brauechte niemandem aufzufallen und wuerde die Meldungen
    einer fremden Firma unter der eigenen fuehren.

    Fehler einzelner Abrufe brechen den Lauf nicht ab; sie sammeln sich in
    ``probleme`` und stehen danach im Abrufprotokoll.
    """

    schluessel = "sec_edgar"

    def __init__(self, kontakt: str, ciks: dict[str, int],
                 *, seit: date | None = None,
                 hoechstzahl_je_firma: int = HOECHSTZAHL_JE_FIRMA,
                 quelle: EdgarQuelle | None = None) -> None:
        self._edgar = quelle or EdgarQuelle(kontakt)
        self._ciks = {k: v for k, v in ciks.items() if v}
        self._seit = seit
        self._hoechstzahl = hoechstzahl_je_firma
        self.probleme: list[str] = []

    def nachrichten_zu(self, auftraege: list[Nachrichtenauftrag]) -> list[RohNachricht]:
        meldungen: list[RohNachricht] = []
        for auftrag in auftraege:
            cik = self._ciks.get(auftrag.firmen_id or "")
            if not cik:
                continue
            submissions = self._edgar.einreichungsliste(cik)
            if not submissions:
                continue
            for eintrag in einreichungen(submissions, cik, seit=self._seit,
                                         hoechstzahl=self._hoechstzahl):
                roh = self._edgar.dokument(eintrag.dokument_adresse)
                text = text_aus_dokument(roh)
                meldungen.append(RohNachricht(
                    nachricht_id=f"{auftrag.isin}-sec-{eintrag.kennung.replace('-', '')}",
                    isin=auftrag.isin,
                    veroeffentlicht_am=eintrag.eingereicht_am,
                    schlagzeile=schlagzeile(eintrag, text),
                    zusammenfassung=None,
                    anbieter="SEC EDGAR",
                    url=eintrag.dokument_adresse,
                    quelle=self.schluessel,
                    sprache="en",
                    volltext=text,
                ))
        self.probleme.extend(self._edgar.probleme)
        return meldungen
