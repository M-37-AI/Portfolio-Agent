#!/usr/bin/env python3
"""Rauchprobe: startet den Server ueber stdio und ruft jedes Werkzeug einmal auf.

Aufruf: uv run skripte/rauchprobe.py [werkzeug ...]

Prueft nicht die Zahlen - das tut der Prueflauf in tests/ - sondern dass der
Server ueber das Protokoll erreichbar ist und jedes Werkzeug antwortet. Genau
das ist die Frage, die ein Prueflauf ohne Datenbank nicht beantworten kann.
"""

from __future__ import annotations

import asyncio
import json
import os
import sys
from pathlib import Path

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

WURZEL = Path(__file__).resolve().parents[1]

# Ein Aufruf je Werkzeug, mit Argumenten, die auf dem Demo-Seed etwas liefern.
AUFRUFE: list[tuple[str, dict]] = [
    ("bestand", {}),
    ("durchschau", {"achse": "firma"}),
    ("durchschau", {"achse": "sektor", "mindestgewicht": 0.01}),
    ("durchschau_firma", {"firma": "nvidia"}),
    ("abweichung", {"achse": "sektor"}),
    ("risikoprofil", {}),
    # Ein Name, der im Seed vorkommt: so laeuft auch die Namensaufloesung mit.
    ("position_pruefen", {"name": "NVIDIA", "betrag_eur": 1000}),
    ("transaktionen", {}),
    ("steuerlage", {}),
    ("teilverkauf", {"isin": "US67066G1040", "stueck": 8}),
    ("kosten", {}),
    ("dokument", {}),
    ("prognose_eintragen", {
        "aussage": "Tech ist ambitioniert bewertet",
        "begruendung": "Bauchgefuehl",
    }),
    ("prognose_eintragen", {
        "aussage": "NVIDIA liegt am 31.12.2026 unter 100 EUR",
        "bezug": "US67066G1040",
        "richtung": "unter",
        "schwelle": 100,
        "pruefdatum": "2026-12-31",
        "begruendung": "Rauchprobe",
    }),
    ("prognose_pruefen", {}),
]


def kurzfassung(text: str, laenge: int = 240) -> str:
    try:
        daten = json.loads(text)
    except json.JSONDecodeError:
        return text[:laenge]
    return json.dumps(daten, ensure_ascii=False)[:laenge]


async def main() -> int:
    gewuenscht = set(sys.argv[1:])
    umgebung = dict(os.environ)
    umgebung.setdefault("PORTFOLIO_AGENT_UMGEBUNG", "entwicklung")

    parameter = StdioServerParameters(
        command=sys.executable,
        args=["-m", "portfolio_agent.server.app"],
        env=umgebung,
        cwd=str(WURZEL),
    )

    fehler = 0
    async with stdio_client(parameter) as (lesen, schreiben):
        async with ClientSession(lesen, schreiben) as sitzung:
            start = await sitzung.initialize()
            print(f"Server: {start.server_info.name} {start.server_info.version}")

            werkzeuge = (await sitzung.list_tools()).tools
            print(f"Werkzeuge: {len(werkzeuge)}")
            for werkzeug in werkzeuge:
                print(f"  - {werkzeug.name}")
            print()

            vorhanden = {w.name for w in werkzeuge}
            for name, argumente in AUFRUFE:
                if name not in vorhanden or (gewuenscht and name not in gewuenscht):
                    continue
                antwort = await sitzung.call_tool(name, argumente)
                inhalt = "".join(
                    getattr(teil, "text", "") for teil in antwort.content
                )
                marke = "FEHLER" if antwort.is_error else "ok"
                if antwort.is_error:
                    fehler += 1
                argtext = json.dumps(argumente, ensure_ascii=False) if argumente else ""
                print(f"[{marke}] {name} {argtext}")
                print(f"       {kurzfassung(inhalt)}")
                print()

    print("Rauchprobe bestanden." if not fehler else f"{fehler} Aufruf(e) fehlgeschlagen.")
    return 1 if fehler else 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
