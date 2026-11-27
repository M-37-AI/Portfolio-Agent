"""Drei Wege zum Modell, ein Ereignisstrom.

* ``claude``: Claude Code (``claude -p``) mit dem Login dieses Rechners.
* ``codex``: Codex (``codex exec --json``) mit dem Login dieses Rechners.
* ``openrouter``: OpenRouter ueber die Chat-Schnittstelle; Schluessel in
  OPENROUTER_API_KEY (legt der Nutzer selbst in seiner .env an).
* ``probe``: keine Verbindung nach aussen, fuer Tests der Oberflaeche.

Claude Code und Codex starten den MCP-Server ``skripte/chat_mcp.py`` und
bekommen nur dessen Werkzeuge: keine Shell, keine Dateien, kein Web. Jeder
Treiber liefert dieselben Ereignisse als dicts:

    {"typ": "sitzung", "id": ...}       Sitzungskennung (Claude Code)
    {"typ": "text", "text": ...}        Antworttext, auch stueckweise
    {"typ": "werkzeug", "name": ...}    ein Werkzeugaufruf beginnt
    {"typ": "fertig", "modell": ...}    Ende
    {"typ": "fehler", "text": ...}      Abbruch mit Grund
"""

from __future__ import annotations

import asyncio
import json
import os
import shutil
import sys
from pathlib import Path
from typing import Any, AsyncIterator

import httpx

from .werkzeuge import chat_server

WURZEL = Path(__file__).resolve().parents[3]
MCP_SKRIPT = WURZEL / "skripte" / "chat_mcp.py"
ARBEITSPLATZ = Path.home() / ".local/share/portfolio-agent/chat-arbeitsplatz"   # leerer Ordner, kein Projekt
ZEITLIMIT_S = 300
OPENROUTER_URL = "https://openrouter.ai/api/v1/chat/completions"

Ereignisse = AsyncIterator[dict[str, Any]]


def programm(name: str) -> str | None:
    """Pfad zu claude bzw. codex - auch wenn ~/.local/bin nicht im PATH des Dienstes steht."""
    for kandidat in (shutil.which(name), Path.home() / ".local/bin" / name, Path("/opt/homebrew/bin") / name):
        if kandidat and Path(kandidat).is_file() and os.access(kandidat, os.X_OK):
            return str(kandidat)
    return None


def mcp_umgebung(mit_betraegen: bool) -> dict[str, str]:
    """Was der MCP-Server braucht, um dieselbe Datenbank zu finden wie das Dashboard.

    Nur Pfade und Schalter, keine Verbindungs-URL: die liest der Server selbst
    aus der .env, so steht kein Passwort in einer Befehlszeile.
    """
    env = {"CHAT_MIT_BETRAEGEN": "ja" if mit_betraegen else "nein"}
    for name in ("PORTFOLIO_AGENT_ENV_DATEI", "PORTFOLIO_AGENT_UMGEBUNG", "PORTFOLIO_AGENT_DATEN"):
        if os.environ.get(name):
            env[name] = os.environ[name]
    return env


def verlauf_als_text(verlauf: list[dict[str, str]]) -> str:
    if not verlauf:
        return ""
    zeilen = ["Bisheriger Gesprächsverlauf:"]
    for z in verlauf[-20:]:
        zeilen.append(f"{'Nutzer' if z.get('rolle') == 'nutzer' else 'Assistent'}: {z.get('text', '').strip()}")
    return "\n".join(zeilen) + "\n\n"


async def _zeilen(prozess: asyncio.subprocess.Process) -> AsyncIterator[dict]:
    assert prozess.stdout
    while True:
        zeile = await prozess.stdout.readline()
        if not zeile:
            break
        try:
            yield json.loads(zeile)
        except json.JSONDecodeError:
            continue


async def _starte(args: list[str], eingabe: str) -> asyncio.subprocess.Process:
    ARBEITSPLATZ.mkdir(parents=True, exist_ok=True)
    prozess = await asyncio.create_subprocess_exec(
        *args, cwd=ARBEITSPLATZ, stdin=asyncio.subprocess.PIPE,
        stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE, limit=16 * 1024 * 1024)
    assert prozess.stdin
    prozess.stdin.write(eingabe.encode())
    await prozess.stdin.drain()
    prozess.stdin.close()
    return prozess


async def _fehlertext(prozess: asyncio.subprocess.Process) -> str:
    assert prozess.stderr
    rest = (await prozess.stderr.read()).decode(errors="replace").strip()
    return rest[-600:] if rest else f"Beendet mit Code {prozess.returncode}."


# ---------------------------------------------------------------- Claude Code
async def claude(system: str, frage: str, verlauf: list, sitzung: str | None,
                 modell: str | None, mit_betraegen: bool) -> Ereignisse:
    pfad = programm("claude")
    if not pfad:
        yield {"typ": "fehler", "text": "Claude Code ist auf diesem Rechner nicht installiert (Befehl claude)."}
        return
    mcp = {"mcpServers": {"portfolio": {"command": sys.executable, "args": [str(MCP_SKRIPT)],
                                        "env": mcp_umgebung(mit_betraegen)}}}
    args = [pfad, "-p", "--output-format", "stream-json", "--verbose", "--include-partial-messages",
            "--mcp-config", json.dumps(mcp), "--strict-mcp-config",
            "--tools", "", "--allowedTools", "mcp__portfolio", "--setting-sources", "",
            "--system-prompt", system]
    if modell:
        args += ["--model", modell]
    if sitzung:
        args += ["--resume", sitzung]
        eingabe = frage
    else:
        eingabe = verlauf_als_text(verlauf) + frage
    prozess = await _starte(args, eingabe)
    geschrieben, nach_werkzeug, ergebnis = False, False, None
    try:
        async for e in _zeilen(prozess):
            art = e.get("type")
            if art == "system" and e.get("subtype") == "init":
                yield {"typ": "sitzung", "id": e.get("session_id")}
            elif art == "stream_event":
                ev = e.get("event", {})
                if ev.get("type") == "content_block_start":
                    block = ev.get("content_block", {})
                    if block.get("type") == "tool_use":
                        yield {"typ": "werkzeug", "name": block.get("name", "").removeprefix("mcp__portfolio__")}
                        nach_werkzeug = True
                elif ev.get("type") == "content_block_delta" and ev.get("delta", {}).get("type") == "text_delta":
                    text = ev["delta"].get("text", "")
                    if nach_werkzeug and geschrieben:
                        text = "\n\n" + text
                    nach_werkzeug = False
                    geschrieben = geschrieben or bool(text)
                    yield {"typ": "text", "text": text}
            elif art == "result":
                ergebnis = e
        await prozess.wait()
    finally:
        if prozess.returncode is None:
            prozess.kill()
    if ergebnis and not ergebnis.get("is_error"):
        if not geschrieben and ergebnis.get("result"):
            yield {"typ": "text", "text": ergebnis["result"]}
        yield {"typ": "fertig", "modell": modell or "Claude Code (Vorgabe)", "kosten_usd": ergebnis.get("total_cost_usd")}
    else:
        grund = (ergebnis or {}).get("result") or await _fehlertext(prozess)
        if "Not logged in" in grund or "/login" in grund:
            grund = ("Claude Code ist auf diesem Rechner nicht angemeldet - jedenfalls nicht für Programme, die "
                     "ohne Bildschirm laufen. Anmelden musst du dich selbst; siehe Hinweis in der Antwort von Claude.")
        yield {"typ": "fehler", "text": grund}


# ---------------------------------------------------------------- Codex
def _toml(text: str) -> str:
    return json.dumps(text)   # JSON-Strings sind gueltige TOML-Strings


async def codex(system: str, frage: str, verlauf: list, sitzung: str | None,
                modell: str | None, mit_betraegen: bool) -> Ereignisse:
    pfad = programm("codex")
    if not pfad:
        yield {"typ": "fehler", "text": "Codex ist auf diesem Rechner nicht installiert (Befehl codex)."}
        return
    env = ", ".join(f"{k} = {_toml(v)}" for k, v in mcp_umgebung(mit_betraegen).items())
    args = [pfad, "exec", "--json", "--skip-git-repo-check", "--ephemeral", "--ignore-user-config",
            "-s", "read-only", "-C", str(ARBEITSPLATZ),
            "-c", 'approval_policy="never"',
            "-c", f"mcp_servers.portfolio.command={_toml(sys.executable)}",
            "-c", f"mcp_servers.portfolio.args=[{_toml(str(MCP_SKRIPT))}]",
            "-c", f"mcp_servers.portfolio.env={{ {env} }}",
            # Ohne Bildschirm kann niemand einen Werkzeugaufruf bestaetigen; mit approval_policy=never
            # lehnt Codex sonst jeden ab. Der Server bietet nur die Depot-Werkzeuge an.
            "-c", 'mcp_servers.portfolio.default_tools_approval_mode="approve"']
    # Nur die Depot-Werkzeuge: keine Shell, kein Browser, keine Plugins
    for merkmal in ("shell_tool", "unified_exec", "apps", "plugins", "browser_use", "computer_use",
                    "image_generation", "in_app_browser", "view_image"):
        args += ["--disable", merkmal]
    if modell:
        args += ["-m", modell]
    args.append("-")
    eingabe = f"{system}\n\n{verlauf_als_text(verlauf)}Frage: {frage}"
    prozess = await _starte(args, eingabe)
    geschrieben, fehler = False, None
    try:
        async for e in _zeilen(prozess):
            art, item = e.get("type"), e.get("item") or {}
            if art == "item.started" and item.get("type") == "mcp_tool_call":
                yield {"typ": "werkzeug", "name": item.get("tool", "")}
            elif art == "item.completed" and item.get("type") == "agent_message":
                yield {"typ": "text", "text": ("\n\n" if geschrieben else "") + item.get("text", "")}
                geschrieben = True
            elif art in ("error", "turn.failed"):
                fehler = e.get("message") or (e.get("error") or {}).get("message") or json.dumps(e)[:400]
        await prozess.wait()
    finally:
        if prozess.returncode is None:
            prozess.kill()
    if fehler or (prozess.returncode and not geschrieben):
        yield {"typ": "fehler", "text": fehler or await _fehlertext(prozess)}
    else:
        yield {"typ": "fertig", "modell": modell or "Codex (Vorgabe)"}


# ---------------------------------------------------------------- OpenRouter
async def openrouter(system: str, frage: str, verlauf: list, sitzung: str | None,
                     modell: str | None, mit_betraegen: bool) -> Ereignisse:
    schluessel = os.environ.get("OPENROUTER_API_KEY", "").strip()
    if not schluessel:
        yield {"typ": "fehler", "text": "Kein OpenRouter-Schlüssel: OPENROUTER_API_KEY in der .env eintragen und das Dashboard neu starten."}
        return
    if not modell:
        yield {"typ": "fehler", "text": "Für OpenRouter bitte ein Modell wählen."}
        return
    server = chat_server(mit_betraegen)
    werkzeuge = [{"type": "function", "function": {"name": t.name, "description": t.description or "",
                                                   "parameters": t.input_schema}}
                 for t in await server.list_tools()]
    nachrichten: list[dict[str, Any]] = [{"role": "system", "content": system}]
    for z in verlauf[-20:]:
        nachrichten.append({"role": "user" if z.get("rolle") == "nutzer" else "assistant", "content": z.get("text", "")})
    nachrichten.append({"role": "user", "content": frage})
    kopf = {"Authorization": f"Bearer {schluessel}", "X-Title": "Portfolio Agent"}
    async with httpx.AsyncClient(timeout=120) as client:
        for _runde in range(12):
            antwort = await client.post(OPENROUTER_URL, headers=kopf,
                                        json={"model": modell, "messages": nachrichten, "tools": werkzeuge})
            if antwort.status_code != 200:
                yield {"typ": "fehler", "text": f"OpenRouter {antwort.status_code}: {antwort.text[:300]}"}
                return
            nachricht = antwort.json()["choices"][0]["message"]
            aufrufe = nachricht.get("tool_calls") or []
            if not aufrufe:
                yield {"typ": "text", "text": nachricht.get("content") or ""}
                yield {"typ": "fertig", "modell": "openrouter/" + modell}
                return
            nachrichten.append({"role": "assistant", "content": nachricht.get("content") or "", "tool_calls": aufrufe})
            for aufruf in aufrufe:
                name = aufruf["function"]["name"]
                yield {"typ": "werkzeug", "name": name}
                try:
                    argumente = json.loads(aufruf["function"].get("arguments") or "{}")
                    r = await server.call_tool(name, argumente)
                    inhalt = "\n".join(getattr(c, "text", "") for c in r.content)
                except Exception as fehler:  # noqa: BLE001 - dem Modell den Grund nennen
                    inhalt = f"Fehler im Werkzeug {name}: {fehler}"
                nachrichten.append({"role": "tool", "tool_call_id": aufruf["id"], "content": inhalt})
    yield {"typ": "fehler", "text": "Abgebrochen: mehr als 12 Werkzeugrunden."}


# ---------------------------------------------------------------- Probe
async def probe(system: str, frage: str, verlauf: list, sitzung: str | None,
                modell: str | None, mit_betraegen: bool) -> Ereignisse:
    server = chat_server(mit_betraegen)
    yield {"typ": "werkzeug", "name": "bestand"}
    r = await server.call_tool("bestand", {})
    daten = json.loads(r.content[0].text)
    groesste = max(daten.get("positionen", []), key=lambda p: p.get("gewicht") or 0, default={})
    text = (f"**Probeantwort ohne Modell.** Deine Frage war: „{frage}“\n\n"
            f"Aus dem Werkzeug `bestand`: {len(daten.get('positionen', []))} Positionen, die größte ist "
            f"{groesste.get('bezeichnung', '–')} mit {round((groesste.get('gewicht') or 0) * 100, 1)} %.\n\n"
            f"- Beträge an das Modell: {'ja' if mit_betraegen else 'nein'}\n- Gesamtwert im Werkzeug: "
            f"{daten.get('gesamtwert_eur', 'nicht enthalten')}")
    for wort in text.split(" "):
        yield {"typ": "text", "text": wort + " "}
        await asyncio.sleep(0.01)
    yield {"typ": "fertig", "modell": "probe"}


TREIBER = {"claude": claude, "codex": codex, "openrouter": openrouter, "probe": probe}


async def mit_zeitlimit(quelle: Ereignisse) -> Ereignisse:
    """Bricht nach ZEITLIMIT_S ab, statt eine Anfrage ewig offen zu halten."""
    ende = asyncio.get_running_loop().time() + ZEITLIMIT_S
    iterator = quelle.__aiter__()
    while True:
        rest = ende - asyncio.get_running_loop().time()
        try:
            yield await asyncio.wait_for(iterator.__anext__(), timeout=max(rest, 0.1))
        except StopAsyncIteration:
            return
        except asyncio.TimeoutError:
            await iterator.aclose()
            yield {"typ": "fehler", "text": f"Keine Antwort nach {ZEITLIMIT_S} Sekunden, abgebrochen."}
            return
