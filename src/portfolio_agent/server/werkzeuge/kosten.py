"""Werkzeug: Kosten.

Was das Depot laufend kostet - laufende Fondskosten auf die tatsaechlich
gehaltenen Betraege gerechnet, dazu die angefallenen Ordergebuehren.

Die TER kommt aus dem Basisinformationsblatt und wird vom Modell dort gelesen,
nicht geschaetzt. Fehlt sie, sagt das Werkzeug das: eine angenommene TER von
0,20 % sieht aus wie eine Zahl und ist eine Vermutung.
"""

from __future__ import annotations

from datetime import date
from decimal import Decimal
from typing import Annotated, Any

from mcp.server import MCPServer
from pydantic import Field

from ...darstellung import eur, quote
from ...datenbank import abfrage
from ...speicher import neuester_schnappschuss
from .gemeinsam import kein_schnappschuss, stichtag_aus


def registriere(server: MCPServer) -> None:
    @server.tool(
        name="kosten",
        title="Kosten des Depots",
        description=(
            "Laufende Kosten je Fondsposition (TER und Transaktionskosten des "
            "Fonds, auf den gehaltenen Betrag gerechnet) sowie die im Zeitraum "
            "angefallenen Ordergebuehren und einbehaltenen Steuern. Fonds ohne "
            "hinterlegte Kostenangabe werden gesondert ausgewiesen statt mit "
            "einem angenommenen Satz gerechnet."
        ),
    )
    def kosten(
        stichtag: Annotated[str | None, Field(default=None)] = None,
        jahr: Annotated[
            int | None,
            Field(default=None, description="Jahr fuer die Gebuehren; sonst das laufende."),
        ] = None,
    ) -> dict[str, Any]:
        tag = stichtag_aus(stichtag)
        schnappschuss = neuester_schnappschuss(tag)
        if schnappschuss is None:
            return kein_schnappschuss(tag)

        zeilen = abfrage(
            """
            select b.isin, b.wert_eur, w.name, w.art,
                   k.ter, k.transaktionskosten, k.erfolgsgebuehr, k.stand, k.quelle
            from bestand b
            join wertpapier w on w.isin = b.isin
            left join fondskosten k on k.isin = b.isin
            where b.schnappschuss_id = %(id)s and w.art = 'fonds'
            order by b.wert_eur desc
            """,
            {"id": schnappschuss["schnappschuss_id"]},
        )

        mit_angabe, ohne_angabe = [], []
        laufend_gesamt = Decimal(0)
        wert_mit_angabe = Decimal(0)

        for z in zeilen:
            if z["ter"] is None:
                ohne_angabe.append(
                    {"isin": z["isin"], "bezeichnung": z["name"],
                     "wert_eur": eur(z["wert_eur"])}
                )
                continue
            satz = (
                Decimal(z["ter"])
                + Decimal(z["transaktionskosten"] or 0)
                + Decimal(z["erfolgsgebuehr"] or 0)
            )
            jaehrlich = Decimal(z["wert_eur"]) * satz
            laufend_gesamt += jaehrlich
            wert_mit_angabe += Decimal(z["wert_eur"])
            mit_angabe.append(
                {
                    "isin": z["isin"],
                    "bezeichnung": z["name"],
                    "wert_eur": eur(z["wert_eur"]),
                    "ter": quote(z["ter"]),
                    "transaktionskosten": quote(z["transaktionskosten"]),
                    "gesamtsatz": quote(satz),
                    "kosten_pro_jahr_eur": eur(jaehrlich),
                    "stand": z["stand"].isoformat() if z["stand"] else None,
                    "quelle": z["quelle"],
                }
            )

        steuerjahr = jahr or date.today().year
        gebuehren = abfrage(
            """
            select coalesce(sum(gebuehren_eur), 0) as gebuehren,
                   coalesce(sum(steuern_eur), 0) as steuern,
                   count(*) as buchungen
            from transaktion
            where extract(year from datum) = %(jahr)s
            """,
            {"jahr": steuerjahr},
        )[0]

        hinweise = []
        if ohne_angabe:
            hinweise.append(
                f"Zu {len(ohne_angabe)} Fonds ist keine TER hinterlegt "
                f"({eur(sum(Decimal(str(f['wert_eur'])) for f in ohne_angabe))} EUR "
                "Depotwert). Sie fehlen in der Kostensumme. Die TER steht im "
                "Basisinformationsblatt und gehoert in die Tabelle fondskosten."
            )

        return {
            "vorhanden": True,
            "stichtag": schnappschuss["stichtag"].isoformat(),
            "laufende_kosten": {
                "pro_jahr_eur": eur(laufend_gesamt),
                "erfasster_fondswert_eur": eur(wert_mit_angabe),
                "mittlerer_satz": quote(
                    laufend_gesamt / wert_mit_angabe if wert_mit_angabe else 0
                ),
                "positionen": mit_angabe,
            },
            "ohne_kostenangabe": ohne_angabe,
            "gebuehren_im_jahr": {
                "jahr": steuerjahr,
                "ordergebuehren_eur": eur(gebuehren["gebuehren"]),
                "einbehaltene_steuern_eur": eur(gebuehren["steuern"]),
                "buchungen": gebuehren["buchungen"],
            },
            "hinweise": hinweise,
        }
