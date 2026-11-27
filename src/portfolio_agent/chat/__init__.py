"""Fragen an das Dashboard: ein Chat ueber Claude Code, Codex oder OpenRouter.

Alle drei Anbieter bekommen dieselben Werkzeuge wie der MCP-Server aus
``portfolio_agent.server`` - der Chat rechnet nichts selbst, und wo er eine Zahl
nennt, kommt sie aus einem Werkzeug. Euro-Betraege und Stueckzahlen gehen nur
an das Modell, wenn der Schalter im Chat das erlaubt (Vorgabe: nein).
"""
