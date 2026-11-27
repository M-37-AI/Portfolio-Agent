"""Welcher Verlag ueberhaupt etwas erzaehlt.

Drei Sorten von Absendern stehen im Feed nebeneinander, und die Daten
unterscheiden sie nicht:

*primaer* - das Unternehmen selbst oder die Aufsicht. Eine Pflichtmeldung an
die SEC und eine Pressemitteilung sind die Sache selbst, nicht ein Bericht
darueber.

*verlag* - eine Redaktion. Reuters, Handelsblatt, Yahoo Finance. Jemand hat
gelesen, eingeordnet und aufgeschrieben.

*automat* - Texte, die aus einem Kursstand erzeugt wurden. "IBM am 9.9.
3,38%, Volumen 82% normaler Tage" ist keine Meldung, sondern eine Zahl in
Prosa.

**Die Einteilung gehoert nicht in dieses Modul, sondern in die Tabelle.**
Hier steht nur, wie man sie nachschlaegt, und ein Vorschlag zum Anfangen.
Welcher Verlag welche Stufe hat, ist eine Wertung wie das Thema und die
Zielallokation: von Hand gepflegt (``skripte/anbieter.py``), mit Notiz,
widersprechbar. Ein Modell darf sie nicht treffen - sonst stuende die Frage,
welche Quelle zaehlt, in einem Prompt statt in einer Zeile, die man aendern
kann.

**Wer nicht eingetragen ist, gilt als Verlag.** Also als neutral. Ein
unbekannter Absender ist kein schlechter, er ist ein unbekannter, und
stillschweigend abzuwerten, was noch niemand angesehen hat, waere ein
Filter, den niemand beschlossen hat.

Kein Netz, keine Datenbank - die Tabelle liest ``skripte/anbieter.py`` und
der Briefing-Bau.
"""

from __future__ import annotations

import re

#: Die Stufen, absteigend nach dem, was sie ueber eine Meldung sagen.
STUFEN: tuple[str, ...] = ("primaer", "verlag", "automat")

#: Was gilt, solange niemand etwas eingetragen hat.
STANDARDSTUFE = "verlag"

#: Ein Vorschlag zum Anfangen, kein Bestand. ``skripte/anbieter.py
#: --vorschlag`` zeigt ihn, ``--uebernehmen`` schreibt ihn in die Tabelle,
#: und danach gehoert er dem, der ihn geaendert hat.
#:
#: Die Zuordnungen stammen aus dem, was diese Absender im Depot-Feed
#: tatsaechlich geliefert haben - nicht aus einem Urteil ueber ihre Arbeit im
#: Allgemeinen. Finanzen.net etwa hat eine Redaktion; im Feed dieses Depots
#: kamen von dort fast nur Kurszeilen aus dem Automaten.
VORSCHLAG: dict[str, tuple[str, str]] = {
    "SEC EDGAR": ("primaer", "Pflichtmeldung an die Aufsicht, die Sache selbst"),
    "PR Newswire": ("primaer", "Pressemitteilung im Wortlaut"),
    "GlobeNewswire": ("primaer", "Pressemitteilung im Wortlaut"),
    "Business Wire": ("primaer", "Pressemitteilung im Wortlaut"),
    "ACCESS Newswire": ("primaer", "Pressemitteilung im Wortlaut"),
    "Reuters": ("verlag", "Redaktion"),
    "reuters.com": ("verlag", "Redaktion"),
    "Bloomberg": ("verlag", "Redaktion"),
    "Handelsblatt": ("verlag", "Redaktion"),
    "Yahoo Finance": ("verlag", "Redaktion, teils übernommene Agenturtexte"),
    "Seeking Alpha": ("verlag", "Meinungsbeiträge, meist mit Autor"),
    "The Motley Fool": ("verlag", "Meinungsbeiträge, meist mit Autor"),
    "Traders Union": ("automat", "Kurszeilen aus dem Automaten"),
    "ad-hoc-news.de": ("automat", "Kurszeilen aus dem Automaten"),
    "boerse.de": ("automat", "Kurszeilen aus dem Automaten"),
    "GuruFocus": ("automat", "aus Kennzahlen erzeugte Bewertungstexte"),
    "Finanzen.net": ("automat", "im Feed dieses Depots fast nur Kurszeilen"),
    "finanzen.net": ("automat", "im Feed dieses Depots fast nur Kurszeilen"),
    "Investing.com": ("automat", "großer Anteil erzeugter Zusammenfassungen"),
    "MarketBeat": ("automat", "aus Meldedaten erzeugte Texte"),
    "Simply Wall St": ("automat", "aus Kennzahlen erzeugte Bewertungstexte"),
    "Zacks Investment Research": ("automat", "aus Kennzahlen erzeugte Bewertungstexte"),
}

_UNSCHARF = re.compile(r"[^a-z0-9]+")


def _schluessel(anbieter: str | None) -> str:
    """Klein, ohne Zeichen: "Finanzen.net" und "finanzen net" treffen sich."""
    return _UNSCHARF.sub("", (anbieter or "").casefold())


def stufe(anbieter: str | None, tabelle: dict[str, str] | None = None) -> str:
    """Die Stufe eines Absenders, oder ``verlag``, wenn er nicht eingetragen ist.

    Verglichen wird unscharf: "Finanzen.net" und "finanzen.net" sind derselbe
    Absender, und Google News schreibt Verlagsnamen nicht immer gleich.

    >>> stufe("GuruFocus", {"GuruFocus": "automat"})
    'automat'
    >>> stufe("gurufocus", {"GuruFocus": "automat"})
    'automat'
    >>> stufe("Ein neuer Verlag", {"GuruFocus": "automat"})
    'verlag'
    >>> stufe(None)
    'verlag'
    """
    if not anbieter:
        return STANDARDSTUFE
    nach_schluessel = {_schluessel(k): v for k, v in (tabelle or {}).items()}
    return nach_schluessel.get(_schluessel(anbieter), STANDARDSTUFE)


def rang(anbieter: str | None, tabelle: dict[str, str] | None = None) -> int:
    """Wie gut ein Absender als Vertreter eines Buendels taugt (groesser ist besser).

    Fuer die Auswahl innerhalb einer Geschichte: liegt dieselbe Meldung als
    Pressemitteilung und als Automatenzeile vor, soll die Pressemitteilung
    das Buendel vertreten.

    >>> rang("PR Newswire", {"PR Newswire": "primaer"}) > rang("GuruFocus", {"GuruFocus": "automat"})
    True
    """
    return {"primaer": 2, "verlag": 1, "automat": 0}[stufe(anbieter, tabelle)]


def unbekannte(anbieter_zahlen: dict[str, int],
               tabelle: dict[str, str] | None = None) -> list[tuple[str, int]]:
    """Absender ohne Eintrag, haeufigste zuerst - die Arbeitsliste zum Pflegen.

    >>> unbekannte({"GuruFocus": 9, "Neu": 4, "Auch neu": 7}, {"GuruFocus": "automat"})
    [('Auch neu', 7), ('Neu', 4)]
    """
    bekannt = {_schluessel(k) for k in (tabelle or {})}
    offen = [(name, zahl) for name, zahl in anbieter_zahlen.items()
             if _schluessel(name) not in bekannt and name]
    return sorted(offen, key=lambda p: (-p[1], p[0]))
