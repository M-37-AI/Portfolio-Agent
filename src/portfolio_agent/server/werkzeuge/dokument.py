"""Werkzeug: Dokument.

Der Uebergang von der Rechenschicht zur Leseschicht. Der Server liefert den
Text; was darin steht, liest das Modell. Geschaeftsberichte, Ad-hoc-Meldungen,
Factsheets und Basisinformationsblaetter sind unstrukturierter Text, aus dem
strukturierte Fakten werden - und die gehoeren dann in die Tabellen, nicht in
den Gespraechsverlauf.
"""

from __future__ import annotations

from typing import Annotated, Any

from mcp.server import MCPServer
from pydantic import Field

from ...datenbank import abfrage, eine_zeile
from .gemeinsam import stichtag_aus

# Ein Geschaeftsbericht sprengt jedes Kontextfenster. Ausgeliefert wird ein
# Ausschnitt mit Angabe der Gesamtlaenge, damit das Modell weiss, dass es einen
# Ausschnitt liest.
_HOECHSTLAENGE = 40_000


def registriere(server: MCPServer) -> None:
    @server.tool(
        name="dokument",
        title="Dokumente",
        description=(
            "Listet Dokumente zum Depot (Abrechnungen, Berichte, Factsheets) "
            "oder liefert den Volltext eines einzelnen Dokuments. Ohne "
            "'dokument_id' wird nur die Liste zurueckgegeben. Lange Texte "
            "werden ausschnittweise geliefert; die Gesamtlaenge steht dabei."
        ),
    )
    def dokument(
        dokument_id: Annotated[
            str | None,
            Field(default=None, description="Volltext dieses Dokuments abrufen."),
        ] = None,
        isin: Annotated[str | None, Field(default=None)] = None,
        von: Annotated[str | None, Field(default=None, description="Ab JJJJ-MM-TT.")] = None,
        versatz: Annotated[
            int,
            Field(default=0, ge=0, description="Zeichenversatz fuer lange Texte."),
        ] = 0,
        anzahl: Annotated[int, Field(default=50, ge=1, le=500)] = 50,
    ) -> dict[str, Any]:
        if dokument_id:
            eintrag = eine_zeile(
                "select * from dokument where dokument_id = %(id)s",
                {"id": dokument_id},
            )
            if eintrag is None:
                return {"gefunden": False, "dokument_id": dokument_id}

            text = eintrag["text_inhalt"]
            if text is None:
                return {
                    "gefunden": True,
                    "dokument_id": dokument_id,
                    "titel": eintrag["titel"],
                    "pfad": eintrag["pfad"],
                    "text_vorhanden": False,
                    "hinweis": (
                        "Zu diesem Dokument liegt kein Volltext in der Datenbank. "
                        "Der Abruf legt Dokumente mit Verweis an; der Text wird "
                        "erst nachgezogen, damit der naechtliche Lauf nicht an "
                        "einem grossen Bericht haengenbleibt."
                    ),
                }

            ausschnitt = text[versatz : versatz + _HOECHSTLAENGE]
            return {
                "gefunden": True,
                "dokument_id": dokument_id,
                "titel": eintrag["titel"],
                "isin": eintrag["isin"],
                "datum": eintrag["datum"].isoformat() if eintrag["datum"] else None,
                "art": eintrag["art"],
                "text": ausschnitt,
                "text_vorhanden": True,
                "zeichen_gesamt": len(text),
                "versatz": versatz,
                "vollstaendig": versatz + len(ausschnitt) >= len(text),
            }

        bedingungen = ["true"]
        parameter: dict[str, Any] = {"anzahl": anzahl}
        if isin:
            bedingungen.append("d.isin = %(isin)s")
            parameter["isin"] = isin.strip().upper()
        if von:
            bedingungen.append("d.datum >= %(von)s")
            parameter["von"] = stichtag_aus(von)

        zeilen = abfrage(
            f"""
            select d.dokument_id, d.isin, d.datum, d.art, d.titel, d.quelle,
                   (d.text_inhalt is not null) as text_vorhanden,
                   w.name as bezeichnung
            from dokument d
            left join wertpapier w on w.isin = d.isin
            where {' and '.join(bedingungen)}
            order by d.datum desc nulls last
            limit %(anzahl)s
            """,
            parameter,
        )
        return {
            "anzahl": len(zeilen),
            "dokumente": [
                {
                    "dokument_id": z["dokument_id"],
                    "titel": z["titel"],
                    "isin": z["isin"],
                    "bezeichnung": z["bezeichnung"],
                    "datum": z["datum"].isoformat() if z["datum"] else None,
                    "art": z["art"],
                    "text_vorhanden": z["text_vorhanden"],
                }
                for z in zeilen
            ],
        }
