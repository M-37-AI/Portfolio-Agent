"""Werkzeug: Bestand.

Gibt den Tagesschnappschuss des Depots zurueck - ohne Bewertung, ohne
Empfehlung, mit Angabe des Stichtags, damit das Modell weiss, wie alt die
Zahlen sind.
"""

from __future__ import annotations

from typing import Annotated, Any

from mcp.server import MCPServer
from pydantic import Field

from ...darstellung import eur, quote
from ...datenbank import abfrage
from ...speicher import neuester_schnappschuss
from .gemeinsam import kein_schnappschuss, stichtag_aus


def registriere(server: MCPServer) -> None:
    @server.tool(
        name="bestand",
        title="Depotbestand",
        description=(
            "Der Depotbestand zum juengsten Schnappschuss oder zu einem Stichtag. "
            "Liefert je Position ISIN, Bezeichnung, Stueckzahl, Kurs und Wert in "
            "EUR sowie die Merkmale, die ueber die Durchschaubarkeit entscheiden "
            "(Art, Replikationsart). Keine Bewertung, keine Empfehlung."
        ),
    )
    def bestand(
        stichtag: Annotated[
            str | None,
            Field(
                default=None,
                description=(
                    "Stichtag als JJJJ-MM-TT. Ohne Angabe der juengste "
                    "vorhandene Schnappschuss."
                ),
            ),
        ] = None,
    ) -> dict[str, Any]:
        tag = stichtag_aus(stichtag)
        schnappschuss = neuester_schnappschuss(tag)
        if schnappschuss is None:
            return kein_schnappschuss(tag)

        zeilen = abfrage(
            """
            select b.isin, b.rohtext_name, b.stueck, b.kurs, b.waehrung, b.wert_eur,
                   w.name as wertpapiername, w.art, w.replikationsart,
                   w.index_name, w.emittent, w.teilfreistellung_art
            from bestand b
            left join wertpapier w on w.isin = b.isin
            where b.schnappschuss_id = %(id)s
            order by b.wert_eur desc
            """,
            {"id": schnappschuss["schnappschuss_id"]},
        )

        gesamtwert = sum((z["wert_eur"] for z in zeilen), start=0)
        positionen = [
            {
                "isin": z["isin"],
                "bezeichnung": z["wertpapiername"] or z["rohtext_name"],
                "rohtext": z["rohtext_name"],
                "stueck": float(z["stueck"]),
                "kurs": float(z["kurs"]) if z["kurs"] is not None else None,
                "waehrung": z["waehrung"],
                "wert_eur": eur(z["wert_eur"]),
                "gewicht": quote(z["wert_eur"] / gesamtwert) if gesamtwert else None,
                "art": z["art"] or "unbekannt",
                "replikationsart": z["replikationsart"],
                "index_name": z["index_name"],
                "emittent": z["emittent"],
                "teilfreistellung_art": z["teilfreistellung_art"],
            }
            for z in zeilen
        ]

        ohne_stammdaten = [p["isin"] for p in positionen if p["art"] == "unbekannt"]

        return {
            "vorhanden": True,
            "stichtag": schnappschuss["stichtag"].isoformat(),
            "quelle": schnappschuss["quelle"],
            "erzeugt_am": schnappschuss["erzeugt_am"].isoformat(),
            "vollstaendig": schnappschuss["vollstaendig"],
            "gesamtwert_eur": eur(gesamtwert),
            "positionen": positionen,
            "hinweise": (
                [
                    f"Zu {len(ohne_stammdaten)} Positionen fehlen Stammdaten "
                    f"(Tabelle wertpapier): {', '.join(ohne_stammdaten[:10])}. "
                    "Sie koennen nicht durchgeschaut werden."
                ]
                if ohne_stammdaten
                else []
            ),
        }
