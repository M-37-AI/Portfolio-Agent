"""Werkzeug: was zu einer einzelnen Position bekannt ist.

Die Antwort haengt an der Art des Papiers, weil die Frage eine andere ist:

* Bei einem Einzelwert sind es Nachrichten und der Unternehmenskalender -
  wann Quartalszahlen kamen, wann der naechste Termin ist.
* Bei einem Fonds gibt es weder Quartalszahlen noch Hauptversammlung. Die
  interessante Frage lautet dort, was drinsteckt.

Eine Grenze steht ausdruecklich dabei: der Broker liefert die *Termine* der
Quartalsveroeffentlichungen, nicht die *Zahlen*. Umsatz, Gewinn und Ergebnis je
Aktie stehen im Text der Meldungen und im Geschaeftsbericht. Genau da verlaeuft
die Arbeitsteilung dieses Projekts - der Server haelt Termine und Texte, das
Modell liest sie. Eine Quartalszahl als Feld waere geraten.
"""

from __future__ import annotations

from datetime import date
from decimal import Decimal
from typing import Annotated, Any

from mcp.server import MCPServer
from pydantic import Field

from ...darstellung import prozent, quote
from ...datenbank import abfrage, eine_zeile
from ...speicher import neuester_schnappschuss

_HINWEIS_ZAHLEN = (
    "Der Broker liefert die Termine der Quartalsveroeffentlichungen, nicht die "
    "Zahlen. Umsatz, Gewinn und Ergebnis je Aktie stehen im Text der Meldungen "
    "und im Geschaeftsbericht - sie sind zu lesen, nicht aus einem Feld zu "
    "nehmen. Meldungen um das Datum der letzten Veroeffentlichung herum tragen "
    "sie in aller Regel."
)


def registriere(server: MCPServer) -> None:
    @server.tool(
        name="position_detail",
        title="Was zu einer Position bekannt ist",
        description=(
            "Zu einem Einzelwert: die juengsten Nachrichten und der "
            "Unternehmenskalender mit den Terminen der Quartalsveroeffentlichungen "
            "(vergangene und kommende). Zu einem Fonds stattdessen seine "
            "Bestandteile mit Gewichten - dort gibt es keine Quartalszahlen. "
            "Die Zahlen der Quartale liefert der Broker nicht; sie stehen in den "
            "verlinkten Meldungen und im Geschaeftsbericht und sind zu lesen."
        ),
    )
    def position_detail(
        isin: Annotated[str, Field(description="ISIN der Position.")],
        nachrichten: Annotated[
            int, Field(default=10, ge=0, le=50, description="Anzahl Meldungen.")
        ] = 10,
        bestandteile: Annotated[
            int,
            Field(default=25, ge=0, le=500,
                  description="Anzahl Fondsbestandteile, nach Gewicht."),
        ] = 25,
    ) -> dict[str, Any]:
        papier = isin.strip().upper()
        wertpapier = eine_zeile(
            "select isin, name, art, replikationsart, index_name, emittent, "
            "firmen_id from wertpapier where isin = %(isin)s",
            {"isin": papier},
        )
        if wertpapier is None:
            return {
                "gefunden": False,
                "isin": papier,
                "hinweis": "Zu dieser ISIN sind keine Stammdaten erfasst.",
            }

        antwort: dict[str, Any] = {
            "gefunden": True,
            "isin": papier,
            "name": wertpapier["name"],
            "art": wertpapier["art"],
            "nachrichten": _nachrichten(papier, nachrichten),
        }

        if wertpapier["art"] == "fonds":
            antwort |= _fondsbestandteile(papier, wertpapier, bestandteile)
        else:
            antwort |= _unternehmen(papier)

        return antwort


def _nachrichten(isin: str, anzahl: int) -> list[dict[str, Any]]:
    if not anzahl:
        return []
    return [
        {
            "veroeffentlicht_am": z["veroeffentlicht_am"].isoformat(),
            "schlagzeile": z["schlagzeile"],
            "zusammenfassung": z["zusammenfassung"],
            "anbieter": z["anbieter"],
            "url": z["url"],
            "quelle": z["quelle"],
            "sprache": z["sprache"],
        }
        for z in abfrage(
            "select veroeffentlicht_am, schlagzeile, zusammenfassung, anbieter, url, "
            "quelle, sprache "
            "from nachricht where isin = %(isin)s "
            "order by veroeffentlicht_am desc limit %(anzahl)s",
            {"isin": isin, "anzahl": anzahl},
        )
    ]


def _unternehmen(isin: str) -> dict[str, Any]:
    """Unternehmenskalender: vergangene und kommende Termine, getrennt."""
    termine = abfrage(
        "select art, zeitpunkt, titel, beschreibung, webcast_url "
        "from unternehmensereignis where isin = %(isin)s order by zeitpunkt desc",
        {"isin": isin},
    )
    heute = date.today()

    def als_liste(auswahl):
        return [
            {
                "art": z["art"], "datum": z["zeitpunkt"].isoformat(),
                "titel": z["titel"], "beschreibung": z["beschreibung"],
                "webcast_url": z["webcast_url"],
            }
            for z in auswahl
        ]

    quartale = [z for z in termine if z["art"] == "quartalszahlen"]
    vergangen = [z for z in quartale if z["zeitpunkt"] <= heute]
    kommend = [z for z in quartale if z["zeitpunkt"] > heute]

    letzte = vergangen[0]["zeitpunkt"] if vergangen else None
    return {
        "quartalszahlen": {
            "letzte_veroeffentlichung": letzte.isoformat() if letzte else None,
            "tage_seither": (heute - letzte).days if letzte else None,
            "naechste_veroeffentlichung": (
                kommend[-1]["zeitpunkt"].isoformat() if kommend else None
            ),
            "vergangene": als_liste(vergangen[:8]),
            "kommende": als_liste(reversed(kommend)),
            "hinweis": _HINWEIS_ZAHLEN,
        },
        "weitere_termine": als_liste(
            [z for z in termine if z["art"] != "quartalszahlen"][:12]
        ),
    }


def _fondsbestandteile(isin: str, wertpapier: dict, anzahl: int) -> dict[str, Any]:
    """Was in dem Fonds steckt - samt dem, was nicht aufgeloest werden konnte."""
    stichtag = eine_zeile(
        "select max(stichtag) as stichtag from fondsbestand where fonds_isin = %(isin)s",
        {"isin": isin},
    )
    if not stichtag or stichtag["stichtag"] is None:
        return {
            "bestandteile": [],
            "hinweis": (
                "Zu diesem Fonds ist keine Bestandsdatei hinterlegt. Ohne sie "
                "ist er nicht durchschaubar und erscheint in der Durchschau in "
                "voller Hoehe als nicht aufgeloest. Die Adresse der taeglichen "
                "CSV gehoert in 'wertpapier.bestandsquelle'."
            ),
        }

    tag = stichtag["stichtag"]
    zeilen = abfrage(
        """
        select f.rohtext_name, f.titel_isin, f.gewicht, f.sektor_roh, f.land_roh,
               f.topf, f.zuordnungsart, f.zuordnung_sicher, f.firmen_id,
               fi.name as firmenname
        from fondsbestand f
        left join firma fi on fi.firmen_id = f.firmen_id
        where f.fonds_isin = %(isin)s and f.stichtag = %(tag)s
        order by f.gewicht desc
        """,
        {"isin": isin, "tag": tag},
    )

    summe = sum((Decimal(z["gewicht"]) for z in zeilen), Decimal(0))
    firmen = [z for z in zeilen if z["firmen_id"]]
    keine_firma = [z for z in zeilen if z["topf"]]

    return {
        "bestandsstichtag": tag.isoformat(),
        "replikationsart": wertpapier["replikationsart"],
        "index_name": wertpapier["index_name"],
        "emittent": wertpapier["emittent"],
        "zeilen_gesamt": len(zeilen),
        "abgedeckt": quote(summe),
        "bestandteile": [
            {
                "name": z["firmenname"] or z["rohtext_name"],
                "rohtext": z["rohtext_name"],
                "isin": z["titel_isin"],
                "gewicht": quote(z["gewicht"]),
                "sektor": z["sektor_roh"],
                "land": z["land_roh"],
                "zuordnung": z["zuordnungsart"],
                "zuordnung_sicher": z["zuordnung_sicher"],
                "keine_firma": z["topf"],
            }
            for z in zeilen[:anzahl]
        ],
        "firmen": len(firmen),
        "nicht_firmen": len(keine_firma),
        "hinweis": (
            f"Die Bestandsdatei vom {tag} deckt {prozent(summe, 4)} des Fonds ab; "
            f"die fehlenden {prozent(1 - summe, 4)} sind Fondskasse, Derivate, "
            "Wertpapierleihe oder Kleinstpositionen und werden nicht auf Firmen "
            "verteilt. Zu einem Fonds gibt es keine Quartalszahlen - die "
            "Bestandteile sind die Antwort auf die entsprechende Frage."
        ),
    }
