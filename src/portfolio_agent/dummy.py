"""Dummy-Modus fuers Video: echte Anteile, verfremdete Betraege.

Mit ``PORTFOLIO_AGENT_DUMMY=ja`` in der .env laeuft jede JSON-Antwort unter
/api/ und jede Werkzeugantwort des Chats durch :func:`verfremde`. Euro-Betraege
und Stueckzahlen werden mit einem festen Faktor multipliziert; Gewichte,
Renditen, Kurse und Zaehler bleiben, wie sie sind.

Ein Faktor fuer alles, nicht ein Zufall je Zahl: so passen Summen, Gewinne,
Steuern und Charts weiter zusammen, und die Seite sieht aus wie ein echtes
Depot - nur nicht wie dieses. Der Faktor ist zufaellig, aber fest: er ergibt
sich aus der Datenbankadresse (oder ``PORTFOLIO_AGENT_DUMMY_FAKTOR``), damit
Server, Chat und zwei Aufnahmetage dieselben Zahlen zeigen.

Gesetzliche Groessen bleiben echt: der Sparerpauschbetrag ist 1.000 EUR, in
jedem Depot. Verfremdet wird nur, was davon genutzt ist.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
from typing import Any
from urllib.parse import parse_qsl, urlencode

JA = {"ja", "1", "true", "an"}

#: Schluessel, die einen Betrag oder eine Stueckzahl tragen (wie im Betragsfilter des Chats).
BETRAGS_SCHLUESSEL = re.compile(r"(^|_)(eur|euro|betrag|betraege|stueck|stueckzahl|einstand)($|_)", re.I)
#: Betraege, die unter einem allgemeinen Namen stehen - nur auf diesen Routen.
BETRAEGE_JE_ROUTE = {
    "/api/zeitachse": {"wert", "fluss"},
    "/api/veraenderung": {"wert_vorher", "wert_nachher", "wertaenderung", "kursanteil", "mengenanteil"},
    "/api/simulation": {"zugang", "zugang_gesamt"},
}
#: Freitexte, in denen Betraege stehen koennen ("1.234,56 EUR"). Namen von
#: Papieren ("NASDAQ100 EUR") und Prognosen mit Kursen bleiben unberuehrt.
TEXT_SCHLUESSEL = {"text", "titel", "ist", "neben"}
BETRAG_IM_TEXT = re.compile(r"(?<![\d.,])(-?\d{1,3}(?:\.\d{3})*,\d{2}|-?\d+,\d{2})(\s?)(EUR|€)")
GESETZLICH = re.compile(r"Pauschbetrag", re.I)


def dummy_aktiv() -> bool:
    return os.environ.get("PORTFOLIO_AGENT_DUMMY", "nein").strip().lower() in JA


def faktor() -> float:
    """Fest, aber nicht erratbar: zwischen 1,6 und 3,4, nie in der Naehe von 1."""
    vorgabe = os.environ.get("PORTFOLIO_AGENT_DUMMY_FAKTOR")
    if vorgabe:
        return float(vorgabe.replace(",", "."))
    saat = (os.environ.get("PORTFOLIO_AGENT_DATENBANK_URL") or os.environ.get("DATENBANK_URL") or "portfolio")
    zahl = int(hashlib.sha256(f"dummy:{saat}".encode()).hexdigest()[:8], 16) / 0xFFFFFFFF
    return round(1.6 + 1.8 * zahl, 4)


def _zahl(wert: Any, f: float, stellen: int = 2) -> Any:
    """Betraege auf Cent, Stueckzahlen auf vier Stellen (Bruchstuecke gibt es beim Broker auch)."""
    if isinstance(wert, bool) or wert is None:
        return wert
    if isinstance(wert, (int, float)):
        return round(wert * f, stellen)
    if isinstance(wert, str):
        try:
            return f"{float(wert) * f:.{stellen}f}"
        except ValueError:
            return wert
    return wert


def _stellen(schluessel: str) -> int:
    return 4 if "stueck" in schluessel.lower() else 2


def _deutsch(betrag: float) -> str:
    return f"{betrag:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")


def text_verfremden(text: str, f: float) -> str:
    if GESETZLICH.search(text):
        return text
    def neu(m: re.Match) -> str:
        wert = float(m.group(1).replace(".", "").replace(",", "."))
        return f"{_deutsch(wert * f)}{m.group(2)}{m.group(3)}"
    return BETRAG_IM_TEXT.sub(neu, text)


def verfremde(wert: Any, f: float | None = None, weg: str = "") -> Any:
    """Gibt eine Kopie zurueck, in der Betraege und Stueckzahlen mit dem Faktor skaliert sind."""
    f = faktor() if f is None else f
    extra = BETRAEGE_JE_ROUTE.get(weg, set())

    def lauf(o: Any, schluessel: str = "") -> Any:
        if isinstance(o, dict):
            if schluessel == "sparerpauschbetrag" and "gesamt_eur" in o:
                genutzt = _zahl(o.get("genutzt_eur"), f)
                gesamt = o["gesamt_eur"]
                neu = {k: lauf(v, k) for k, v in o.items()}
                neu.update(gesamt_eur=gesamt, genutzt_eur=genutzt)
                if isinstance(gesamt, (int, float)) and isinstance(genutzt, (int, float)):
                    neu["offen_eur"] = round(max(0.0, gesamt - genutzt), 2)
                return neu
            # Ein Befund oder eine Regel zum Pauschbetrag: dessen Texte nennen die
            # gesetzliche Groesse, auch wenn das Wort nur im Titel oder Namen steht.
            if any(isinstance(v, str) and GESETZLICH.search(v) for v in o.values()):
                return {k: (v if k in TEXT_SCHLUESSEL and isinstance(v, str) else lauf(v, k))
                        for k, v in o.items()}
            return {k: lauf(v, k) for k, v in o.items()}
        if isinstance(o, list):
            return [lauf(v, schluessel) for v in o]
        if BETRAGS_SCHLUESSEL.search(schluessel) or schluessel in extra:
            return _zahl(o, f, _stellen(schluessel))
        if isinstance(o, str) and schluessel in TEXT_SCHLUESSEL:
            return text_verfremden(o, f)
        return o

    return lauf(wert)


def eingabe_zurueck(wert: Any, f: float | None = None) -> Any:
    """Was der Nutzer in Dummy-Groessen eingibt (Stueck, Betrag), zurueck in echte."""
    return verfremde(wert, 1 / (faktor() if f is None else f))


class DummyMiddleware:
    """ASGI-Schicht: verfremdet JSON-Antworten unter /api/ und rechnet Eingaben zurueck."""

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http" or not scope["path"].startswith("/api/") or scope["path"].startswith("/api/chat"):
            await self.app(scope, receive, send)
            return
        f = faktor()
        weg = scope["path"]

        # Eingaben: Stueck in der Adresse, Betraege im JSON-Koerper
        if scope.get("query_string"):
            paare = parse_qsl(scope["query_string"].decode(), keep_blank_values=True)
            neu = [(k, str(_zahl(float(v), 1 / f, 6)) if BETRAGS_SCHLUESSEL.search(k) and _ist_zahl(v) else v)
                   for k, v in paare]
            scope = dict(scope, query_string=urlencode(neu).encode())
        if scope["method"] == "POST" and weg in ("/api/simulation",):
            koerper = b""
            while True:
                nachricht = await receive()
                koerper += nachricht.get("body", b"")
                if not nachricht.get("more_body"):
                    break
            try:
                koerper = json.dumps(eingabe_zurueck(json.loads(koerper), f)).encode()
            except ValueError:
                pass
            geliefert = False

            async def receive():  # noqa: F811 - absichtlich ersetzt
                nonlocal geliefert
                if geliefert:
                    return {"type": "http.disconnect"}
                geliefert = True
                return {"type": "http.request", "body": koerper, "more_body": False}

        start: dict = {}
        teile: list[bytes] = []

        async def senden(nachricht):
            if nachricht["type"] == "http.response.start":
                start.update(nachricht)
                return
            if nachricht["type"] == "http.response.body":
                teile.append(nachricht.get("body", b""))
                if nachricht.get("more_body"):
                    return
                kopf = dict(start.get("headers", []))
                koerper = b"".join(teile)
                if kopf.get(b"content-type", b"").startswith(b"application/json"):
                    try:
                        koerper = json.dumps(verfremde(json.loads(koerper), f, weg),
                                             ensure_ascii=False).encode()
                    except ValueError:
                        pass
                kopfzeilen = [(k, v) for k, v in start.get("headers", []) if k != b"content-length"]
                kopfzeilen.append((b"content-length", str(len(koerper)).encode()))
                await send({**start, "headers": kopfzeilen})
                await send({"type": "http.response.body", "body": koerper})
                return
            await send(nachricht)

        await self.app(scope, receive, senden)


def _ist_zahl(v: str) -> bool:
    try:
        float(v)
        return True
    except ValueError:
        return False
