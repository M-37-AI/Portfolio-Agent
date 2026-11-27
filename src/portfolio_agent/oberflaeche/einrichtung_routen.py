"""Routen der Einrichtung (/api/einrichtung/...).

Schreibende Aufrufe nehmen nur JSON von der eigenen Seite an. Telefonnummer
und PIN laufen durch, ohne protokolliert oder gespeichert zu werden.
"""

from __future__ import annotations

import asyncio
import json

from starlette.requests import Request
from starlette.responses import JSONResponse, Response
from starlette.routing import Route

from .. import einrichtung as E
from ..chat.route import _eigene_seite

GRENZE = 12_000_000


async def _daten(anfrage: Request) -> tuple[dict | None, JSONResponse | None]:
    if not _eigene_seite(anfrage):
        return None, JSONResponse({"fehler": "Nur von der eigenen Seite."}, status_code=403)
    if "application/json" not in anfrage.headers.get("content-type", ""):
        return None, JSONResponse({"fehler": "JSON erwartet."}, status_code=415)
    roh = await anfrage.body()
    if len(roh) > GRENZE:
        return None, JSONResponse({"fehler": "Zu groß."}, status_code=413)
    try:
        daten = json.loads(roh or b"{}")
    except ValueError:
        return None, JSONResponse({"fehler": "Kein gültiges JSON."}, status_code=400)
    if not isinstance(daten, dict):
        return None, JSONResponse({"fehler": "Kein gültiges JSON."}, status_code=400)
    return daten, None


def _fehler(text: str, status: int = 400) -> JSONResponse:
    return JSONResponse({"fehler": text}, status_code=status)


async def zustand(anfrage: Request) -> JSONResponse:
    return JSONResponse(await asyncio.to_thread(E.zustand))


async def speichern(anfrage: Request) -> JSONResponse:
    daten, fehler = await _daten(anfrage)
    if fehler:
        return fehler
    werte = daten.get("werte")
    if not isinstance(werte, dict):
        return _fehler("Keine Werte.")
    try:
        await asyncio.to_thread(E.speichere, werte)
    except ValueError as f:
        return _fehler(str(f))
    return JSONResponse(await asyncio.to_thread(E.zustand))


async def tr_stand(anfrage: Request) -> JSONResponse:
    return JSONResponse(E.KOPPLUNG.stand())


async def tr_start(anfrage: Request) -> JSONResponse:
    daten, fehler = await _daten(anfrage)
    if fehler:
        return fehler
    try:
        E.KOPPLUNG.starten(str(daten.get("nummer") or ""), str(daten.get("pin") or ""))
    except ValueError as f:
        return _fehler(str(f))
    return JSONResponse(E.KOPPLUNG.stand())


async def tr_code(anfrage: Request) -> JSONResponse:
    daten, fehler = await _daten(anfrage)
    if fehler:
        return fehler
    try:
        E.KOPPLUNG.code(str(daten.get("code") or ""))
    except ValueError as f:
        return _fehler(str(f))
    return JSONResponse(E.KOPPLUNG.stand())


async def tr_abbrechen(anfrage: Request) -> JSONResponse:
    daten, fehler = await _daten(anfrage)
    if fehler:
        return fehler
    E.KOPPLUNG.abbrechen()
    return JSONResponse(E.KOPPLUNG.stand())


async def csv_pruefen(anfrage: Request) -> JSONResponse:
    daten, fehler = await _daten(anfrage)
    if fehler:
        return fehler
    try:
        return JSONResponse(await asyncio.to_thread(
            E.pruefe_csv, str(daten.get("positionen") or ""), str(daten.get("buchungen") or "")))
    except ValueError as f:
        return _fehler(str(f))


async def csv_speichern(anfrage: Request) -> JSONResponse:
    daten, fehler = await _daten(anfrage)
    if fehler:
        return fehler
    try:
        ergebnis = await asyncio.to_thread(
            E.speichere_csv, str(daten.get("positionen") or ""), str(daten.get("buchungen") or ""))
    except ValueError as f:
        return _fehler(str(f))
    return JSONResponse({**ergebnis, "zustand": await asyncio.to_thread(E.zustand)})


async def vorlage(anfrage: Request) -> Response:
    art = anfrage.path_params["art"]
    text = E.VORLAGEN.get(art)
    if text is None:
        return _fehler("Unbekannte Vorlage.", 404)
    return Response(text, media_type="text/csv; charset=utf-8",
                    headers={"Content-Disposition": f'attachment; filename="{art}.csv"'})


async def ollama(anfrage: Request) -> JSONResponse:
    return JSONResponse({"modelle": await asyncio.to_thread(E.ollama_modelle)})


ROUTEN = [
    Route("/api/einrichtung", zustand),
    Route("/api/einrichtung/speichern", speichern, methods=["POST"]),
    Route("/api/einrichtung/tr", tr_stand),
    Route("/api/einrichtung/tr/start", tr_start, methods=["POST"]),
    Route("/api/einrichtung/tr/code", tr_code, methods=["POST"]),
    Route("/api/einrichtung/tr/abbrechen", tr_abbrechen, methods=["POST"]),
    Route("/api/einrichtung/csv/pruefen", csv_pruefen, methods=["POST"]),
    Route("/api/einrichtung/csv/speichern", csv_speichern, methods=["POST"]),
    Route("/api/einrichtung/vorlage/{art}", vorlage),
    Route("/api/einrichtung/ollama", ollama),
]
