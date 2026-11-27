"""Google News als Nachrichtenquelle - per RSS, ohne Schluessel.

**Warum Google News und nicht eine Nachrichten-API.** Die ueblichen
Anbieter (NewsAPI, Marketaux, Finnhub) verlangen einen Schluessel, deckeln die
Abrufe je Tag und liefern im kostenlosen Tarif Meldungen mit einem Tag
Verzoegerung oder nur amerikanische Titel. Google News buendelt Hunderte
Verlage in beiden Sprachen, die hier zaehlen, nennt den Verlag zu jeder
Meldung und ist ueber RSS ohne Anmeldung lesbar. Der Preis: keine
Zusammenfassung (die "description" ist nur der Verweis noch einmal) und
Verweise, die ueber Google umgeleitet werden.

**Was diese Quelle nicht tut.** Sie liest keine Artikel und bewertet keine.
Sie stellt je Firma und Sprache eine Suchanfrage, prueft, ob die Schlagzeile
die Firma nennt (siehe relevanz.py), und gibt zurueck, was uebrig bleibt.

Ein Fehlschlag bei einer Anfrage bricht die uebrigen nicht ab: er wird
gemerkt (``probleme``) und im Abrufprotokoll vermerkt.
"""

from __future__ import annotations

import hashlib
import logging
import time
from datetime import datetime, timezone
from urllib.parse import quote_plus

import httpx

from ..abruf.quelle import Nachrichtenauftrag, RohNachricht
from .lesen import RssEintrag, lies_rss
from .relevanz import nennt_firma, suchname

protokoll = logging.getLogger(__name__)

#: Sprache -> Parameter der Google-News-Ausgabe. Deutsch fuer die hiesige
#: Presse, Englisch, weil die meisten gehaltenen Firmen dort berichtet werden.
SPRACHEN: dict[str, str] = {
    "de": "hl=de&gl=DE&ceid=DE:de",
    "en": "hl=en-US&gl=US&ceid=US:en",
}

ZEITRAUM_TAGE = 14
ANTWORTFRIST = 15.0
#: Google antwortet auf eine Salve gleichartiger Anfragen mit 429. Ein kurzer
#: Abstand ist billiger als ein Wiederholungslauf.
PAUSE_S = 0.5
_KOPF = {"User-Agent": "Mozilla/5.0 (portfolio-agent; RSS-Leser)"}


def suchadresse(name: str, sprache: str, zeitraum_tage: int = ZEITRAUM_TAGE) -> str:
    """Die RSS-Adresse einer Suche: Name in Anfuehrungszeichen, Zeitfenster.

    Die Anfuehrungszeichen verlangen die Wortfolge, nicht die Woerter irgendwo;
    ``when:`` begrenzt das Fenster serverseitig, was den Abruf klein haelt.
    """
    frage = quote_plus(f'"{suchname(name)}" when:{zeitraum_tage}d')
    return f"https://news.google.com/rss/search?q={frage}&{SPRACHEN[sprache]}"


def _ohne_verlag(titel: str, verlag: str | None) -> str:
    """Google haengt den Verlag an den Titel: "... - Reuters". Der steht
    schon in seinem eigenen Feld."""
    if verlag and titel.endswith(f" - {verlag}"):
        return titel[: -len(verlag) - 3].rstrip()
    return titel


def als_nachrichten(
    auftrag: Nachrichtenauftrag, sprache: str, eintraege: list[RssEintrag],
) -> list[RohNachricht]:
    """Aus RSS-Eintraegen Meldungen zur Firma - und nur zur Firma.

    Die Kennung haengt an Googles Artikelkennung, ersatzweise am Verweis:
    dieselbe Meldung beim naechsten Abruf ist dann dieselbe Zeile, nicht
    eine zweite.
    """
    ergebnis: list[RohNachricht] = []
    for eintrag in eintraege:
        if eintrag.veroeffentlicht_am is None:
            continue
        titel = _ohne_verlag(eintrag.titel, eintrag.quelle_name)
        if not nennt_firma(titel, auftrag.name):
            continue
        schluessel = eintrag.kennung or eintrag.link or titel
        kennung = hashlib.sha1(schluessel.encode("utf-8")).hexdigest()[:16]
        ergebnis.append(RohNachricht(
            nachricht_id=f"{auftrag.isin}-gn-{kennung}",
            isin=auftrag.isin,
            veroeffentlicht_am=eintrag.veroeffentlicht_am,
            schlagzeile=titel,
            zusammenfassung=None,
            anbieter=eintrag.quelle_name,
            url=eintrag.link,
            quelle="google_news",
            sprache=sprache,
        ))
    return ergebnis


class GoogleNewsQuelle:
    schluessel = "google_news"

    def __init__(
        self,
        sprachen: tuple[str, ...] = ("de", "en"),
        zeitraum_tage: int = ZEITRAUM_TAGE,
        client: httpx.Client | None = None,
        pause_s: float = PAUSE_S,
    ) -> None:
        unbekannt = set(sprachen) - SPRACHEN.keys()
        if unbekannt:
            raise ValueError(f"Sprache nicht vorgesehen: {sorted(unbekannt)}")
        self.sprachen = sprachen
        self.zeitraum_tage = zeitraum_tage
        self._client = client
        self._pause_s = pause_s
        #: Was schiefging, je Anfrage ein Satz. Wird nach dem Lauf gelesen.
        self.probleme: list[str] = []

    def nachrichten_zu(self, auftraege: list[Nachrichtenauftrag]) -> list[RohNachricht]:
        client = self._client or httpx.Client(timeout=ANTWORTFRIST, headers=_KOPF,
                                              follow_redirects=True)
        ergebnis: list[RohNachricht] = []
        erste = True
        try:
            for auftrag in auftraege:
                for sprache in self.sprachen:
                    if not erste and self._pause_s:
                        time.sleep(self._pause_s)
                    erste = False
                    ergebnis.extend(self._eine_suche(client, auftrag, sprache))
        finally:
            if self._client is None:
                client.close()
        return ergebnis

    def _eine_suche(self, client: httpx.Client, auftrag: Nachrichtenauftrag,
                    sprache: str) -> list[RohNachricht]:
        adresse = suchadresse(auftrag.name, sprache, self.zeitraum_tage)
        try:
            antwort = client.get(adresse)
            antwort.raise_for_status()
        except httpx.HTTPError as fehler:
            grund = f"{auftrag.name} ({sprache}): {fehler}"
            self.probleme.append(grund)
            protokoll.warning("Google News: %s", grund)
            return []
        eintraege = lies_rss(antwort.text)
        gefunden = als_nachrichten(auftrag, sprache, eintraege)
        protokoll.info("Google News %s (%s): %d Einträge, %d zur Firma",
                       auftrag.name, sprache, len(eintraege), len(gefunden))
        return gefunden


def jetzt() -> datetime:
    return datetime.now(timezone.utc)
