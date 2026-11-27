"""Das morgendliche Briefing - der Lese-Teil, nachdem gerechnet wurde.

Der Feed lieferte an einem Tag hundert Meldungen zu zwoelf Firmen. Neunzehn
davon waren Kursgeplauder aus Automatenfedern, fuenfzehn waren dieselbe
Mondmeldung in zwei Sprachen, und drei handelten gar nicht von der Firma, unter
der sie standen. Was uebrig bleibt, ist ein Dutzend Geschichten.

Dieses Modul macht aus dem einen das andere, bevor ein Modell etwas zu sehen
bekommt:

* ``einordnung`` trennt Ereignis, Einschaetzung, Kurskommentar und unklar,
* ``buendel`` legt dieselbe Geschichte zusammen,
* ``anbieter`` sagt, wer Automat und wer Redaktion ist,
* ``bezugsgrad`` wirft weg, was die Firma nur erwaehnt,
* und die Tabelle ``briefing_meldung`` sagt, was gestern schon dranstand.

Alles davon ist Rechnen: Muster, Mengen, Haeufigkeiten, jede Entscheidung mit
Begruendung und nachrechenbar. Uebrig bleibt fuers Modell, was nur Lesen
loesen kann - aus einem Dutzend Geschichten einen Text machen, der sagt, was
zaehlt.

**Was weggeraeumt wird, wird gezaehlt.** Der Prompt bekommt nicht nur die
uebrig gebliebenen Meldungen, sondern auch die Zahl der ausgelassenen und den
Grund. Ein Filter, dessen Wirkung niemand sieht, ist ein Filter, dem niemand
widersprechen kann.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from datetime import date, datetime
from decimal import Decimal
from typing import Any

from ..datenbank import abfrage, ausfuehren, eine_zeile
from ..nachrichten.anbieter import rang as anbieterrang
from ..nachrichten.anbieter import stufe as anbieterstufe
from ..nachrichten.buendel import buendel_je_firma
from ..nachrichten.einordnung import ARTEN, bezugsgrad, meldungsart
from .manager import Kommentar, _ANWEISUNGEN
from .modell import Sprachmodell

PROMPT_VERSION = "briefing-2"

#: Arten, die einzeln in den Prompt gehen. Kurskommentar wird gezaehlt, nicht
#: aufgezaehlt: neunzehn Zeilen "Aktie im Plus" verdraengen im Text die eine
#: Zeile, die eine Nachricht ist.
ARTEN_IM_PROMPT: frozenset[str] = frozenset({"ereignis", "einschaetzung", "unklar"})

#: Wieviel Volltext je Meldung in den Prompt geht. Eine Pflichtmeldung ist
#: oft mehrere tausend Zeichen lang, und der Anfang traegt die Auskunft:
#: was, wer, wann. Der Rest ist Vertragswerk.
INHALT_HOECHSTLAENGE = 1500

#: Wieviele Geschichten hoechstens in den Prompt gehen, groesste Gewichte und
#: Ereignisse zuerst. Ein Briefing, das fuenfzig Geschichten abarbeitet, ist
#: keins.
HOECHSTZAHL_GESCHICHTEN = 30

SYSTEM = """Du bist ein Nachrichtenredakteur und bereitest für den Inhaber eines privaten Wertpapierdepots ein morgendliches Briefing zu seinen Positionen vor.
Du schreibst auf Deutsch, nüchtern, in ganzen Sätzen.

Die Meldungen sind vorsortiert. Jede trägt:
- "art": ereignis (die Firma hat etwas getan oder ihr ist etwas geschehen), einschaetzung (jemand urteilt über die Aktie), unklar (nicht einzuordnen).
- "gewicht": Anteil der Firma am Depot.
- "inhalt": der gelesene Text der Meldung, wo es einen gibt. Fehlt er, ist die Schlagzeile alles, was vorliegt.
- "quelle": sec_edgar ist die Pflichtmeldung des Unternehmens an die Aufsicht, also die Sache selbst; die übrigen sind Presse.
- "weitere_fassungen": wie viele weitere Verlage dieselbe Geschichte gebracht haben.
- "neu": false heißt, diese Geschichte stand schon in einem früheren Briefing.

Regeln:
- Du arbeitest ausschließlich mit den Meldungen, die dir gegeben werden. Was dort nicht steht, weißt du nicht - du ergänzt keine Marktlage, keine Kursreaktion und keine Hintergründe aus eigenem Wissen.
- Du gibst keine Kauf-, Verkaufs- oder Umschichtungsanweisungen und keine Kursprognosen. Du fasst zusammen, ordnest ein und benennst, was zu beobachten ist - die Bewertung trifft der Inhaber.
- Die Reihenfolge richtet sich nach Bedeutung fürs Depot: ein Ereignis vor einer Einschätzung, ein großes Gewicht vor einem kleinen, eine Pflichtmeldung vor einem Bericht darüber.
- Die Vorsortierung hat gleichlautende Fassungen schon zusammengelegt, aber nicht jede: wo zwei Meldungen erkennbar dasselbe Ereignis meinen, fasse sie zu einer Aussage zusammen, statt es zweimal zu erzählen.
- Wo "inhalt" vorliegt, nutze ihn: das ist der Unterschied zwischen einer Zeile und einem Absatz, und er darf sich im Text zeigen. Wo er fehlt, bleib bei dem, was die Schlagzeile hergibt, und erfinde nichts dazu - auch nicht, wenn die Schlagzeile mitten im Wort abbricht.
- Jede Aussage bekommt einen Markdown-Link [Wort oder Zahl](url) auf die "url" der Meldung, aus der sie stammt, direkt im Satz.
- Was "neu": false trägt, ist eine Fortsetzung, keine Neuigkeit. Nenne es nur, wenn es einen neuen Stand gibt, und dann als Fortsetzung.
- Der Abschnitt "Am Rand" nennt in ein bis zwei Sätzen, was ausgelassen wurde ("ausgelassen" in der Eingabe, gemessen an "im_fenster") - Zahl und Grund, ohne Aufzählung.
- Du kennst nur die Firmen, zu denen eine Meldung vorliegt. Schreibe nicht so, als kenntest du das übrige Depot.
- Struktur, mit diesen Überschriften als Markdown (###): Überblick, Im Fokus, Weitere Meldungen, Am Rand.
- Kein festes Wortlimit - die Länge folgt dem, was an Inhalt vorliegt. Zu einer Meldung mit "inhalt" gehören ein bis drei Sätze, zu einer reinen Schlagzeile höchstens einer."""

_ABSCHNITTE = ("Überblick", "Im Fokus", "Weitere Meldungen", "Am Rand")
_LINK = re.compile(r"\[[^\]]*\]\(([^)]+)\)")
_WORTGRENZE = re.compile(r"[^0-9A-Za-zÄÖÜäöüß]+")


@dataclass
class Briefinglage:
    """Was aus dem Feed geworden ist - die Eingabe und was sie ausgelassen hat."""

    eingaben: dict[str, Any]
    #: Kennungen aller Meldungen, die im Prompt stehen, samt ihrer Buendel.
    kennungen: tuple[str, ...] = ()
    hinweise: list[str] = field(default_factory=list)


def _quote(wert) -> str | None:
    return None if wert is None else f"{float(wert) * 100:.1f} %"


def baue_eingaben(meldungen: list[dict], gewichte: dict[str, Decimal | float],
                  *, namen: dict[str, str] | None = None,
                  stufen: dict[str, str] | None = None,
                  bereits_gemeldet: set[str] | None = None,
                  stichtag: date | None = None,
                  zeitraum_tage: int = 1,
                  hoechstzahl: int = HOECHSTZAHL_GESCHICHTEN) -> Briefinglage:
    """Aus dem Feed die Geschichten, die ein Briefing wert sind.

    Rein: dieselben Meldungen ergeben dieselbe Eingabe. Kein Netz, keine
    Datenbank - die Tabellen (Gewichte, Anbieterstufen, Gedaechtnis) kommen
    als Argumente herein, damit sich die ganze Kette ohne Postgres pruefen
    laesst.

    Die Reihenfolge im Prompt ist die Rangfolge des Briefings, nicht die der
    Uhr: Art zuerst, dann Gewicht, dann Zeit. Ein Modell soll nicht sortieren
    muessen, was sich rechnen laesst.
    """
    namen = namen or {}
    stufen = stufen or {}
    bereits = bereits_gemeldet or set()

    behalten: list[dict] = []
    ausgelassen = {"kurskommentar": 0, "nur_erwaehnt": 0, "automatentext": 0}

    for meldung in meldungen:
        # Der Feed liefert den Zeitpunkt als Text, weil er auch die Seite und
        # das MCP-Werkzeug bedient und dort JSON herauskommt. Fuer die
        # Buendelung braucht es einen Zeitpunkt, sonst greift ihr Zeitfenster
        # nie und zwei Wochen alte Meldungen gelten als dieselbe Geschichte.
        meldung = {**meldung, "veroeffentlicht_am": _als_zeitpunkt(
            meldung.get("veroeffentlicht_am"))}
        firmen_id = meldung.get("firmen_id") or ""
        name = namen.get(firmen_id) or meldung.get("firma") or ""
        bezug = bezugsgrad(meldung.get("schlagzeile"), name)
        if bezug.grad == "rand":
            ausgelassen["nur_erwaehnt"] += 1
            continue

        art = meldungsart(meldung.get("schlagzeile"), quelle=meldung.get("quelle")).art
        if art not in ARTEN_IM_PROMPT:
            ausgelassen["kurskommentar"] += 1
            continue
        if art != "ereignis" and anbieterstufe(meldung.get("anbieter"), stufen) == "automat":
            # Ein Automat, der kein Ereignis meldet, meldet nichts: "Lohnt
            # sich der Einstieg jetzt?" und "GF Value sagt ueberbewertet"
            # sind erzeugte Texte ueber einen Kurs. Meldet derselbe Automat
            # einen Auftrag, bleibt er stehen - dann traegt er eine Tatsache,
            # gleich wer sie aufgeschrieben hat. Eine Redaktion bekommt den
            # Zweifel auch ohne Ereignis, ein Automat nicht.
            ausgelassen["automatentext"] += 1
            continue

        behalten.append({**meldung, "_art": art, "_bezug": bezug.grad, "_name": name})

    def wichtigkeit(m: dict) -> tuple:
        """Wer eine Geschichte vertritt: mit Volltext, dann Primaerquelle, dann frueh."""
        return (bool(m.get("volltext")), anbieterrang(m.get("anbieter"), stufen),
                -(m.get("veroeffentlicht_am") or datetime.max).timestamp()
                if isinstance(m.get("veroeffentlicht_am"), datetime) else 0)

    gebuendelt = buendel_je_firma(behalten, namen, wichtigkeit=wichtigkeit)
    nach_kennung = {m["nachricht_id"]: m for m in behalten}

    geschichten: list[tuple[tuple, dict, tuple[str, ...]]] = []
    for gruppe in gebuendelt:
        vertreter = nach_kennung[gruppe.vertreter]
        firmen_id = vertreter.get("firmen_id") or ""
        gewicht = gewichte.get(firmen_id)
        art = vertreter["_art"]
        neu = not any(k in bereits for k in gruppe.kennungen)
        inhalt = (vertreter.get("volltext") or "").strip() or None
        if inhalt and len(inhalt) > INHALT_HOECHSTLAENGE:
            inhalt = inhalt[:INHALT_HOECHSTLAENGE].rstrip() + " […]"

        eintrag = {
            "firma": vertreter["_name"] or vertreter.get("firma"),
            "gewicht": _quote(gewicht),
            "veroeffentlicht_am": _als_text(vertreter.get("veroeffentlicht_am")),
            "schlagzeile": vertreter.get("schlagzeile"),
            "inhalt": inhalt,
            "art": art,
            "anbieter": vertreter.get("anbieter"),
            "quelle": vertreter.get("quelle"),
            "url": vertreter.get("url"),
            "weitere_fassungen": gruppe.anzahl - 1,
            "neu": neu,
        }
        if vertreter["_bezug"] != "haupt":
            eintrag["nur_am_rand_genannt"] = True

        ordnung = (ARTEN.index(art), -float(gewicht or 0), 0 if neu else 1,
                   -_zeitwert(vertreter.get("veroeffentlicht_am")))
        geschichten.append((ordnung, eintrag, gruppe.kennungen))

    geschichten.sort(key=lambda g: g[0])
    if len(geschichten) > hoechstzahl:
        # Was gelesen wurde, wird nicht abgeschnitten. Meldungen mit Volltext
        # sind das Knappste im Feed - an einem Tag drei von hundert - und der
        # einzige Grund, warum das Briefing mehr sagen kann als die
        # Schlagzeile. Sie am Deckel zu verlieren hiesse, den Abruf umsonst
        # gemacht zu haben.
        mit_inhalt = [g for g in geschichten if g[1]["inhalt"]]
        uebrige = [g for g in geschichten if not g[1]["inhalt"]]
        platz = max(0, hoechstzahl - len(mit_inhalt))
        behalten_geschichten = mit_inhalt + uebrige[:platz]
        ausgelassen["nicht_mehr_untergebracht"] = len(geschichten) - len(behalten_geschichten)
        behalten_geschichten.sort(key=lambda g: g[0])
        geschichten = behalten_geschichten

    eingaben = {
        "stichtag": (stichtag or date.today()).isoformat(),
        "zeitraum_tage": zeitraum_tage,
        # Womit die Vorsortierung angefangen hat. Ohne diese Zahl kann das
        # Briefing nicht sagen, wieviel es weggelassen hat - und dann steht
        # entweder gar nichts darueber im Text oder eine geratene Zahl.
        "im_fenster": {"meldungen": len(meldungen),
                       "firmen": len({m.get("firmen_id") for m in meldungen
                                      if m.get("firmen_id")})},
        "meldungen": [eintrag for _, eintrag, _ in geschichten],
        "ausgelassen": {**{k: v for k, v in ausgelassen.items() if v},
                        "hinweis": "Kursmeldungen ohne Nachrichtenwert, Meldungen, "
                                   "die die Firma nur erwaehnen, und weitere Fassungen "
                                   "derselben Geschichte."},
    }
    kennungen = tuple(k for _, _, gruppe in geschichten for k in gruppe)
    return Briefinglage(eingaben=eingaben, kennungen=kennungen)


def _als_zeitpunkt(wert) -> datetime | None:
    if isinstance(wert, datetime):
        return wert
    if isinstance(wert, str):
        try:
            return datetime.fromisoformat(wert)
        except ValueError:
            return None
    return None


def _als_text(wert) -> str | None:
    if isinstance(wert, datetime):
        return wert.isoformat()
    return str(wert) if wert else None


def _zeitwert(wert) -> float:
    return wert.timestamp() if isinstance(wert, datetime) else 0.0


def baue_prompt(eingaben: dict[str, Any]) -> str:
    anzahl = len(eingaben.get("meldungen") or [])
    firmen = len({m.get("firma") for m in eingaben.get("meldungen") or []})
    return (f"Hier sind die Geschichten der letzten {eingaben.get('zeitraum_tage')} "
            f"Tage zu Firmen aus deinem Depot: {anzahl} zu {firmen} Firmen, "
            "vorsortiert und entdoppelt, als JSON. Gewichte sind Anteile am "
            "Gesamtdepot. Firmen ohne Meldung stehen nicht darin - ueber die "
            "Zusammensetzung des Depots hinaus weisst du nichts.\n\n"
            + json.dumps(eingaben, ensure_ascii=False, indent=1)
            + "\n\nSchreibe das Morgen-Briefing.")


def pruefe_text(text: str, eingaben: dict[str, Any]) -> list[str]:
    """Hinweise zum geschriebenen Text - der Pruefstein, gegen den er laeuft.

    Geprueft wird nur, was sich mechanisch pruefen laesst: Anweisungen,
    fehlende Abschnitte, Firmen und Verweise, die in der Eingabe nicht
    vorkamen. Ob der Text gut ist, prueft das nicht - dass er nichts erfunden
    hat, schon.
    """
    hinweise: list[str] = []

    for treffer in _ANWEISUNGEN.finditer(text):
        hinweise.append(f"Klingt wie eine Anweisung: „{treffer.group(0)}“")

    fehlend = [h for h in _ABSCHNITTE if f"### {h}" not in text and f"## {h}" not in text]
    if fehlend:
        hinweise.append("Abschnitte fehlen: " + ", ".join(fehlend))

    meldungen = eingaben.get("meldungen") or []
    erlaubte_adressen = {m.get("url") for m in meldungen if m.get("url")}
    for adresse in set(_LINK.findall(text)):
        if adresse not in erlaubte_adressen:
            hinweise.append(f"Verweis steht in keiner Meldung: {adresse[:80]}")

    verdaechtig = sorted(_grossgeschriebene(text) - _grossgeschriebene(_eingabetext(eingaben)))
    if verdaechtig:
        hinweise.append("Kuerzel steht in keiner Meldung: " + ", ".join(verdaechtig[:5]))

    return hinweise


def _eingabetext(eingaben: dict[str, Any]) -> str:
    """Alles, was dem Modell an Text vorlag - Schlagzeilen, Inhalte, Namen."""
    teile: list[str] = []
    for meldung in eingaben.get("meldungen") or []:
        teile.extend(str(meldung.get(feld) or "")
                     for feld in ("firma", "schlagzeile", "inhalt", "anbieter"))
    return " ".join(teile)


def _grossgeschriebene(text: str) -> set[str]:
    """Kuerzel in durchgaengiger Grossschreibung - NVDA, NASA, SEC.

    Der einfachste Weg, eine Firma zu erfinden, ist ihr Kuerzel. Verglichen
    wird gegen alles, was in der Eingabe stand: was dort vorkam, darf im Text
    stehen, alles andere ist ein Hinweis.

    Bewusst eng: nur Grossbuchstaben ab drei Zeichen. Deutsche Substantive
    sind gross geschrieben und waeren sonst samt und sonders verdaechtig.
    Verweise bleiben aussen vor, in ihnen steht Zufaelliges aus der Adresse.
    """
    ohne_verweise = _LINK.sub(" ", text)
    return {w for w in re.findall(r"\b[A-ZÄÖÜ]{3,6}\b", ohne_verweise)}


def merke_meldungen(datum: date, kennungen: tuple[str, ...] | list[str]) -> None:
    """Was in diesem Briefing stand - damit das naechste es als Fortsetzung kennt.

    Der Tag wird ersetzt, nicht ergaenzt. Ein Briefing desselben Tages
    ueberschreibt das vorige (``kommentar`` hat einen Schluessel aus Art und
    Datum), und dann gehoeren auch die Kennungen des vorigen nicht mehr dazu -
    sonst stuende im Gedaechtnis eine Geschichte, die in keinem Text mehr
    vorkommt.
    """
    ausfuehren("delete from briefing_meldung where datum = %(d)s", {"d": datum})
    for kennung in set(kennungen):
        ausfuehren(
            "insert into briefing_meldung (datum, nachricht_id) values (%(d)s, %(n)s) "
            "on conflict do nothing", {"d": datum, "n": kennung})


def bereits_gemeldet(tage: int = 14, ohne: date | None = None) -> set[str]:
    """Kennungen aus den letzten Briefings.

    Vierzehn Tage, weil eine Geschichte laenger nicht nachhallt und die Menge
    sonst nur waechst. Wer aelter ist, gilt wieder als neu - und das ist
    richtig: was nach drei Wochen wieder auftaucht, ist ein neuer Anlass.

    ``ohne`` laesst einen Tag aus, und dieser Tag ist im Regelfall heute. Wer
    ein Briefing neu schreiben laesst, bekaeme sonst eins, in dem jede
    Geschichte eine Fortsetzung ist - Fortsetzung des Textes, den er gerade
    ersetzt.
    """
    return {z["nachricht_id"] for z in abfrage(
        "select nachricht_id from briefing_meldung "
        "where datum >= current_date - make_interval(days => %(t)s) "
        "and (%(ohne)s::date is null or datum <> %(ohne)s)",
        {"t": tage, "ohne": ohne})}


def letztes_briefing() -> date | None:
    """Wann zuletzt eins geschrieben wurde - die Luecke ist das Fenster."""
    zeile = eine_zeile("select max(datum) as datum from kommentar where art = 'briefing'")
    return zeile["datum"] if zeile else None


#: Wie weit ein Briefing hoechstens zurueckgreift, wenn der Lauf ausgefallen
#: ist. Vier Tage decken ein langes Wochenende. Was laenger her ist, ist keine
#: Nachricht mehr - dann steht es besser im Feed als im Briefing.
FENSTER_HOECHSTENS = 4


def briefingfenster(heute: date, letztes: date | None,
                    hoechstens: int = FENSTER_HOECHSTENS) -> int:
    """Wieviele Tage das naechste Briefing umfasst.

    Dieselbe Ueberlegung wie beim Buchungsfenster: der Lauf schliesst die
    Luecke, die der ausgefallene vorige gelassen hat. Faellt der Dienst am
    Wochenende aus, greift der Montag drei Tage zurueck statt einen.

    Ohne vorheriges Briefing ist es ein Tag. Der Feed reicht Wochen zurueck,
    und ein erstes Briefing ueber alles darin waere kein Briefing, sondern ein
    Archiv.

    >>> briefingfenster(date(2026, 9, 14), date(2026, 9, 11))
    3
    >>> briefingfenster(date(2026, 9, 14), None)
    1
    >>> briefingfenster(date(2026, 9, 14), date(2026, 9, 14))
    1
    """
    if letztes is None:
        return 1
    return max(1, min(hoechstens, (heute - letztes).days))


def erstelle_briefing(modell: Sprachmodell, lage: Briefinglage,
                      heute: date | None = None) -> Kommentar:
    text = modell.antworte(SYSTEM, baue_prompt(lage.eingaben))
    return Kommentar(art="briefing", datum=heute or date.today(), modell=modell.name,
                     prompt_version=PROMPT_VERSION, text=text, eingaben=lage.eingaben,
                     hinweise=pruefe_text(text, lage.eingaben))


def masszahlen(eingaben: dict[str, Any]) -> dict[str, Any]:
    """Die Maszzeile ueber dem Text: woraus er entstanden ist.

    Rein gerechnet aus der Eingabe, die beim Text liegt - nicht aus dem, was
    heute im Feed steht. Ein Briefing von gestern ist gegen die Meldungen von
    gestern geschrieben, und die Zeile darueber muss dasselbe sagen.

    Die Zahl, die hier am meisten traegt, ist ``ausgelassen``: sie stellt die
    zwanzig Geschichten neben die dreihundert Meldungen, aus denen sie kommen.
    Wer sie nicht sieht, haelt das Briefing fuer den Feed.

    >>> masszahlen({"stichtag": "2026-09-10", "zeitraum_tage": 2,
    ...             "im_fenster": {"meldungen": 316, "firmen": 15},
    ...             "meldungen": [{"firma": "IonQ", "inhalt": "..."},
    ...                           {"firma": "IonQ", "inhalt": None}],
    ...             "ausgelassen": {"kurskommentar": 34, "hinweis": "..."}})["geschichten"]
    2
    """
    meldungen = eingaben.get("meldungen") or []
    fenster = eingaben.get("im_fenster") or {}
    # Der Hinweis ist ein Satz, keine Zahl - er steht in derselben Ablage und
    # wuerde eine Summe ueber alle Werte zum Absturz bringen.
    ausgelassen = {schluessel: wert
                   for schluessel, wert in (eingaben.get("ausgelassen") or {}).items()
                   if isinstance(wert, int)}
    return {
        "stichtag": eingaben.get("stichtag"),
        "zeitraum_tage": eingaben.get("zeitraum_tage"),
        "im_fenster": fenster.get("meldungen"),
        "firmen_im_fenster": fenster.get("firmen"),
        "geschichten": len(meldungen),
        "firmen": len({m.get("firma") for m in meldungen if m.get("firma")}),
        "mit_volltext": sum(1 for m in meldungen if m.get("inhalt")),
        "fortsetzungen": sum(1 for m in meldungen if m.get("neu") is False),
        "ausgelassen": sum(ausgelassen.values()),
        "ausgelassen_je_grund": ausgelassen,
    }


#: Wieviele Meldungen aus dem Feed geholt werden, bevor vorsortiert wird. Der
#: Deckel liegt hoch: was hier abgeschnitten wird, kann die Vorsortierung nicht
#: mehr zaehlen, und dann stimmt die Zahl im Abschnitt "Am Rand" nicht.
FEEDFENSTER = 800


def briefinglage(tage: int = 1, hoechstzahl: int = HOECHSTZAHL_GESCHICHTEN,
                 stichtag: date | None = None) -> Briefinglage | None:
    """Die Lage aus der Datenbank holen und vorsortieren.

    Der eine Weg vom Depot zur Eingabe - das Skript und das Dashboard nehmen
    ihn beide. Zwei Fassungen wuerden zwei verschiedene Briefings erzeugen,
    je nachdem, wer es anstoesst.

    Ohne Schnappschuss gibt es keine Gewichte, und ohne Gewichte keine
    Rangfolge: dann ``None`` statt einer Eingabe, die so tut, als haette sie
    eine.
    """
    from ..speicher import (
        depotpositionen, firmennamen, nachrichtenfeed, neuester_schnappschuss)

    schnappschuss = neuester_schnappschuss()
    if schnappschuss is None:
        return None
    kennung = schnappschuss["schnappschuss_id"]

    positionen = depotpositionen(kennung)
    gesamt = sum((p.wert_eur for p in positionen), Decimal(0))
    gewichte: dict[str, Decimal] = {}
    for position in positionen:
        # Ein Fonds hat keine Nachrichten - seine Firmen schon, aber die
        # stehen ueber die Durchschau schon einzeln in den Gewichten.
        if position.art == "fonds" or not position.firmen_id:
            continue
        anteil = (position.wert_eur / gesamt) if gesamt else Decimal(0)
        gewichte[position.firmen_id] = gewichte.get(position.firmen_id, Decimal(0)) + anteil

    stufen = {z["anbieter"]: z["stufe"] for z in
              abfrage("select anbieter, stufe from anbieterstufe")}

    heute = stichtag or date.today()
    return baue_eingaben(
        nachrichtenfeed(kennung, tage, None, FEEDFENSTER), gewichte,
        namen=firmennamen(), stufen=stufen,
        # Ohne heute: ein zweites Briefing am selben Tag ersetzt das erste,
        # und dann waere darin jede Geschichte die Fortsetzung des Textes,
        # den es gerade ersetzt.
        bereits_gemeldet=bereits_gemeldet(ohne=heute),
        stichtag=heute, zeitraum_tage=tage, hoechstzahl=hoechstzahl)
