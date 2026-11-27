"""Gemeinsame Hilfen der Werkzeuge."""

from __future__ import annotations

from datetime import date
from typing import Any


def stichtag_aus(text: str | None) -> date | None:
    if not text:
        return None
    try:
        return date.fromisoformat(text)
    except ValueError as fehler:
        raise ValueError(f"Stichtag {text!r} ist kein Datum im Format JJJJ-MM-TT") from fehler


def kein_schnappschuss(stichtag: date | None) -> dict[str, Any]:
    """Einheitliche Antwort, wenn noch kein Bestand vorliegt.

    Ein fehlender Schnappschuss ist ein Betriebszustand, kein Fehler. Das
    Modell soll ihn benennen koennen, statt eine Ausnahme zu sehen.
    """
    return {
        "vorhanden": False,
        "stichtag": stichtag.isoformat() if stichtag else None,
        "hinweis": (
            "Kein Schnappschuss in der Datenbank. Der taegliche Abruf hat noch "
            "nicht gelaufen oder ist fehlgeschlagen - siehe 'skripte/abruf.py' "
            "und das Abrufprotokoll."
        ),
    }
