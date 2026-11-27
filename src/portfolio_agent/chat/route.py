"""Die Routen des Chats im Dashboard.

POST /api/chat           Frage stellen; Antwort als NDJSON-Strom (ein Ereignis je Zeile)
GET  /api/chat/anbieter  welche Anbieter hier verfuegbar sind, mit Modellvorschlaegen

Nur fuer die eigene Seite: eine Anfrage mit fremdem Origin wird abgelehnt,
sonst koennte jede Webseite im Browser ueber 127.0.0.1 Fragen ausloesen.
"""

from __future__ import annotations

import json
import os
import re
import time
from datetime import date
from pathlib import Path

import httpx
from starlette.requests import Request
from starlette.responses import JSONResponse, StreamingResponse

from .treiber import TREIBER, mit_zeitlimit, programm

SEITEN = {
    "depot": "Depot – Depotwert, Buchgewinn, Rendite, Wertentwicklung, Beiträge zum Ergebnis, Positionen",
    "durchschau": "Allokation & KPIs – Fonds in ihre Firmen aufgelöst, nach Firma, Sektor und Land",
    "risiko": "Risiko – Risikoprofil mit fünf Feldern und die Regeln, die gerissen sind",
    "lage": ("Lage – das Morning Briefing (Werkzeug `briefing`), darunter der Managerkommentar "
             "(Werkzeug `kommentar`) und alle Meldungen (Werkzeug `nachrichtenfeed`). Fragen auf dieser "
             "Seite beziehen sich meist auf das Briefing: lies es zuerst und belege Antworten mit "
             "den Meldungen, auf die es verweist"),
    "steuer": "Steuer – Steuerlage, Freibetrag, Teilverkauf, Erträge im Jahr",
    "einschaetzungen": "Einschätzungen – Prognose-Logbuch mit Trefferbilanz",
    "betrieb": "Betrieb – Einrichtung, Stammdaten, Abrufprotokoll, Dokumente",
}

CLAUDE_MODELLE = [
    {"id": "claude-sonnet-5-5", "name": "Sonnet 5.5", "hinweis": "schnell, Vorgabe"},
    {"id": "claude-opus-5-5", "name": "Opus 5.5", "hinweis": "gründlicher"},
    {"id": "claude-fable-5-2", "name": "Fable 5.2", "hinweis": "am stärksten"},
    {"id": "claude-haiku-5-5", "name": "Haiku 5.5", "hinweis": "am schnellsten"},
]
_or_liste: dict = {"zeit": 0.0, "ids": []}
CODEX_CACHE = Path.home() / ".codex" / "models_cache.json"


def codex_modelle(cache: Path | None = None) -> list[dict]:
    """Modelle, die Codex selbst zur Auswahl anbietet - aus seiner Modellliste auf diesem Rechner.

    Codex legt die Liste beim Start ab (``~/.codex/models_cache.json``); sichtbar
    sind die Eintraege mit ``visibility: list``, in Codex' eigener Reihenfolge.
    Fehlt die Datei, bleibt nur "Vorgabe".
    """
    try:
        daten = json.loads((cache or CODEX_CACHE).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    modelle = [m for m in (daten.get("models") or []) if isinstance(m, dict)
               and m.get("slug") and m.get("visibility") == "list"]
    modelle.sort(key=lambda m: m.get("priority") or 999)
    return [{"id": m["slug"], "name": m.get("display_name") or m["slug"]} for m in modelle]


async def openrouter_modelle() -> list[dict]:
    """Modelle bei OpenRouter, die Werkzeuge koennen. Oeffentliche Liste, ohne Schluessel, eine Stunde gemerkt."""
    if time.time() - _or_liste["zeit"] < 3600 and _or_liste["ids"]:
        return _or_liste["ids"]
    try:
        async with httpx.AsyncClient(timeout=15) as client:
            r = await client.get("https://openrouter.ai/api/v1/models")
        ids = []
        for m in r.json().get("data", []):
            if "tools" not in (m.get("supported_parameters") or []):
                continue
            preis = m.get("pricing") or {}
            ids.append({"id": m["id"], "name": m.get("name") or m["id"], "anbieter": m["id"].split("/")[0],
                        "ein": float(preis.get("prompt") or 0) * 1e6, "aus": float(preis.get("completion") or 0) * 1e6})
        ids.sort(key=lambda m: m["name"].lower())
        _or_liste.update(zeit=time.time(), ids=ids)
    except Exception:  # noqa: BLE001 - ohne Liste bleibt die freie Eingabe
        pass
    return _or_liste["ids"]


def systemtext(seite: str, mit_betraegen: bool, sichtbar: str = "") -> str:
    betraege = ("Euro-Beträge und Stückzahlen sind freigegeben und stehen in den Werkzeugantworten."
                if mit_betraegen else
                "Euro-Beträge und Stückzahlen sind nicht freigegeben: die Werkzeuge liefern sie nicht, "
                "nenne keine und rechne keine zurück. Sprich in Anteilen, Renditen und Kursen. Fragt der Nutzer "
                "nach Beträgen, sag ihm, dass er sie im Chat über den Schalter „Beträge“ freigeben kann.")
    return f"""Du bist der Analyst im Dashboard „Portfolio Agent“, einem lokalen Werkzeug für ein einzelnes Depot.
Heute ist der {date.today():%d.%m.%Y}. Der Nutzer sieht gerade die Seite: {SEITEN.get(seite, seite or 'unbekannt')}.

So arbeitest du:
- Antworte auf Deutsch, knapp und in ganzen Sätzen. Markdown ist erlaubt: Absätze, Aufzählungen, **fett**, kleine Tabellen.
- Jede Zahl kommt aus einem Werkzeug des Servers „portfolio“. Was kein Werkzeug liefert, ist nicht vorhanden; schätze und ergänze nichts. Nenne den Stichtag, wenn er für die Antwort zählt.
- Andere Werkzeuge hast du nicht: keine Dateien, keine Shell, kein Web.
- Keine Anlageberatung: keine Kauf- oder Verkaufsempfehlung, kein Kursziel. Beschreibe Lage, Zusammenhänge und Folgen; entscheiden tut der Mensch.
- {betraege}
- Prognose-Logbuch: `prognose_eintragen` nur, wenn der Nutzer es ausdrücklich verlangt, und nur mit einer falsifizierbaren Aussage (Richtung, Bezug, Datum), die du vorher mit ihm abgestimmt hast. Sonst schreibst du nichts.""" + (
        f"\n\nAuf der Seite steht gerade (Auszug, so wie der Nutzer ihn sieht):\n{sichtbar}" if sichtbar else "")


def _eigene_seite(anfrage: Request) -> bool:
    herkunft = anfrage.headers.get("origin")
    if herkunft is None:   # gleiche Seite ohne Origin (manche Browser bei GET) oder curl von hier
        return True
    host = anfrage.headers.get("host", "")
    return bool(re.fullmatch(r"https?://(127\.0\.0\.1|localhost)(:\d+)?", herkunft)) and herkunft.split("//", 1)[1] == host


async def chat_anbieter(anfrage: Request) -> JSONResponse:
    or_da = bool(os.environ.get("OPENROUTER_API_KEY", "").strip())
    return JSONResponse({
        "anbieter": [
            {"id": "claude", "name": "Claude Code", "verfuegbar": programm("claude") is not None,
             "modelle": CLAUDE_MODELLE, "vorgabe": "claude-sonnet-5-5", "hinweis": "Login dieses Rechners",
             "einrichten": "über das Claude-Login dieses Rechners, Kosten laufen über dein Abo"},
            {"id": "codex", "name": "Codex", "verfuegbar": programm("codex") is not None,
             "modelle": codex_modelle(), "hinweis": "Login dieses Rechners",
             "einrichten": "über das Codex-Login dieses Rechners, Kosten laufen über dein Abo"},
            {"id": "openrouter", "name": "OpenRouter", "verfuegbar": or_da,
             "modelle": await openrouter_modelle() if or_da else [], "hinweis": "eigener Schlüssel",
             "einrichten": "Schlüssel unter Einrichtung → KI eintragen (wirkt sofort), dann den Chat neu laden"},
            {"id": "probe", "name": "Probe", "verfuegbar": True, "modelle": [], "hinweis": "ohne Modell, zum Testen"},
        ],
    })


async def chat(anfrage: Request) -> StreamingResponse | JSONResponse:
    if not _eigene_seite(anfrage):
        return JSONResponse({"fehler": "Nur von der Seite des Dashboards."}, status_code=403)
    try:
        daten = await anfrage.json()
    except json.JSONDecodeError:
        return JSONResponse({"fehler": "Kein JSON."}, status_code=400)
    frage = str(daten.get("frage", "")).strip()[:4000]
    anbieter = daten.get("anbieter", "claude")
    if not frage or anbieter not in TREIBER:
        return JSONResponse({"fehler": "Frage oder Anbieter fehlt."}, status_code=400)
    mit_betraegen = bool(daten.get("mit_betraegen"))
    modell = (str(daten.get("modell") or "").strip() or None)
    verlauf = [z for z in daten.get("verlauf", []) if isinstance(z, dict)][-20:]
    sitzung = daten.get("sitzung") if anbieter == "claude" else None
    sichtbar = str(daten.get("sichtbar") or "")[:1500]
    if not mit_betraegen:   # der Seitentext enthaelt Betraege, wenn sie nicht verborgen sind
        from .werkzeuge import ohne_betraege
        sichtbar = ohne_betraege(sichtbar)
    system = systemtext(str(daten.get("seite", "")), mit_betraegen, sichtbar)
    treiber = TREIBER[anbieter]

    async def strom():
        beginn = time.monotonic()
        async for ereignis in mit_zeitlimit(treiber(system, frage, verlauf, sitzung, modell, mit_betraegen)):
            if ereignis.get("typ") == "fertig":
                ereignis["dauer_s"] = round(time.monotonic() - beginn, 1)
            yield json.dumps(ereignis, ensure_ascii=False) + "\n"

    return StreamingResponse(strom(), media_type="application/x-ndjson",
                             headers={"Cache-Control": "no-store", "X-Accel-Buffering": "no"})
