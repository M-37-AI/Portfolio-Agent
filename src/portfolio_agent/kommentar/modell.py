"""Die Sprachmodelle hinter den Kommentaren - austauschbar, wie die Depotquelle.

Zwei Wege: die Anthropic-API mit Schluessel, oder Ollama auf dem eigenen
Rechner. Welcher, steht in der .env (KOMMENTAR_MODELL), und ohne Eintrag
gibt es kein Modell - dann sagt die Seite, warum kein Kommentar da ist,
statt einen zu erfinden.

Was den Rechner verlaesst, entscheidet die Wahl: bei Ollama nichts, bei
Anthropic der Prompt. Der enthaelt Firmennamen, Gewichte und Kennzahlen -
keine Betraege, sofern KOMMENTAR_MIT_BETRAEGEN nicht auf ja steht.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol, runtime_checkable

import httpx

ANTWORTFRIST = 120.0
HOECHSTZAHL_TOKENS = 2500


@runtime_checkable
class Sprachmodell(Protocol):
    name: str

    def antworte(self, system: str, nutzer: str) -> str: ...


@dataclass
class AnthropicModell:
    schluessel: str
    modell: str = "claude-sonnet-5"
    client: httpx.Client | None = None

    @property
    def name(self) -> str:
        return self.modell

    def antworte(self, system: str, nutzer: str) -> str:
        client = self.client or httpx.Client(timeout=ANTWORTFRIST)
        try:
            antwort = client.post(
                "https://api.anthropic.com/v1/messages",
                headers={"x-api-key": self.schluessel, "anthropic-version": "2023-06-01",
                         "content-type": "application/json"},
                json={"model": self.modell, "max_tokens": HOECHSTZAHL_TOKENS, "system": system,
                      "messages": [{"role": "user", "content": nutzer}]},
            )
            antwort.raise_for_status()
            daten = antwort.json()
        finally:
            if self.client is None:
                client.close()
        teile = [t.get("text", "") for t in daten.get("content", []) if t.get("type") == "text"]
        text = "".join(teile).strip()
        if not text:
            raise RuntimeError("Das Modell hat keinen Text geliefert.")
        return text


@dataclass
class OllamaModell:
    modell: str
    adresse: str = "http://127.0.0.1:11434"
    client: httpx.Client | None = None

    @property
    def name(self) -> str:
        return f"ollama:{self.modell}"

    def antworte(self, system: str, nutzer: str) -> str:
        client = self.client or httpx.Client(timeout=ANTWORTFRIST)
        try:
            antwort = client.post(
                f"{self.adresse}/api/chat",
                json={"model": self.modell, "stream": False,
                      "messages": [{"role": "system", "content": system},
                                   {"role": "user", "content": nutzer}]},
            )
            antwort.raise_for_status()
            daten = antwort.json()
        finally:
            if self.client is None:
                client.close()
        text = ((daten.get("message") or {}).get("content") or "").strip()
        if not text:
            raise RuntimeError("Das Modell hat keinen Text geliefert.")
        return text


def modell_aus_konfiguration(kommentar_modell: str | None, anthropic_schluessel: str | None,
                             ollama_adresse: str | None = None) -> tuple[Sprachmodell | None, str | None]:
    """Das Modell laut .env - oder None und der Grund, warum keines."""
    if not kommentar_modell:
        return None, ("KOMMENTAR_MODELL ist nicht gesetzt. Beispiele: "
                      "anthropic:claude-sonnet-5 oder ollama:llama3.1")
    anbieter, _, modell = kommentar_modell.partition(":")
    anbieter = anbieter.strip().lower()
    if anbieter == "anthropic":
        if not anthropic_schluessel:
            return None, "ANTHROPIC_API_KEY ist nicht gesetzt."
        return AnthropicModell(anthropic_schluessel, modell or "claude-sonnet-5"), None
    if anbieter == "ollama":
        if not modell:
            return None, "KOMMENTAR_MODELL=ollama:<modell> braucht einen Modellnamen."
        return OllamaModell(modell, ollama_adresse or "http://127.0.0.1:11434"), None
    return None, f"Anbieter {anbieter!r} unbekannt (anthropic oder ollama)."
