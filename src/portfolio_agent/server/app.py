"""Der MCP-Server.

Kein Werkzeug gibt eine Empfehlung zurueck. Werkzeuge geben Zahlen und Texte
zurueck; die Bewertung ist Sache des Modells und wird ueber das Prognose-Logbuch
protokolliert.

Der Server handelt nicht. Nicht weil es technisch unmoeglich waere, sondern weil
eine undokumentierte Schnittstelle ohne Testumgebung kein Ort fuer automatische
Ordererteilung ist.
"""

from __future__ import annotations

import logging
import sys

from mcp.server import MCPServer

from ..datenbank import migriere

ANLEITUNG = """\
Portfolio Agent - deterministische Analyse eines einzelnen Depots.

Arbeitsteilung: dieser Server rechnet, das Modell liest und bewertet.
Alle Zahlen aus den Werkzeugen sind gerechnet, nicht geschaetzt. Zahlen, die
ein Werkzeug nicht liefert, sind nicht vorhanden - sie duerfen nicht ergaenzt
werden.

Was der Server nicht tut: handeln, Kurse prognostizieren, Empfehlungen geben.
Wer im Depot etwas kauft oder verkauft, ist ein Mensch.

Wichtig fuer die Auswertung:
* Die Durchschau weist immer aus, welcher Teil des Depots nicht aufgeloest
  werden konnte. Dieser Teil ist in keiner Firmen-, Sektor- oder Landquote
  enthalten; die Quoten sind Untergrenzen.
* Swapbasierte Fonds werden nicht durchgerechnet, solange keine Index-
  zusammensetzung hinterlegt ist. Sie erscheinen unter 'nicht_aufgeloest'.
* Als 'unsicher' markierte Zuordnungen stammen aus unscharfem Namensvergleich.
* Der Bestand ist ein Tagesschnappschuss, kein Live-Kurs.

Einschaetzungen gehoeren ins Prognose-Logbuch: 'prognose_eintragen' nimmt nur
falsifizierbare Aussagen an - eine Richtung, ein Bezug, ein Datum.
"""

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    # Auf stdout laeuft das MCP-Protokoll. Jede Zeile Log dort wuerde es
    # zerstoeren, deshalb geht alles nach stderr.
    stream=sys.stderr,
)
protokoll = logging.getLogger("portfolio-agent")


def erzeuge_server() -> MCPServer:
    server = MCPServer(
        name="portfolio-agent",
        title="Portfolio Agent",
        version="0.4.0",
        instructions=ANLEITUNG,
    )

    from .werkzeuge import abweichung, bestand, dokument, durchschau
    from .werkzeuge import finanzen, kommentar, kosten, nachrichten, position, prognose
    from .werkzeuge import risiko, steuer
    from .werkzeuge import transaktionen

    # Lesend zuerst, schreibend zuletzt - die Reihenfolge, in der sie im
    # Werkzeugverzeichnis erscheinen.
    for modul in (bestand, durchschau, abweichung, position, risiko, nachrichten,
                  finanzen, kommentar, transaktionen, steuer, kosten, dokument,
                  prognose):
        modul.registriere(server)

    return server


def main() -> None:
    # Migrationen laufen beim Start: ein Programmstand, der eine neue Spalte
    # braucht, holt sie sich selbst.
    try:
        angewendet = migriere(still=True)
        if angewendet:
            protokoll.info("Migrationen angewendet: %s", ", ".join(angewendet))
    except Exception as fehler:  # noqa: BLE001 - der Server soll die Ursache nennen
        protokoll.error("Migration fehlgeschlagen: %s", fehler)
        raise

    erzeuge_server().run("stdio")


if __name__ == "__main__":
    main()
