"""RSS lesen - ohne Bibliothek, weil das Format klein ist und die Bibliothek nicht.

Ein RSS-Kanal ist eine Liste von ``item``-Elementen mit Titel, Verweis,
Zeitpunkt und Beschreibung. Mehr wird hier nicht gebraucht, und was nicht
gebraucht wird, holt sich keine Abhaengigkeit ins Projekt.

Das Modul kennt kein Netz: es bekommt Text und gibt Eintraege zurueck. So
laesst es sich mit einer gespeicherten Antwort pruefen, ohne dass ein Test
irgendwo anklopft.
"""

from __future__ import annotations

import html
import re
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime


@dataclass(frozen=True)
class RssEintrag:
    titel: str
    link: str | None
    veroeffentlicht_am: datetime | None
    beschreibung: str | None = None
    #: Google News nennt den Verlag in einem eigenen ``source``-Element.
    quelle_name: str | None = None
    quelle_url: str | None = None
    kennung: str | None = None


_TAGS = re.compile(r"<[^>]+>")
_LEER = re.compile(r"\s+")


def ohne_html(text: str | None) -> str | None:
    """Auszeichnung entfernen, Entitaeten aufloesen, Leerraum glaetten."""
    if not text:
        return None
    sauber = _LEER.sub(" ", html.unescape(_TAGS.sub(" ", text))).strip()
    return sauber or None


def _zeitpunkt(text: str | None) -> datetime | None:
    """RFC-2822-Datum ("Sun, 30 Aug 2026 07:00:00 GMT") als bewusste Zeit.

    Ohne Zeitzone ist ein Zeitpunkt keiner. Fehlt sie, gilt UTC - das ist
    die Konvention von RSS, nicht eine Annahme dieses Projekts.
    """
    if not text:
        return None
    try:
        wert = parsedate_to_datetime(text.strip())
    except (TypeError, ValueError):
        return None
    if wert.tzinfo is None:
        wert = wert.replace(tzinfo=timezone.utc)
    return wert


def lies_rss(text: str) -> list[RssEintrag]:
    """Alle ``item``-Elemente eines RSS-2.0-Kanals.

    Ein Eintrag ohne Titel wird uebergangen: eine Meldung, die nicht sagt,
    worum es geht, ist keine.
    """
    try:
        wurzel = ET.fromstring(text)
    except ET.ParseError:
        return []

    eintraege: list[RssEintrag] = []
    for item in wurzel.iter("item"):
        titel = ohne_html(item.findtext("title"))
        if not titel:
            continue
        quelle = item.find("source")
        eintraege.append(RssEintrag(
            titel=titel,
            link=(item.findtext("link") or "").strip() or None,
            veroeffentlicht_am=_zeitpunkt(item.findtext("pubDate")),
            beschreibung=ohne_html(item.findtext("description")),
            quelle_name=ohne_html(quelle.text) if quelle is not None else None,
            quelle_url=quelle.get("url") if quelle is not None else None,
            kennung=(item.findtext("guid") or "").strip() or None,
        ))
    return eintraege
