"""Werkzeug: Finanzdaten zu den gehaltenen Einzelwerten.

Kennzahlen vom Broker (Momentaufnahmen, mit Datum), Abschlusswerte von der
SEC (Tatsachen aus eingereichten Berichten, mit Formular und Konzept), und
was sich daraus rechnen laesst - als gerechnet gekennzeichnet. Keine
Kursziele, keine Analystenurteile: das sind Prognosen.
"""

from __future__ import annotations

from typing import Annotated, Any

from mcp.server import MCPServer
from pydantic import Field

from ...finanzen.lage import finanzdetail, finanzlage
from ...konfiguration import konfiguration
from ...speicher import neuester_schnappschuss

HINWEIS = (
    "Kennzahlen (KGV, KBV, Dividendenrendite, Marktkapitalisierung, Beta, Gewinn je "
    "Aktie) stammen vom Broker und gelten am genannten Stand; sie haengen am Kurs. "
    "Abschlusswerte stammen aus den XBRL-Daten der bei der SEC eingereichten "
    "Berichte; je Wert stehen Konzept und Formular dabei. Ein viertes Quartal ist "
    "Jahr minus drei Quartale und als abgeleitet markiert; Quoten und Wachstum sind "
    "gerechnet. Betraege der Abschluesse in der Berichtswaehrung (meist USD), "
    "Kennzahlen des Brokers in EUR."
)


def registriere(server: MCPServer) -> None:
    @server.tool(
        name="finanzdaten",
        title="Finanzdaten zu den Positionen",
        description=(
            "Ohne 'isin': je Einzelwert Kennzahlen (KGV, KBV, Dividendenrendite, "
            "Marktkapitalisierung, Beta, Gewinn je Aktie), das letzte "
            "Geschaeftsjahr und der Stand der SEC-Berichte. Mit 'isin': die "
            "Abschlussreihen (Umsatz, Ergebnis, Cashflow, Bilanz) fuer zwoelf "
            "Quartale und zehn Jahre, die Kursreihe, Dividenden und der "
            "naechste Termin."
        ),
    )
    def finanzdaten(
        isin: Annotated[str | None, Field(default=None, description="ISIN fuer die Tiefe.")] = None,
    ) -> dict[str, Any]:
        schnappschuss = neuester_schnappschuss()
        if schnappschuss is None:
            return {"vorhanden": False, "hinweis": "Noch kein Schnappschuss vorhanden."}
        sec_aktiv = konfiguration().sec_kontakt is not None
        if isin:
            antwort = finanzdetail(schnappschuss["schnappschuss_id"], isin.strip().upper(),
                                   sec_aktiv)
        else:
            antwort = finanzlage(schnappschuss["schnappschuss_id"], sec_aktiv)
        antwort["hinweis"] = HINWEIS
        return antwort
