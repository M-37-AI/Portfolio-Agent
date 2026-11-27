"""Werkzeug: der juengste Kommentar - was ein Modell zu den Zahlen gesagt hat.

Eine Einschaetzung, so gekennzeichnet, mit Datum, Modellname und den Zahlen,
die sie gelesen hat. Kein Werkzeug schreibt hier: Kommentare entstehen ueber
skripte/kommentar.py oder den Knopf auf der Analyse.
"""

from __future__ import annotations

from typing import Annotated, Any

from mcp.server import MCPServer
from pydantic import Field

from ...kommentar.manager import kommentar_archiv, lies_kommentar


def registriere(server: MCPServer) -> None:
    @server.tool(
        name="kommentar",
        title="Managerkommentar",
        description=(
            "Der juengste Managerkommentar zum Depot: Lage, Risiken, Implikationen, "
            "Fragen an den Inhaber, pruefbare Aussagen - geschrieben von einem "
            "Sprachmodell aus den Zahlen der Analyse, mit Datum und Modellname. Eine "
            "Einschaetzung, kein Rat; die Eingaben stehen dabei."
        ),
    )
    def kommentar(
        art: Annotated[str, Field(default="manager", description="'manager' oder 'briefing'.")] = "manager",
    ) -> dict[str, Any]:
        k = lies_kommentar(art if art in ("manager", "briefing") else "manager")
        if k is None:
            return {"vorhanden": False, "hinweis": "Noch kein Kommentar abgelegt."}
        return {"vorhanden": True, **k, "archiv": kommentar_archiv(art)}

    @server.tool(
        name="briefing",
        title="Morning Briefing",
        description=(
            "Das juengste Morning Briefing, so wie es auf der Seite Lage steht: Ueberblick, "
            "Im Fokus (eine Geschichte je Firma mit Depotgewicht), Weitere Meldungen, Am Rand. "
            "Dazu Datum, Modellname, Stichtag und Zeitraum sowie die Meldungen, die das Modell "
            "gelesen hat (Schlagzeile, Firma, Verlag, Adresse), und was ausgelassen wurde. "
            "Jede Aussage im Text verweist per Markdown-Link auf ihre Meldung. "
            "Fuer Fragen zum Briefing zuerst dieses Werkzeug nutzen."
        ),
    )
    def briefing() -> dict[str, Any]:
        b = lies_kommentar("briefing")
        if b is None:
            return {"vorhanden": False, "hinweis": "Noch kein Briefing abgelegt."}
        eingaben = b.get("eingaben") or {}
        return {
            "vorhanden": True,
            "datum": b["datum"], "modell": b["modell"], "text": b["text"],
            "stichtag": eingaben.get("stichtag"), "zeitraum_tage": eingaben.get("zeitraum_tage"),
            "im_fenster": eingaben.get("im_fenster"), "ausgelassen": eingaben.get("ausgelassen"),
            "gelesene_meldungen": eingaben.get("meldungen"),
            "pruefung_des_textes": b.get("hinweise") or [],
        }
