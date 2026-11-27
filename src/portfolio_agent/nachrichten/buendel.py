"""Dieselbe Geschichte einmal zaehlen.

Am 10. September 2026 stand die Meldung, dass IBM und die NASA ein
Mondmodell veroeffentlichen, fuenfzehnmal im Feed - in zwei Sprachen, von
fuenfzehn Verlagen, jedes Mal anders formuliert. Die Entdopplung in der
Datenbank greift nur bei wortgleichen Schlagzeilen und liess alle fuenfzehn
stehen.

Fuer das Briefing ist das teuer in beide Richtungen: fuenfzehn Zeilen
Eingabe fuer eine Auskunft, und ein Modell, das die Bündelung selbst
erledigen muss, waehrend es eigentlich lesen sollte.

**Wo die Grenze dieser Funktion liegt, und warum sie dort liegt.** Innerhalb
einer Sprache reicht Zeichenzaehlen: gleiche Geschichte, gleiche Woerter.
Ueber Sprachgrenzen hinweg reicht es nicht - "Kartierung von Eis und
Kratern" und "map ice and craters" haben kein Wort gemeinsam. Was bleibt,
sind Anker: Namen in Grossbuchstaben und Zahlen, die eine Uebersetzung
ueberstehen (NASA, ETH, RKLB, 2,36 / 2.36). Zwei geteilte Anker gelten als
dieselbe Geschichte, einer nicht - sonst haenge an "NASA" jede Meldung, in
der die NASA vorkommt.

Was danach uebrig bleibt, ist Aufgabe des Modells. Es kann Sprachen, diese
Funktion kann nur Zeichen zaehlen, und aus fuenfzehn Meldungen zwei zu
machen ist der Teil, der sich rechnen laesst. Rechnen und Lesen bleiben zwei
Berufe, auch hier.

Kein Netz, keine Datenbank, kein Zustand.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import datetime, timedelta

from .relevanz import kennwort

#: Wie weit zwei Meldungen zeitlich auseinanderliegen duerfen und trotzdem
#: dieselbe Geschichte sind. Eine Pressemitteilung am Morgen und ihre
#: Aufbereitung am Abend gehoeren zusammen; dieselbe Formulierung drei Tage
#: spaeter ist eine neue Meldung ueber etwas Aehnliches.
FENSTER_STUNDEN = 36

#: Ab welcher Wortueberschneidung zwei Schlagzeilen dieselbe Geschichte sind.
#: Gemessen als Jaccard-Mass auf den Inhaltswoertern. An einem echten Tag
#: aus dem Depot-Feed trennt 0,4 die Mondmeldung sauber vom Quantenrechner
#: und legt zugleich neun Fassungen derselben Mondmeldung zusammen; 0,5
#: liess Umformulierungen desselben Satzes auseinanderfallen.
WORTSCHWELLE = 0.4

#: Wieviel Wortueberschneidung genuegt, wenn zusaetzlich ein Anker geteilt
#: wird. Ein gemeinsamer Eigenname senkt die Anforderung an den Rest.
WORTSCHWELLE_MIT_ANKER = 0.2

#: Fuellwoerter, die in jeder zweiten Schlagzeile stehen und deshalb nichts
#: darueber sagen, ob zwei von derselben Sache handeln.
FUELLWOERTER: frozenset[str] = frozenset({
    "der", "die", "das", "den", "dem", "des", "ein", "eine", "einen", "einer",
    "eines", "und", "oder", "aber", "mit", "von", "vom", "zu", "zur", "zum",
    "für", "fuer", "auf", "aus", "bei", "nach", "über", "ueber", "unter",
    "vor", "im", "in", "an", "am", "ist", "sind", "wird", "werden", "hat",
    "haben", "sich", "als", "auch", "noch", "wie", "was", "dass", "es",
    "the", "a", "an", "and", "or", "but", "with", "of", "to", "for", "on",
    "in", "at", "by", "from", "as", "is", "are", "was", "were", "be", "been",
    "it", "its", "that", "this", "new", "neue", "neuen", "neues", "neu",
    "aktie", "aktien", "stock", "stocks", "shares", "inc", "corp", "ag", "sa",
})

_KEIN_WORT = re.compile(r"[^0-9A-Za-zÄÖÜäöüß]+")
#: Zahlen werden vor dem Worttrennen gelesen, sonst zerfaellt "2,36" in zwei.
_ZAHL = re.compile(r"\d[\d.,]*\d|\d")
_GROSS = re.compile(r"^[A-ZÄÖÜ0-9]{2,6}$")
#: Ein Eigenname in gemischter Schreibung: "Lockheed", "Zurich", "Neutron".
#: Er ueberlebt die Uebersetzung unveraendert, waehrend "Quantencomputer" und
#: "quantum computer" nichts gemein haben.
_EIGENNAME = re.compile(r"^[A-ZÄÖÜ][a-zäöüß]{3,}$")

#: Wie ein Boersenkuerzel in einer Schlagzeile geschrieben wird: "(RKLB)",
#: "$IBM", "(NASDAQ:RGTI)". Wo eine Meldung so etwas fuehrt, ist es das
#: Kuerzel der Firma, um die es geht - eine zweite Art, ihren Namen zu sagen.
_KUERZEL = re.compile(
    r"\((?:NASDAQ|NYSE|NYSEAMERICAN|OTC|OTCQB|TSX|TSXV|CSE|FRA|ETR|EPA)\s*:\s*([A-Z.]{1,6})\)"
    r"|\(([A-Z]{2,5})\)"
    r"|\$([A-Z]{2,5})\b"
    r"|\b(?:NASDAQ|NYSE|OTC|TSX|TSXV|FRA|ETR|EPA)\s*:\s*([A-Z.]{1,6})\b")


@dataclass(frozen=True)
class Buendel:
    """Eine Geschichte und alle Meldungen, die sie erzaehlen."""

    #: Kennung der Meldung, die das Buendel vertritt.
    vertreter: str
    #: Alle Kennungen, aeltestes zuerst. Enthaelt den Vertreter.
    kennungen: tuple[str, ...]
    #: Woran die Zusammenlegung haengt - je Zusammenlegung ein Satz.
    begruendungen: tuple[str, ...] = ()

    @property
    def anzahl(self) -> int:
        return len(self.kennungen)


def _woerter(text: str | None) -> set[str]:
    """Inhaltswoerter einer Schlagzeile, grob auf Stammform gebracht.

    Das angehaengte englische Plural-s faellt weg, damit "solar cell" und
    "solar cells" dasselbe Wort sind. Deutsche Mehrzahlformen bleiben stehen:
    sie unterscheiden sich zu verschieden, als dass eine Regel sie faende,
    und eine falsche Stammform verbindet mehr, als sie zusammenfuehrt.
    """
    if not text:
        return set()
    gefunden: set[str] = set()
    for wort in _KEIN_WORT.split(text):
        schluessel = wort.casefold()
        if len(wort) <= 2 or schluessel in FUELLWOERTER:
            continue
        if len(schluessel) > 4 and schluessel.endswith("s") and schluessel.isascii():
            schluessel = schluessel[:-1]
        gefunden.add(schluessel)
    return gefunden


def anker(text: str | None, name: str | None = None) -> set[str]:
    """Die Zeichen, die eine Uebersetzung ueberstehen.

    Kuerzel und Eigennamen in Grossbuchstaben (NASA, ETH, RKLB) und Zahlen,
    von Trennzeichen befreit, damit "2,36" und "2.36" dasselbe sind.

    Der eigene Firmenname faellt heraus. Er steht in jeder Meldung zu dieser
    Firma und wuerde deshalb alles mit allem verbinden.

    >>> sorted(anker("IBM and NASA release model at ETH Zurich", "IBM"))
    ['ETH', 'NASA']
    >>> sorted(anker("Backlog von 2,36 Mrd. USD", None))
    ['236', 'USD']
    """
    if not text:
        return set()
    eigen = {t.casefold() for t in (kennwort(name) or "").split()} if name else set()
    gefunden: set[str] = set()
    for zahl in _ZAHL.findall(text):
        ziffern = re.sub(r"[.,]", "", zahl)
        if len(ziffern) >= 2:
            gefunden.add(ziffern)
    for wort in _KEIN_WORT.split(text):
        if not wort or wort.casefold() in eigen or wort.isdigit():
            continue
        if _GROSS.match(wort):
            gefunden.add(wort)
        elif _EIGENNAME.match(wort) and wort.casefold() not in FUELLWOERTER:
            # Gross geschrieben und ausgeschrieben. Im Deutschen trifft das
            # auch Hauptwoerter, und das ist hier kein Schaden: zwei deutsche
            # Meldungen ueber denselben Vorgang benutzen dieselben Woerter.
            # Ueber Sprachgrenzen traegt nur, was wirklich ein Name ist -
            # "Lockheed" steht in beiden Sprachen so da, "Quantencomputer"
            # und "quantum computer" haben nichts gemein.
            gefunden.add(wort)
    return gefunden


def _jaccard(a: set[str], b: set[str]) -> float:
    if not a or not b:
        return 0.0
    return len(a & b) / len(a | b)


def eigene_kuerzel(meldungen: list[dict]) -> set[str]:
    """Die Boersenkuerzel, mit denen die Firma in ihren Schlagzeilen steht.

    Ein Kuerzel ist der Name in kurz, und der eigene Name taugt nicht als
    Anker: "RKLB" stand an einem Tag ueber der Solarzellen-Meldung und ueber
    der Betrachtung zum Auftragsbestand und verband beide zu einer Geschichte,
    die es nicht gab.

    Gelesen wird das Kuerzel dort, wo es als Kuerzel geschrieben ist - in
    Klammern, nach einem Dollarzeichen, hinter dem Boersenplatz. Einmal so
    gefunden, faellt es fuer alle Schlagzeilen dieser Firma aus, auch fuer
    die, die es blank hinschreiben.

    Bewusst keine Haeufigkeitsregel: wie oft ein Anker vorkommt, haengt davon
    ab, wieviele fremde Meldungen zufaellig im selben Stapel liegen. Dann
    haette dieselbe Meldung bei zwoelf Firmen im Feed ein anderes Ergebnis als
    bei einer, und das waere kein Verfahren, sondern ein Zufall.

    >>> sorted(eigene_kuerzel([{"schlagzeile": "Backlog Lift Rocket Lab (RKLB)"},
    ...                        {"schlagzeile": "RKLB Stock Jumps on Solar Cell"}]))
    ['RKLB']
    """
    gefunden: set[str] = set()
    for meldung in meldungen:
        for treffer in _KUERZEL.finditer(meldung.get("schlagzeile") or ""):
            kuerzel = next(g for g in treffer.groups() if g)
            gefunden.add(kuerzel.replace(".", ""))
    return gefunden


def _passt(a: dict, b: dict, name: str | None,
           eigene: frozenset[str] | set[str] = frozenset(),
           *, streng: bool = False) -> str | None:
    """Erzaehlen zwei Meldungen dieselbe Geschichte? Wenn ja: warum.

    Gibt die Begruendung zurueck oder None. Eine Begruendung statt eines
    Wahrheitswerts, weil eine falsche Zusammenlegung sonst nur als
    verschwundene Meldung sichtbar waere.
    """
    zeit_a, zeit_b = a.get("veroeffentlicht_am"), b.get("veroeffentlicht_am")
    if isinstance(zeit_a, datetime) and isinstance(zeit_b, datetime):
        if abs(zeit_a - zeit_b) > timedelta(hours=FENSTER_STUNDEN):
            return None

    woerter_a, woerter_b = _woerter(a.get("schlagzeile")), _woerter(b.get("schlagzeile"))
    anteil = _jaccard(woerter_a, woerter_b)
    if anteil >= WORTSCHWELLE:
        gemeinsam = sorted(woerter_a & woerter_b)[:4]
        return f"gleiche Wörter ({anteil:.0%}): {', '.join(gemeinsam)}"

    anker_a = anker(a.get("schlagzeile"), name) - set(eigene)
    anker_b = anker(b.get("schlagzeile"), name) - set(eigene)
    geteilt = anker_a & anker_b
    if len(geteilt) >= 2:
        return f"gemeinsame Anker: {', '.join(sorted(geteilt))}"
    if not streng and geteilt and anteil >= WORTSCHWELLE_MIT_ANKER:
        return f"Anker {', '.join(sorted(geteilt))} und {anteil:.0%} gleiche Wörter"
    return None


def buendel(meldungen: list[dict], name: str | None = None,
            *, wichtigkeit=None) -> list[Buendel]:
    """Meldungen zu Geschichten zusammenlegen, aelteste zuerst.

    Erwartet je Meldung ``nachricht_id``, ``schlagzeile`` und moeglichst
    ``veroeffentlicht_am``. Alle Meldungen muessen zu derselben Firma
    gehoeren - ueber Firmen hinweg zu buendeln waere eine Behauptung darueber,
    dass zwei Depotwerte dieselbe Nachricht haben, und das entscheidet die
    Zuordnung, nicht diese Funktion.

    Verglichen wird gegen den Vertreter eines Buendels, nicht gegen jedes
    Mitglied. Sonst wandert eine Kette von je aehnlichen Meldungen alles in
    einen Topf: A gleicht B, B gleicht C, und am Ende steht die Mondmeldung
    zusammen mit dem Quantenrechner, weil ein Artikel beides erwaehnte.

    ``wichtigkeit`` waehlt den Vertreter: eine Funktion, die zu einer Meldung
    eine Sortiergroesse liefert (groesser ist besser). Ohne sie vertritt die
    aelteste - wer zuerst berichtet hat, hat berichtet.
    """
    geordnet = sorted(meldungen, key=lambda m: (m.get("veroeffentlicht_am") is None,
                                                m.get("veroeffentlicht_am") or 0,
                                                m.get("nachricht_id") or ""))
    eigene = eigene_kuerzel(geordnet)
    gruppen: list[list[dict]] = []
    gruende: list[list[str]] = []

    for meldung in geordnet:
        for gruppe, grund in zip(gruppen, gruende):
            # Gegen den Vertreter mit dem gewoehnlichen Mass, gegen die
            # uebrigen Mitglieder nur mit dem strengen. So findet eine spaete
            # Umformulierung ihre Geschichte auch dann, wenn sie mit der
            # ersten Fassung wenig gemein hat - ohne dass eine Kette von je
            # entfernt aehnlichen Meldungen alles in einen Topf zieht.
            begruendung = _passt(gruppe[0], meldung, name, eigene)
            if not begruendung:
                for weiteres in gruppe[1:]:
                    begruendung = _passt(weiteres, meldung, name, eigene, streng=True)
                    if begruendung:
                        break
            if begruendung:
                gruppe.append(meldung)
                grund.append(begruendung)
                break
        else:
            gruppen.append([meldung])
            gruende.append([])

    ergebnis: list[Buendel] = []
    for gruppe, grund in zip(gruppen, gruende):
        if wichtigkeit is not None:
            vertreter = max(gruppe, key=wichtigkeit)
        else:
            vertreter = gruppe[0]
        ergebnis.append(Buendel(
            vertreter=vertreter["nachricht_id"],
            kennungen=tuple(m["nachricht_id"] for m in gruppe),
            begruendungen=tuple(grund),
        ))
    return ergebnis


def buendel_je_firma(meldungen: list[dict], namen: dict[str, str] | None = None,
                     *, wichtigkeit=None) -> list[Buendel]:
    """Wie ``buendel``, aber ueber einen Feed mit mehreren Firmen.

    Gruppiert zuerst nach ``firmen_id`` und buendelt innerhalb jeder Firma.
    ``namen`` liefert je Firmenkennung den Namen, damit der eigene Name als
    Anker ausfaellt.
    """
    nach_firma: dict[str, list[dict]] = {}
    for meldung in meldungen:
        nach_firma.setdefault(meldung.get("firmen_id") or "", []).append(meldung)

    ergebnis: list[Buendel] = []
    for firmen_id, gruppe in nach_firma.items():
        name = (namen or {}).get(firmen_id)
        ergebnis.extend(buendel(gruppe, name, wichtigkeit=wichtigkeit))
    return ergebnis
