"""Werkzeug: die Nachrichtenlage zu den gehaltenen Einzelwerten.

Ueber alle Positionen hinweg, juengste zuerst - das Gegenstueck zu
``position_detail``, das eine Position tief zeigt. Die Meldungen kommen ueber
mehr als einen Weg (Broker, Google News); der Weg steht an jeder Meldung.

Der Server ordnet zu und sortiert. Er liest die Artikel nicht, gewichtet
nichts nach Wichtigkeit und erkennt keine Stimmung - das ist Lesearbeit, und
lesen ist der andere Beruf.
"""

from __future__ import annotations

from typing import Annotated, Any

from mcp.server import MCPServer
from pydantic import Field

from ...speicher import nachrichtenfeed, nachrichtenstand, neuester_schnappschuss

HINWEIS = (
    "Schlagzeilen sind zugeordnet, nicht gelesen: eine Meldung steht unter "
    "einer Firma, weil ihre Schlagzeile die Firma nennt. Was sie bedeutet, "
    "steht im verlinkten Text. Verweise von Google News fuehren ueber eine "
    "Umleitung zum Verlag."
)


def registriere(server: MCPServer) -> None:
    @server.tool(
        name="nachrichtenfeed",
        title="Nachrichten zu den Positionen",
        description=(
            "Die juengsten Meldungen zu allen gehaltenen Einzelwerten, ueber "
            "Broker und Google News (deutsch und englisch), juengste zuerst. "
            "Optional auf eine Firma eingegrenzt. Liefert Schlagzeile, "
            "Anbieter, Zeitpunkt und Verweis - keine Bewertung."
        ),
    )
    def nachrichten(
        tage: Annotated[int, Field(default=7, ge=1, le=90,
                                   description="Zeitfenster in Tagen.")] = 7,
        firma: Annotated[str | None, Field(
            default=None, description="firmen_id, um auf eine Firma einzugrenzen.")] = None,
        anzahl: Annotated[int, Field(default=60, ge=1, le=400,
                                     description="Hoechstzahl Meldungen.")] = 60,
    ) -> dict[str, Any]:
        schnappschuss = neuester_schnappschuss()
        if schnappschuss is None:
            return {"vorhanden": False, "hinweis": "Noch kein Schnappschuss vorhanden."}
        meldungen = nachrichtenfeed(schnappschuss["schnappschuss_id"], tage, firma, anzahl)
        return {
            "vorhanden": True,
            "tage": tage,
            "firma": firma,
            "stand": nachrichtenstand(),
            "meldungen": meldungen,
            "hinweis": HINWEIS,
        }
