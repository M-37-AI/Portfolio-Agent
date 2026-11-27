"""Der volle Abruf an einem Stueck - fuer den Dienst und fuer den Knopf.

Bis hierher stand dieser Ablauf im Skript ``skripte/abruf.py`` und nur dort.
Solange ihn nur der naechtliche Dienst ausloeste, war das richtig. Sobald ihn
auch die Oberflaeche ausloesen kann, waeren es zwei Ablaeufe, die sich
auseinanderentwickeln - und der Unterschied faellt erst auf, wenn die Zahlen
vom Knopf andere sind als die vom Dienst. Deshalb steht er jetzt hier, und
beide rufen dieselbe Funktion.

Gedruckt wird hier nichts. Wer den Lauf anstoesst, entscheidet selbst, was er
damit anzeigt: das Skript schreibt Zeilen, die Oberflaeche eine Antwort.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from datetime import date, timedelta

from ..datenbank import abfrage, eine_zeile
from ..finanzen.edgar import EdgarQuelle
from ..nachrichten.google_news import GoogleNewsQuelle
from ..nachrichten.sec_meldungen import SecMeldungsquelle
from .lauf import Laufergebnis, fuehre_abruf_aus, hole_abschluesse, hole_nachrichten

protokoll = logging.getLogger(__name__)

#: Wieviele Tage der Buchungsabruf zurueckgreift, gerechnet ab der juengsten
#: schon erfassten Buchung. Abrechnungen werden gelegentlich nachtraeglich
#: eingebucht; ohne Ueberlappung fehlten genau die.
UEBERLAPPUNG_TAGE = 7


@dataclass(frozen=True)
class Vollzug:
    """Was ein voller Lauf gebracht hat - Zahlen, keine Saetze."""

    ergebnis: Laufergebnis
    #: Neue Meldungen ueber die Nachrichtenquellen neben dem Broker.
    neue_meldungen: int = 0
    #: Neue Abschlusswerte aus den SEC-Berichten.
    neue_abschluesse: int = 0
    #: Was aus dem Briefing wurde, als Satz fuers Protokoll. ``None`` heisst,
    #: es war nicht eingeschaltet - das ist die Vorgabe.
    briefing: str | None = None

    def als_json(self) -> dict:
        e = self.ergebnis
        return {
            "stichtag": e.stichtag.isoformat(),
            "erfolgreich": e.erfolgreich,
            "positionen": e.positionen,
            "transaktionen": e.transaktionen,
            "kurse": e.kurse,
            "kurspunkte": e.kurspunkte,
            "dokumente": e.dokumente,
            "nachrichten": e.nachrichten,
            "neue_meldungen": self.neue_meldungen,
            "ereignisse": e.ereignisse,
            "kennzahlen": e.kennzahlen,
            "abschluesse": e.abschluesse,
            "neue_abschluesse": self.neue_abschluesse,
            "briefing": self.briefing,
            "fondsbestaende": sum(e.fondsbestaende.values()),
            "neue_firmen": len(e.neue_firmen),
            "warnungen": e.warnungen,
        }


def buchungen_ab(tage: int | None, tag: date) -> date | None:
    """Ab wann Buchungen geholt werden.

    Der Erstlauf braucht die volle Historie: ohne alle Kaeufe gibt es keine
    FIFO-Lage, und eine halbe FIFO-Lage waere schlimmer als keine. Danach
    reicht ein Fenster ab der juengsten bereits erfassten Buchung, mit ein paar
    Tagen Ueberlappung fuer nachtraeglich eingebuchte Abrechnungen.

    ``tage=0`` heisst ausdruecklich "alles", nicht "nichts".
    """
    if tage is not None:
        return tag - timedelta(days=tage) if tage > 0 else None

    juengste = eine_zeile("select max(datum) as datum from transaktion")
    if not juengste or juengste["datum"] is None:
        protokoll.info("Keine Buchungen erfasst - es wird die volle Historie geholt.")
        return None
    return juengste["datum"] - timedelta(days=UEBERLAPPUNG_TAGE)


def nachrichtenquellen(konf) -> list:
    """Google News immer, die SEC-Pflichtmeldungen sobald ein Kontakt da ist.

    Die Presse berichtet ueber Ereignisse, die SEC meldet sie. Beides
    nebeneinander, nicht statt einander: nur zwoelf der fuenfzehn Einzelwerte
    reichen ueberhaupt bei der SEC ein.

    Ohne SEC_KONTAKT bleibt der Schritt aus, und das steht im Protokoll -
    die SEC verlangt eine erreichbare Adresse im Kopf jeder Anfrage.
    """
    quellen = [GoogleNewsQuelle()]
    if not konf.sec_kontakt:
        protokoll.info("SEC_KONTAKT nicht gesetzt - keine Pflichtmeldungen von der SEC.")
        return quellen
    ciks = {z["firmen_id"]: z["cik"] for z in
            abfrage("select firmen_id, cik from firma_cik where cik is not null")}
    if not ciks:
        protokoll.info("Noch keine SEC-Nummern zugeordnet - Pflichtmeldungen kommen "
                       "beim naechsten Lauf, nach dem Abschlussabruf.")
        return quellen
    quellen.append(SecMeldungsquelle(konf.sec_kontakt, ciks))
    return quellen


def schreibe_briefing(konf, ergebnis: Laufergebnis, *, heute: date) -> str:
    """Das Briefing zum eben geholten Feed - wenn es eingeschaltet ist.

    Der einzige Schritt des Laufs, bei dem etwas ausser Haus geht, das nicht
    schon dort war: die Schlagzeilen gehen an ein Sprachmodell. Deshalb hat er
    einen eigenen Schalter und nicht nur den, der das Modell einrichtet.

    Das Fenster ist nicht fest, sondern die Luecke seit dem letzten Briefing -
    faellt der Dienst uebers Wochenende aus, greift der Montag drei Tage
    zurueck. Dieselbe Ueberlegung wie beim Buchungsfenster.

    Zurueck kommt immer ein Satz, nie eine Ausnahme: ein Modell, das nicht
    antwortet, ist eine Warnung am Lauf, kein gescheiterter Lauf. Die Zahlen
    stehen dann alle, nur der Text fehlt.
    """
    from ..kommentar.briefing import (
        briefingfenster, briefinglage, erstelle_briefing, letztes_briefing,
        merke_meldungen)
    from ..kommentar.manager import speichere_kommentar
    from ..kommentar.modell import modell_aus_konfiguration

    modell, grund = modell_aus_konfiguration(
        konf.kommentar_modell, konf.anthropic_api_key, konf.ollama_adresse)
    if modell is None:
        protokoll.info("Kein Briefing: %s", grund)
        return f"nicht geschrieben - {grund}"

    tage = briefingfenster(heute, letztes_briefing())
    lage = briefinglage(tage, stichtag=heute)
    if lage is None or not lage.eingaben["meldungen"]:
        return f"nichts zu briefen - keine Geschichten in {tage} Tag(en)"

    try:
        briefing = erstelle_briefing(modell, lage, heute=heute)
    except Exception as fehler:  # noqa: BLE001 - der Lauf steht deswegen nicht still
        protokoll.exception("Briefing fehlgeschlagen")
        ergebnis.warnungen.append(f"Briefing: Modell antwortet nicht: {fehler}")
        return "fehlgeschlagen"

    speichere_kommentar(briefing)
    merke_meldungen(briefing.datum, lage.kennungen)
    for hinweis in briefing.hinweise:
        # Die Pruefregeln machen den Text nicht ungueltig, aber ungeprueft
        # gelesen gehoert er nicht - und nachts liest ihn niemand.
        ergebnis.warnungen.append(f"Briefing: {hinweis}")
    return (f"{len(lage.eingaben['meldungen'])} Geschichten aus {tage} Tag(en), "
            f"{len(briefing.text.split())} Woerter, {briefing.modell}")


def voller_lauf(konf, quelle, *, stichtag: date, transaktionen_seit: date | None,
                mit_fondsbestaenden: bool = True,
                cik_erneut: bool = False) -> Vollzug:
    """Broker, dann Presse, dann Abschluesse - in dieser Reihenfolge.

    Die Reihenfolge ist keine Geschmacksfrage: die Nachrichtenquellen brauchen
    die Positionen von eben, sonst wissen sie nicht, wonach sie suchen sollen.

    Ein Fehlschlag bei Presse oder Abschluessen ist eine Warnung, kein
    gescheiterter Lauf - die Zahlen sind dann da, nur die Auskunft drumherum
    fehlt. Der Broker dagegen traegt den Schnappschuss; faellt er aus, gibt es
    keinen, und das sagt ``Vollzug.ergebnis.erfolgreich``.
    """
    try:
        ergebnis = fuehre_abruf_aus(
            quelle, stichtag=stichtag, transaktionen_seit=transaktionen_seit,
            mit_fondsbestaenden=mit_fondsbestaenden,
        )
    finally:
        # Websocket und Ereignisschleife gehoeren geschlossen, auch wenn
        # mittendrin etwas schiefgeht.
        schliessen = getattr(quelle, "schliessen", None)
        if schliessen:
            schliessen()

    neue_meldungen = hole_nachrichten(nachrichtenquellen(konf), ergebnis)

    neue_abschluesse = 0
    if konf.sec_kontakt:
        neue_abschluesse = hole_abschluesse(
            EdgarQuelle(konf.sec_kontakt), ergebnis, cik_erneut=cik_erneut)
    else:
        protokoll.info("SEC_KONTAKT nicht gesetzt - keine Abschluesse von der SEC.")

    # Zuletzt, und nur mit Schnappschuss: das Briefing braucht die Gewichte
    # von eben, sonst kann es die Geschichten nicht nach Bedeutung ordnen.
    briefing = None
    if konf.briefing_im_tageslauf and ergebnis.erfolgreich:
        briefing = schreibe_briefing(konf, ergebnis, heute=stichtag)
    elif konf.briefing_im_tageslauf:
        briefing = "nicht geschrieben - kein Schnappschuss"

    return Vollzug(ergebnis=ergebnis, neue_meldungen=neue_meldungen,
                   neue_abschluesse=neue_abschluesse, briefing=briefing)
