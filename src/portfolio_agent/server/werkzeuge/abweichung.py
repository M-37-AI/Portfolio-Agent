"""Werkzeug: Abweichung von der Zielallokation.

Die Zielallokation kommt von Hand und wird hier nur gelesen. Sie ist die eine
Eingabe, die kein Modell treffen darf.
"""

from __future__ import annotations

from typing import Annotated, Any

from mcp.server import MCPServer
from pydantic import Field

from ...darstellung import eur, quote
from ...durchschau import rechne_abweichung, verdichte
from ...durchschau.verdichtung import ACHSEN
from ...speicher import klassifikationen, zielallokation
from .durchschau import lade_und_rechne


def registriere(server: MCPServer) -> None:
    @server.tool(
        name="abweichung",
        title="Abweichung von der Zielallokation",
        description=(
            "Stellt die durchgeschauten Istgewichte der von Hand gepflegten "
            "Zielallokation gegenueber. Liefert je Schluessel Ist, Soll, "
            "Abweichung und den EUR-Betrag, der die Sollquote herstellen wuerde. "
            "Das ist eine Groessenordnung, keine Empfehlung. Ist keine "
            "Zielallokation hinterlegt, sagt das Werkzeug das - es erfindet keine."
        ),
    )
    def abweichung(
        achse: Annotated[
            str, Field(default="sektor", description=f"Eine von: {', '.join(ACHSEN)}.")
        ] = "sektor",
        stichtag: Annotated[str | None, Field(default=None)] = None,
    ) -> dict[str, Any]:
        if achse not in ACHSEN:
            raise ValueError(f"Achse {achse!r} unbekannt; erlaubt: {', '.join(ACHSEN)}")

        _, ergebnis, fehlend = lade_und_rechne(stichtag)
        if fehlend:
            return fehlend

        soll = zielallokation(achse, ergebnis.stichtag)
        if not soll:
            return {
                "vorhanden": False,
                "achse": achse,
                "hinweis": (
                    f"Fuer die Achse {achse!r} ist keine Zielallokation "
                    "hinterlegt. Sie wird von Hand in der Tabelle "
                    "'zielallokation' gepflegt und bewusst nicht hergeleitet."
                ),
            }

        verdichtung = verdichte(ergebnis, achse, klassifikationen())
        bericht = rechne_abweichung(verdichtung, soll)

        return {
            "vorhanden": True,
            "stichtag": ergebnis.stichtag.isoformat(),
            "achse": achse,
            "gesamtwert_eur": eur(bericht.gesamtwert_eur),
            "summe_soll": quote(bericht.summe_soll),
            "nicht_aufgeloest_gewicht": quote(bericht.nicht_aufgeloest_gewicht),
            "zeilen": [
                {
                    "schluessel": z.schluessel,
                    "ist_gewicht": quote(z.ist_gewicht),
                    "soll_gewicht": quote(z.soll_gewicht) if not z.ohne_ziel else None,
                    "abweichung": quote(z.abweichung),
                    "abweichung_eur": eur(z.abweichung_eur),
                    "ohne_sollvorgabe": z.ohne_ziel,
                }
                for z in bericht.zeilen
            ],
            "hinweis": bericht.hinweis,
        }
