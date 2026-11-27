#!/usr/bin/env python3
"""MCP-Server fuer den Chat im Dashboard (stdio). Claude Code und Codex starten ihn.

Wie ``portfolio-agent``, aber ohne Euro-Betraege und Stueckzahlen, solange
CHAT_MIT_BETRAEGEN nicht "ja" ist. Siehe portfolio_agent/chat/werkzeuge.py.
"""
from __future__ import annotations

import logging
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

# stdout gehoert dem MCP-Protokoll
logging.basicConfig(level=logging.WARNING, stream=sys.stderr)

from portfolio_agent.chat.werkzeuge import chat_server, mit_betraegen_aus_umgebung  # noqa: E402

if __name__ == "__main__":
    chat_server(mit_betraegen_aus_umgebung()).run("stdio")
