"""Die Werkzeuge des Chats: der MCP-Server des Projekts, mit Betragsfilter.

Ohne Freigabe werden aus jeder Werkzeugantwort Euro-Betraege und Stueckzahlen
entfernt - Schluessel wie ``wert_eur``, ``gesamtwert_eur``, ``stueck``,
``betrag`` - und Betraege in Texten ("1.234,56 EUR", "980 €") durch "[Betrag]"
ersetzt. Gewichte, Renditen und Kurse bleiben: sie tragen dieselbe Auskunft
ueber die Aufstellung und verraten die Depotgroesse nicht.
"""

from __future__ import annotations

import functools
import inspect
import os
import re
from typing import Any

from mcp.server import MCPServer

from ..server.app import erzeuge_server

#: Schluessel, die einen Betrag oder eine Stueckzahl tragen.
BETRAGS_SCHLUESSEL = re.compile(r"(^|_)(eur|euro|betrag|betraege|stueck|stueckzahl|einstand)($|_)", re.I)
#: Betraege in freiem Text.
BETRAG_IM_TEXT = re.compile(
    r"(?:[-+−]?\d{1,3}(?:[.  ]\d{3})*(?:,\d+)?|[-+−]?\d+(?:[.,]\d+)?)\s?(?:EUR|€|Euro)\b"
    r"|(?:EUR|€)\s?[-+−]?\d[\d.,]*",
)


def ohne_betraege(wert: Any) -> Any:
    """Entfernt Betraege und Stueckzahlen aus einer Werkzeugantwort."""
    if isinstance(wert, dict):
        return {k: ohne_betraege(v) for k, v in wert.items() if not BETRAGS_SCHLUESSEL.search(str(k))}
    if isinstance(wert, list):
        return [ohne_betraege(v) for v in wert]
    if isinstance(wert, str):
        return BETRAG_IM_TEXT.sub("[Betrag]", wert)
    return wert


def mit_betraegen_aus_umgebung() -> bool:
    return os.environ.get("CHAT_MIT_BETRAEGEN", "nein").lower() in ("ja", "1", "true")


def chat_server(mit_betraegen: bool) -> MCPServer:
    """Der MCP-Server des Projekts; ohne Freigabe filtert jedes Werkzeug seine Antwort.

    Im Dummy-Modus werden Betraege zusaetzlich verfremdet, bevor gefiltert wird -
    sonst nennte der Agent mit freigegebenen Betraegen die echten Zahlen.
    """
    from ..dummy import dummy_aktiv, verfremde

    server = erzeuge_server()
    schritte = []
    if dummy_aktiv():
        schritte.append(verfremde)
    if not mit_betraegen:
        schritte.append(ohne_betraege)
    if not schritte:
        return server

    def anwenden(wert):
        for schritt in schritte:
            wert = schritt(wert)
        return wert

    for werkzeug in server._tool_manager._tools.values():   # noqa: SLF001 - das SDK hat keinen Haken dafuer
        original = werkzeug.fn
        if inspect.iscoroutinefunction(original):
            @functools.wraps(original)
            async def gefiltert(*a, _f=original, **k):
                return anwenden(await _f(*a, **k))
        else:
            @functools.wraps(original)
            def gefiltert(*a, _f=original, **k):
                return anwenden(_f(*a, **k))
        werkzeug.fn = gefiltert
    return server
