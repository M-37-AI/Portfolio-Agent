"""Werkzeug: Transaktionen.

Buchungen aus der eigenen Datenbank, gefiltert. Keine Bewertung: was eine
Haeufung von Kaeufen in einem Sektor bedeutet, entscheidet das Modell und
schreibt es ins Prognose-Logbuch.
"""

from __future__ import annotations

from typing import Annotated, Any

from mcp.server import MCPServer
from pydantic import Field

from ...darstellung import eur
from ...datenbank import abfrage
from .gemeinsam import stichtag_aus

ARTEN = ("kauf", "verkauf", "dividende", "zins", "gebuehr", "steuer",
         "einzahlung", "auszahlung", "sonstiges")


def registriere(server: MCPServer) -> None:
    @server.tool(
        name="transaktionen",
        title="Buchungen",
        description=(
            "Buchungen des Depots aus der eigenen Datenbank: Kaeufe, Verkaeufe, "
            "Dividenden, Zinsen, Gebuehren, Steuern, Ein- und Auszahlungen. "
            "Filterbar nach ISIN, Art und Zeitraum. Liefert zusaetzlich eine "
            "Summenuebersicht je Art."
        ),
    )
    def transaktionen(
        isin: Annotated[str | None, Field(default=None, description="Auf ein Papier begrenzen.")] = None,
        art: Annotated[
            str | None,
            Field(default=None, description=f"Eine von: {', '.join(ARTEN)}."),
        ] = None,
        von: Annotated[str | None, Field(default=None, description="Ab JJJJ-MM-TT.")] = None,
        bis: Annotated[str | None, Field(default=None, description="Bis JJJJ-MM-TT.")] = None,
        anzahl: Annotated[int, Field(default=100, ge=1, le=1000)] = 100,
    ) -> dict[str, Any]:
        if art and art not in ARTEN:
            raise ValueError(f"Art {art!r} unbekannt; erlaubt: {', '.join(ARTEN)}")

        bedingungen = ["true"]
        parameter: dict[str, Any] = {"anzahl": anzahl}
        if isin:
            bedingungen.append("t.isin = %(isin)s")
            parameter["isin"] = isin.strip().upper()
        if art:
            bedingungen.append("t.art = %(art)s")
            parameter["art"] = art
        if von:
            bedingungen.append("t.datum >= %(von)s")
            parameter["von"] = stichtag_aus(von)
        if bis:
            bedingungen.append("t.datum <= %(bis)s")
            parameter["bis"] = stichtag_aus(bis)
        wo = " and ".join(bedingungen)

        zeilen = abfrage(
            f"""
            select t.transaktion_id, t.isin, t.datum, t.art, t.stueck, t.kurs,
                   t.betrag_eur, t.gebuehren_eur, t.steuern_eur, t.waehrung,
                   t.rohtext, w.name as bezeichnung
            from transaktion t
            left join wertpapier w on w.isin = t.isin
            where {wo}
            order by t.datum desc, t.transaktion_id desc
            limit %(anzahl)s
            """,
            parameter,
        )
        summen = abfrage(
            f"""
            select t.art, count(*) as anzahl, sum(t.betrag_eur) as betrag,
                   sum(t.gebuehren_eur) as gebuehren, sum(t.steuern_eur) as steuern
            from transaktion t
            where {wo}
            group by t.art order by 3 desc
            """,
            parameter,
        )

        return {
            "anzahl": len(zeilen),
            "buchungen": [
                {
                    "transaktion_id": z["transaktion_id"],
                    "datum": z["datum"].isoformat(),
                    "art": z["art"],
                    "isin": z["isin"],
                    "bezeichnung": z["bezeichnung"],
                    "stueck": float(z["stueck"]) if z["stueck"] is not None else None,
                    "kurs": float(z["kurs"]) if z["kurs"] is not None else None,
                    "betrag_eur": eur(z["betrag_eur"]),
                    "gebuehren_eur": eur(z["gebuehren_eur"]),
                    "steuern_eur": eur(z["steuern_eur"]),
                    "rohtext": z["rohtext"],
                }
                for z in zeilen
            ],
            "summen_je_art": [
                {
                    "art": s["art"],
                    "anzahl": s["anzahl"],
                    "betrag_eur": eur(s["betrag"]),
                    "gebuehren_eur": eur(s["gebuehren"]),
                    "steuern_eur": eur(s["steuern"]),
                }
                for s in summen
            ],
            "hinweis": (
                "Die Liste ist auf die juengsten Buchungen begrenzt; die "
                "Summenuebersicht bezieht sich auf den gesamten Filter, nicht "
                "nur auf die angezeigten Zeilen."
            ),
        }
