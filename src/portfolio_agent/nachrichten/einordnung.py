"""Was fuer eine Meldung ist das, und handelt sie ueberhaupt von der Firma?

An einem einzigen Tag standen im Feed hundert Meldungen zu zwoelf Firmen.
Einundzwanzig davon waren Kursgeplauder ("IonQ-Aktie unter 38-Tage-Linie",
"IBM am 9.9. 3,38%, Volumen 82% normaler Tage"), erzeugt von Automaten, die
aus einem Kurs einen Satz machen. Sie sind keine Nachricht, sie sind eine
Zahl in Prosa - und im Briefing verdraengen sie das, was wirklich passiert
ist.

**Warum das hier gerechnet und nicht gelesen wird.** Ob in einer Schlagzeile
"Auftrag", "Kapitalerhoehung" oder "38-Tage-Linie" steht, ist Mustererkennung
und hat genau eine richtige Antwort. Ein Modell koennte es auch, aber dann
haengt die Reihenfolge des Briefings an einer Formulierung im Systemtext
statt an einer pruefbaren Regel. Die Einordnung gehoert damit auf dieselbe
Seite wie die Gewichte: in die Rechenschicht.

**Warum jede Einordnung ihre Begruendung mitbringt.** Eine Meldung, die
weggeraeumt wird, muss sagen koennen, warum. Sonst ist die einzige Art,
einen falschen Filter zu bemerken, das Fehlen von etwas - und Fehlendes
faellt nicht auf.

Zwei Fragen, zwei Funktionen. ``meldungsart`` fragt, *was* gemeldet wird;
``bezugsgrad`` fragt, *ueber wen*. Die zweite Frage stellt sich, weil eine
Suche nach dem Firmennamen auch faengt, was die Firma nur erwaehnt: "4
stocks to watch on Thursday: WPC, IBM, M, and META" steht im Feed unter IBM,
handelt aber von vier Firmen und keiner davon besonders.

Kein Netz, keine Datenbank, kein Zustand.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from .relevanz import kennwort

#: Die Arten, und zwar in ihrer Rangfolge fuers Briefing: was die Firma
#: getan hat, vor dem, was jemand darueber urteilt, vor dem, was sich nicht
#: einordnen liess, vor dem, was nur der Kurs war.
#:
#: Dass "unklar" ueber dem Kurskommentar steht, ist Absicht. Nicht eingeordnet
#: heisst nicht leer: in dieser Schublade liegen Aussagen von Vorstaenden und
#: laengere Betrachtungen, die kein Muster trifft. Sie ungeprueft nach unten
#: zu sortieren waere dieselbe Bequemlichkeit wie sie ungeprueft nach oben zu
#: sortieren.
ARTEN: tuple[str, ...] = ("ereignis", "einschaetzung", "unklar", "kurskommentar")

#: Die Grade, in denen eine Meldung von der Firma handelt.
BEZUEGE: tuple[str, ...] = ("haupt", "neben", "rand")


@dataclass(frozen=True)
class Einordnung:
    """Was gemeldet wird, und woran das erkannt wurde."""

    art: str
    begruendung: str


@dataclass(frozen=True)
class Bezug:
    """Wie sehr die Meldung von der Firma handelt, und woran das liegt."""

    grad: str
    begruendung: str


#: Die 8-K-Punkte der SEC, auf Deutsch. Eine Pflichtmeldung nach diesen
#: Punkten ist per Definition ein wesentliches Ereignis - deshalb braucht sie
#: keine Mustererkennung, sondern nur ein Nachschlagen. Was hier fehlt, ist
#: nicht unwichtig, sondern nur noch nicht uebersetzt; es bleibt als Code
#: stehen (siehe ``punkt_beschreibung``).
ACHT_K_PUNKTE: dict[str, str] = {
    "1.01": "Wesentliche Vertragsvereinbarung",
    "1.02": "Beendigung einer wesentlichen Vertragsvereinbarung",
    "1.03": "Insolvenz oder Zwangsverwaltung",
    "1.05": "Wesentlicher Cybersicherheitsvorfall",
    "2.01": "Abschluss eines Kaufs oder Verkaufs von Vermögenswerten",
    "2.02": "Geschäftsergebnis und Finanzlage",
    "2.03": "Neue finanzielle Verpflichtung",
    "2.04": "Vorzeitige Fälligkeit einer Verpflichtung",
    "2.05": "Kosten aus Restrukturierung oder Aufgabe von Geschäftsteilen",
    "2.06": "Wesentliche Wertminderung",
    "3.01": "Delisting oder verfehlte Notierungsanforderung",
    "3.02": "Nicht registrierte Ausgabe von Eigenkapital",
    "3.03": "Wesentliche Änderung der Aktionärsrechte",
    "4.01": "Wechsel des Abschlussprüfers",
    "4.02": "Früherer Abschluss nicht mehr belastbar",
    "5.01": "Kontrollwechsel",
    "5.02": "Wechsel im Vorstand oder Aufsichtsrat",
    "5.03": "Änderung der Satzung",
    "5.07": "Ergebnis der Hauptversammlung",
    "7.01": "Mitteilung nach Regulation FD",
    "8.01": "Sonstiges Ereignis",
    "9.01": "Abschlüsse und Anlagen",
}

#: Punkte, die fuer sich genommen nichts erzaehlen. 9.01 sagt nur, dass dem
#: Formular Anlagen beiliegen; 7.01 nur, dass etwas veroeffentlicht wurde.
#: Stehen sie allein, ist die Meldung duenn - steht ein anderer Punkt daneben,
#: traegt der die Auskunft.
PUNKTE_OHNE_INHALT: frozenset[str] = frozenset({"9.01", "7.01"})


def _muster(*teile: str) -> re.Pattern[str]:
    return re.compile("|".join(teile), re.IGNORECASE)


#: Was eine Firma tut oder ihr geschieht. Deutsch und Englisch nebeneinander,
#: weil der Feed in beiden Sprachen kommt und eine Trennung nach Sprache eine
#: zweite Tabelle mit denselben Begriffen waere.
_EREIGNIS = _muster(
    r"\bauftrag\b", r"\bauftr(ä|ae)ge\b", r"\bcontract\b", r"\bawarded\b",
    r"\bwins\b", r"\bgewinnt\b", r"\bvergibt\b", r"\bbestellung\b", r"\border\b",
    r"\breceives\b", r"\berh(ä|ae)lt\b", r"\bsecures\b",
    r"\b(ü|ue)bernahme\b", r"\bacquisition\b", r"\bacquires\b", r"\bmerger\b",
    r"\bfusion\b", r"\bverkauf\b", r"\bsells\b", r"\bdivest", r"\bstake\b",
    # "Einstieg" nur mit Ziel: "Einstieg bei Drone Volt" ist eine
    # Beteiligung, "Lohnt sich der Einstieg jetzt?" ist eine Anlagefrage.
    r"\bbeteiligung\b", r"\beinstieg (bei|von|in)\b", r"\bsteigt .{0,20}\bein\b",
    r"\bpartnership\b", r"\bpartnerschaft\b", r"\bkooperat", r"\bcooperat",
    r"\bcollaborat", r"\bjoint venture\b", r"\bteams up\b", r"\bb(ü|ue)ndnis\b",
    r"\blaunch(es|ed)?\b", r"\bunveil", r"\bintroduc(es|ing)\b", r"\bintros\b",
    r"\bdebuts\b", r"\bstellt .{0,25}\b(vor|auf)\b", r"\bstartet\b", r"\br(ö|oe)llt aus\b",
    r"\ber(ö|oe)ffnet\b", r"\bopens\b", r"\bestablish", r"\betablier",
    r"\bgr(ü|ue)nd(et|en|ung)\b", r"\bexpand(s|ed|ing)?\b", r"\berweitert\b", r"\bausbau\b",
    r"\bannounce(s|d|ment)?\b", r"\bank(ü|ue)ndig", r"\bk(ü|ue)ndigt .{0,15}\ban\b",
    r"\bgibt .{0,15}\bbekannt\b", r"\bmeldet\b", r"\bver(ö|oe)ffentlich",
    r"\bpublish(es|ed)?\b", r"\brelease(s|d)?\b", r"\blancier", r"\bbring(s|t|en)\b",
    r"\bto bring\b", r"\bdeal\b", r"\babkommen\b", r"\bmakes? .{0,25}available\b",
    r"\bquartalszahlen\b", r"\bjahreszahlen\b", r"\bearnings\b", r"\bresults\b",
    r"\bq[1-4]\b", r"\bumsatz\b", r"\brevenue\b", r"\bguidance\b",
    r"\bprognose (angehoben|gesenkt|best(ä|ae)tigt)\b", r"\bbilanz\b",
    r"\bernennt\b", r"\bappoints\b", r"\bnames? new\b", r"\btritt zur(ü|ue)ck\b",
    r"\bsteps down\b", r"\bresigns\b", r"\bnachfolge\b", r"\bvorstand\b",
    r"\bkapitalerh(ö|oe)hung\b", r"\boffering\b", r"\bplacement\b",
    r"\bwandelanleihe\b", r"\bconvertible\b", r"\bfunding\b", r"\bfinanzierung\b",
    r"\bzulassung\b", r"\bgenehmigung\b", r"\bapproval\b", r"\bclearance\b",
    r"\bpatent\b", r"\bzertifi", r"\bcertifica",
    r"\bklage\b", r"\blawsuit\b", r"\bsettlement\b", r"\bvergleich geschlossen\b",
    r"\binsolvenz\b", r"\bbankruptcy\b", r"\bdelisting\b",
    r"\block-?up\b", r"\bvereinbart\b", r"\bagreement\b", r"\bunterzeichnet\b",
    r"\binsider\b", r"\bstock sale\b", r"\baktienverkauf\b",
    r"\boption exercise\b", r"\bin betrieb\b", r"\bnimmt .{0,30}in betrieb\b",
    r"\bsigns\b", r"\bmou\b", r"\bvertrag\b",
)

#: Was jemand ueber die Aktie denkt. Bewusst getrennt vom Ereignis: eine
#: Hochstufung ist eine Meinung, kein Vorgang im Unternehmen - dieselbe
#: Trennung, aus der die Kennzahlen des Brokers das Analystenurteil
#: absichtlich nicht lesen.
_EINSCHAETZUNG = _muster(
    r"\bkursziel\b", r"\bprice target\b", r"\bfair value\b", r"\bgf value\b",
    r"\binitiates? coverage\b", r"\binitiates\b", r"\bnimmt .{0,20}bewertung auf\b",
    r"\bbewertung .{0,15}\bauf\b", r"\bstuft\b", r"\bupgrade[sd]?\b",
    r"\bdowngrade[sd]?\b", r"\bhochgestuft\b", r"\bherabgestuft\b",
    r"\bequal ?weight\b", r"\bover ?weight\b", r"\bunder ?weight\b",
    r"\boutperform\b", r"\bunderperform\b", r"\bbuy rating\b", r"\bhold rating\b",
    r"\banalyst", r"\bunterbewertet\b", r"\b(ü|ue)berbewertet\b",
    r"\bundervalued\b", r"\bovervalued\b", r"\bstill a buy\b", r"\bis it a buy\b",
    r"\bwhat it would take\b", r"\bkurspotenzial\b", r"\bpotential\b",
    r"\bk(ö|oe)nnte .{0,30}(steigen|erreichen)\b", r"\bcould (reach|hit|rise)\b",
    r"\bvorsichtige haltung\b", r"\beinsch(ä|ae)tzung\b",
    r"\blohnt sich\b", r"\bworth (buying|it)\b", r"\beinstieg jetzt\b",
)

#: Was der Kurs gemacht hat. Fast durchweg Automatentexte; sie sind der
#: groesste Posten im Feed und der kleinste an Auskunft.
_KURSKOMMENTAR = _muster(
    r"\baktie news\b", r"\baktie heute\b", r"\baktie: \b", r"\bam (abend|morgen|nachmittag|mittag)\b",
    r"\bim (plus|minus)\b", r"\bschlusskurs\b", r"\bv(o|ó)rb(ö|oe)rslich\b",
    r"\bnachb(ö|oe)rslich\b", r"\bvor b(ö|oe)rsenstart\b",
    r"\b\d+-tage-linie\b", r"\bgleitende[rn]? durchschnitt\b", r"\bwiderstand\b",
    r"\bunterst(ü|ue)tzung\b", r"\bchartanalyse\b", r"\btechnische[rns]? \w*analyse\b",
    r"\bshares? (fall|falls|rise|rises|jump|jumps|slip|slips|drop|drops|climb|climbs|surge|surges|tumble|tumbles|are up|are down)\b",
    r"\bstock (falls|rises|slips|jumps|drops|climbs|surges|tumbles|is down|is up|slides|gains)\b",
    r"\brkl?b? stock jumps\b", r"\bhaussiert\b", r"\bverliert\b", r"\bgewinnt an\b",
    r"\b\d+([.,]\d+)? ?(%|prozent) (plus|minus|im)\b", r"\bvolumen \d",
    r"\boptions flow\b", r"\bcall-to-put\b", r"\bstocks? to watch\b",
    r"\b(top )?(gainers|losers|movers)\b", r"\blatest stock price\b",
    r"\btrading ideas\b", r"\bwhy .{0,30}stock is (down|up)\b",
    r"\bzieht die aktie mit\b", r"\bkursdruck\b", r"\bkurssprung\b",
)

#: Wo eine Firma nur als Sponsor oder Gastgeber auftaucht.
_RAND = _muster(
    r"\bpresented by\b", r"\bsponsored by\b", r"\bpowered by\b",
    r"\bpr(ä|ae)sentiert von\b", r"\bbrought to you by\b",
)

#: Drei oder mehr Kuerzel in einer Aufzaehlung: "WPC, IBM, M, and META".
#: Zwei waeren zu wenig - "IBM, NASA launch ..." ist eine Meldung ueber zwei
#: Beteiligte, keine Liste.
_KUERZELLISTE = re.compile(
    r"\b[A-Z]{1,5}\b\s*,\s*\b[A-Z]{1,5}\b\s*,\s*(?:and\s+|und\s+)?\b[A-Z]{1,5}\b")

_KEIN_WORT = re.compile(r"[^0-9A-Za-zÄÖÜäöüß]+")


def punkt_beschreibung(punkte: str | None) -> str:
    """Die 8-K-Punkte als lesbarer Satzanfang.

    >>> punkt_beschreibung("2.02,9.01")
    'Geschaeftsergebnis und Finanzlage'
    >>> punkt_beschreibung("9.01")
    'Abschluesse und Anlagen'
    >>> punkt_beschreibung("1.01,5.02")
    'Wesentliche Vertragsvereinbarung, Wechsel im Vorstand oder Aufsichtsrat'
    """
    if not punkte:
        return ""
    einzeln = [p.strip() for p in punkte.split(",") if p.strip()]
    tragend = [p for p in einzeln if p not in PUNKTE_OHNE_INHALT] or einzeln
    return ", ".join(ACHT_K_PUNKTE.get(p, f"Punkt {p}") for p in tragend)


#: Quellen, deren Meldungen per Definition Ereignisse sind. Wer bei der
#: Aufsicht einreicht, meldet ein wesentliches Ereignis - das ist der Zweck
#: des Formulars, nicht eine Vermutung ueber seinen Inhalt.
PFLICHTQUELLEN: frozenset[str] = frozenset({"sec_edgar"})


def meldungsart(schlagzeile: str | None, *, punkte: str | None = None,
                quelle: str | None = None) -> Einordnung:
    """Ereignis, Einschaetzung, Kurskommentar - oder unklar.

    Liegen 8-K-Punkte vor oder kommt die Meldung von der Aufsicht, entscheidet
    das: eine Pflichtmeldung an die SEC ist ein Ereignis, weil das Gesetz das
    so definiert, und nicht, weil ein Muster gegriffen hat.

    Ansonsten gilt die Rangfolge Ereignis vor Einschaetzung vor Kurs. Das ist
    Absicht: "Rocket Lab stock rises on new solar cell launch" ist eine
    Produktmeldung mit Kursrahmen, nicht umgekehrt - die Solarzelle ist die
    Nachricht, der Kurs ihre Verpackung.

    >>> meldungsart("Volatus Aerospace Receives Canadian Defence Contract").art
    'ereignis'
    >>> meldungsart("IonQ-Aktie unter 38-Tage-Linie").art
    'kurskommentar'
    >>> meldungsart("Morgan Stanley Initiates Coinbase at Equalweight").art
    'einschaetzung'
    >>> meldungsart("Coinbase CEO Says Bitcoin Has Bottomed").art
    'unklar'
    """
    if punkte:
        return Einordnung("ereignis", f"SEC-Pflichtmeldung: {punkt_beschreibung(punkte)}")
    if quelle in PFLICHTQUELLEN:
        return Einordnung("ereignis", "Pflichtmeldung an die Aufsicht")
    if not schlagzeile:
        return Einordnung("unklar", "keine Schlagzeile")
    for art, muster in (("ereignis", _EREIGNIS), ("einschaetzung", _EINSCHAETZUNG),
                        ("kurskommentar", _KURSKOMMENTAR)):
        treffer = muster.search(schlagzeile)
        if treffer:
            return Einordnung(art, f"Muster „{treffer.group(0).strip()}“")
    return Einordnung("unklar", "kein Muster getroffen")


def bezugsgrad(schlagzeile: str | None, name: str) -> Bezug:
    """Handelt die Meldung von der Firma, oder nennt sie sie nur?

    Drei Faelle, in dieser Reihenfolge geprueft:

    *Rand* - die Firma steht als Sponsor dabei ("presented by IBM"). Das ist
    Werbung, keine Meldung.

    *Neben* - die Schlagzeile zaehlt Kuerzel auf ("WPC, IBM, M, and META"),
    oder sie fuehrt vor einem Doppelpunkt ein anderes Thema ein und nennt die
    Firma erst danach ("Lockheed Martin-Aktie: Was haben Quantencomputer von
    IBM mit Ruestung zu tun?"). In beiden Faellen ist die Firma Beiwerk.

    *Haupt* - alles andere.

    Absichtlich grob: die Frage ist nicht, wie wichtig die Meldung ist,
    sondern nur, ob sie ueberhaupt von dieser Firma handelt.

    >>> bezugsgrad("Watch the US Open presented by IBM", "IBM").grad
    'rand'
    >>> bezugsgrad("4 stocks to watch: WPC, IBM, M, and META", "IBM").grad
    'neben'
    >>> bezugsgrad("Lockheed Martin-Aktie: Was haben Quantencomputer von IBM damit zu tun?", "IBM").grad
    'neben'
    >>> bezugsgrad("IBM und NASA starten KI-Modell", "IBM").grad
    'haupt'
    """
    if not schlagzeile:
        return Bezug("rand", "keine Schlagzeile")

    treffer = _RAND.search(schlagzeile)
    if treffer:
        return Bezug("rand", f"Sponsorenhinweis „{treffer.group(0).strip()}“")

    liste = _KUERZELLISTE.search(schlagzeile)
    if liste:
        return Bezug("neben", f"Aufzählung „{liste.group(0).strip()}“")

    stelle = _erste_stelle(schlagzeile, name)
    if stelle is None:
        # Der Feed hat die Meldung unter dieser Firma gefuehrt, die
        # Schlagzeile nennt sie aber nicht - moeglich, wenn der Verlag den
        # Namen nur im Text fuehrt. Nicht "haupt", aber auch kein Grund,
        # sie wegzuwerfen.
        return Bezug("neben", "Name steht nicht in der Schlagzeile")

    doppelpunkt = schlagzeile.find(":")
    if 0 <= doppelpunkt < stelle:
        vorspann = schlagzeile[:doppelpunkt]
        return Bezug("neben", f"Name erst nach „{vorspann.strip()}:“")

    return Bezug("haupt", "Name steht vorn")


def _erste_stelle(schlagzeile: str, name: str) -> int | None:
    """Wo das Kennwort der Firma zum ersten Mal als eigenes Wort steht."""
    gesucht = kennwort(name)
    if not gesucht:
        return None
    teile = gesucht.split()
    muster = re.compile(
        r"(?<![0-9A-Za-zÄÖÜäöüß])" + r"[^0-9A-Za-zÄÖÜäöüß]+".join(re.escape(t) for t in teile)
        + r"(?![0-9A-Za-zÄÖÜäöüß])",
        re.IGNORECASE)
    treffer = muster.search(schlagzeile)
    return treffer.start() if treffer else None
