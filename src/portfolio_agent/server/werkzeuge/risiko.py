"""Werkzeug: wie das Depot aufgestellt ist, und was eine neue Position daran aendert.

Zwei Werkzeuge, die dieselbe Rechnung von zwei Seiten zeigen:

``risikoprofil`` gibt den Stand - fuenf Felder mit ihren Zahlen, den Skalen,
auf denen sie abgetragen wurden, und den Hinweisen zu jeder gerissenen Regel.
Kein Rat: jeder Hinweis endet in einer Frage, nicht in einer Anweisung.

``position_pruefen`` rechnet eine geplante Position durch, ohne sie
anzulegen. Es schreibt nichts und merkt nichts vor.
"""

from __future__ import annotations

from typing import Annotated, Any

from mcp.server import MCPServer
from pydantic import Field


def registriere(server: MCPServer) -> None:
    @server.tool(
        name="risikoprofil",
        title="Risikoprofil des Depots",
        description=(
            "Wie das Depot aufgestellt ist: fuenf Felder (Konzentration, Schwankung, "
            "Gleichlauf, Substanz, Einseitigkeit) mit je 0 bis 100 Punkten, den "
            "Groessen dahinter und den Skalen, auf denen sie abgetragen wurden. "
            "Dazu die Hinweise zu jeder gerissenen Depotregel, mit Lage, Bedeutung "
            "und der Frage, die dann zu beantworten ist. Die Punktzahlen sind "
            "Konventionen, keine Messungen - die Zahlen darunter sind die Messung."
        ),
    )
    def risikoprofil_werkzeug() -> dict[str, Any]:
        # Spaet geladen: die Oberflaeche bringt Starlette mit, und der
        # MCP-Server soll nicht daran haengen, ob das installiert ist.
        from ...oberflaeche.app import analysedaten

        daten = analysedaten()
        if not daten.get("vorhanden"):
            return {"vorhanden": False, "hinweis": daten.get("hinweis")
                    or "Noch keine Durchschau."}
        return {
            "vorhanden": True,
            "stichtag": daten["stichtag"],
            "profil": daten["risikoprofil"],
            "hinweise": daten["hinweise"],
            "kennzahlen": daten["kennzahlen"],
        }

    @server.tool(
        name="position_pruefen",
        title="Wirkung einer geplanten Position",
        description=(
            "Rechnet durch, wie das Depot nach einem Kauf staende - Gewichte, "
            "Streuung, Gruppen nach Land, Sektor und Thema, gewichtetes Beta und "
            "das Risikoprofil, jeweils vorher und nachher. Der Name genuegt: "
            "was das Depot kennt, wird ueber die Stammform erkannt und bringt "
            "Sektor, Land und Beta mit; ein Fonds mit hinterlegter "
            "Bestandsdatei wird auf seine Titel durchgeschaut. Jahresschwankung "
            "und Gleichlauf bleiben unveraendert - dafuer braeuchte es die "
            "Kursreihe der neuen Position. Dazu die Einordnung des Betrags: "
            "'gewicht_danach' (Gewicht der Position im gewachsenen Depot), "
            "'ueberschneidung' (Anteil des Betrags, der in schon gehaltene "
            "Firmen fliesst), 'regeln' (welche Depotregeln durch den Kauf "
            "reissen, wieder erfuellt waeren oder schon gerissen waren) und "
            "'spielraum' (ab welchem Betrag welche heute erfuellte Regel "
            "kippt). Gerechnet wird mit frischem Geld: das Depot waechst um "
            "den Betrag, nichts wird verkauft. Schreibt nichts und merkt "
            "nichts vor."
        ),
    )
    def position_pruefen(
        betrag_eur: Annotated[float, Field(description="Anlagebetrag in Euro.", gt=0)],
        name: Annotated[str | None, Field(
            default=None, description="Name der Position, etwa 'Rocket Lab'. "
                                      "Wird in dem gesucht, was das Depot kennt.")] = None,
        isin: Annotated[str | None, Field(
            default=None, description="ISIN, falls zur Hand - dann wird nicht "
                                      "gesucht.")] = None,
        art: Annotated[str, Field(
            default="", description="'aktie' oder 'fonds'. Leer: aus dem "
                                    "erkannten Namen.")] = "",
        sektor: Annotated[str | None, Field(default=None)] = None,
        land: Annotated[str | None, Field(default=None)] = None,
    ) -> dict[str, Any]:
        from ...oberflaeche.app import (
            _befundlage, _loese_position_auf, _simulationsbestand)
        from ...management.simulation import als_json, simuliere

        lage = _befundlage()
        bestand = _simulationsbestand(lage)
        if not bestand:
            return {"vorhanden": False, "hinweis": "Noch keine Durchschau."}

        position, aufgeloest = _loese_position_auf({
            "isin": isin, "name": name, "betrag_eur": betrag_eur,
            "art": art, "sektor": sektor, "land": land,
        })
        antwort = als_json(simuliere(bestand, position, lage["management"]))
        antwort["vorhanden"] = True
        antwort["aufloesung"] = aufgeloest
        return antwort
