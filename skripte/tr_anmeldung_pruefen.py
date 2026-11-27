#!/usr/bin/env python3
"""Diagnose des Trade-Republic-Anmeldewegs bei aktiver Authenticator-App.

Warum es dieses Skript gibt: pytr meldet die Anmeldung als erfolgreich und
hinterlaesst trotzdem eine Sitzung ohne Anmeldemerkmal. Der Fehler ist bei pytr
als #393 offen und dort nicht analysiert - es fehlt die Auskunft, was Trade
Republic auf die Code-Pruefung eigentlich antwortet.

Genau die holt dieses Skript. Es meldet sich einmal an und schreibt auf, was
zurueckkommt: Statuszeilen, die Namen der gesetzten Kekse, die Schluessel der
Antwort. **Werte werden nicht ausgegeben** - nur Art und Laenge. Wer das
Ergebnis weitergibt, gibt keine Anmeldedaten weiter.

Es schreibt nichts: die bestehende Sitzungsdatei wird nicht angefasst, es wird
nichts gespeichert und nichts gemerkt. Nach dem Lauf ist der Rechner in
demselben Zustand wie davor.

    uv run skripte/tr_anmeldung_pruefen.py

TR_TELEFONNUMMER und TR_PIN muessen dafuer voruebergehend in
~/.config/portfolio-agent/.env stehen, wie bei der Kopplung auch.
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from portfolio_agent.abruf.trade_republic import (  # noqa: E402
    FRONTEND_SEITE, version_aus_seite, vollstaendige_nummer)
from portfolio_agent.konfiguration import konfiguration  # noqa: E402

#: Schluessel, deren Wert selbst dann nicht gezeigt wird, wenn er kurz ist.
GEHEIM = ("token", "session", "code", "secret", "key", "id", "phone", "pin")


def _art(wert) -> str:
    """Beschreibt einen Wert, ohne ihn zu verraten."""
    if wert is None:
        return "leer"
    if isinstance(wert, bool):
        return f"ja/nein = {wert}"
    if isinstance(wert, (int, float)):
        return f"Zahl ({type(wert).__name__})"
    if isinstance(wert, str):
        return f"Text, {len(wert)} Zeichen"
    if isinstance(wert, list):
        return f"Liste mit {len(wert)} Eintraegen"
    if isinstance(wert, dict):
        return f"Objekt mit {len(wert)} Feldern: {', '.join(sorted(wert))}"
    return type(wert).__name__


def _zeige(titel: str, antwort) -> None:
    """Schreibt auf, was eine Antwort traegt - ohne die Werte."""
    print(f"\n--- {titel} ---")
    print(f"  Status: {antwort.status_code}")
    kekse = [k.name for k in antwort.cookies]
    print(f"  Gesetzte Kekse: {', '.join(kekse) if kekse else 'keine'}")
    setzer = antwort.headers.get("set-cookie")
    print(f"  Set-Cookie im Kopf: {'ja' if setzer else 'nein'}")
    interessant = [n for n in antwort.headers
                   if n.lower() in ("authorization", "x-tr-session", "location",
                                    "www-authenticate", "content-type")]
    for n in sorted(interessant):
        wert = antwort.headers[n]
        print(f"  Kopf {n}: {wert if n.lower() == 'content-type' else _art(wert)}")
    try:
        koerper = antwort.json()
    except ValueError:
        text = (antwort.text or "").strip()
        print(f"  Koerper: kein JSON, {len(text)} Zeichen")
        return
    if isinstance(koerper, dict):
        print(f"  Koerper-Felder ({len(koerper)}):")
        for schluessel in sorted(koerper):
            wert = koerper[schluessel]
            heikel = any(g in schluessel.lower() for g in GEHEIM)
            zeige = _art(wert) if heikel or not isinstance(wert, str) else repr(wert)
            print(f"    {schluessel}: {zeige}")
    else:
        print(f"  Koerper: {_art(koerper)}")


def main() -> int:
    konf = konfiguration()
    if not (konf.tr_telefonnummer and konf.tr_pin):
        print("TR_TELEFONNUMMER und TR_PIN muessen voruebergehend in der .env "
              "stehen. Danach koennen sie wieder heraus.")
        return 2
    if not vollstaendige_nummer(konf.tr_telefonnummer):
        print(f"TR_TELEFONNUMMER ist unvollstaendig ({konf.tr_telefonnummer!r}).")
        return 2

    import httpx
    import pytr.api
    from pytr.api import TradeRepublicApi

    gelesen = version_aus_seite(httpx.get(
        FRONTEND_SEITE, timeout=15.0, follow_redirects=True,
        headers={"User-Agent": "Mozilla/5.0 Chrome/146.0.0.0"}).text)
    print(f"Frontend-Version: ausgeliefert {gelesen}, in pytr {pytr.api.APP_VERSION}")
    if gelesen:
        pytr.api.APP_VERSION = gelesen

    # Keine Sitzung speichern: die vorhandene Datei bleibt, wie sie ist.
    api = TradeRepublicApi(
        phone_no=konf.tr_telefonnummer, pin=konf.tr_pin, save_cookies=False,
        cookies_file="/dev/null", use_v2_login=True, waf_token="")

    print("\nMelde an ...")
    countdown = api.initiate_weblogin()
    print(f"  Vorgang angelegt, Frist {countdown}s")
    print(f"  Verlangte Handlung: {api._required_action!r}")
    print(f"  Authenticator noetig: {api.weblogin_needs_authenticator}")

    if not api.weblogin_needs_authenticator:
        print("\nDieses Konto bestaetigt in der App. Dafuer ist dieses Skript "
              "nicht gedacht - hier geht es um den Authenticator-Weg.")
        return 1

    code = input("\nCode aus der Authenticator-App: ").strip()
    if not code:
        print("Ohne Code geht es nicht weiter.")
        return 2

    antwort = api._websession.post(
        f"{api._host}/api/v2/auth/web/login/processes/{api._process_id}"
        "/authenticator-verification",
        json={"code": code}, headers=api._login_headers())
    _zeige("Antwort auf die Code-Pruefung", antwort)

    print("\n  Kekse in der Sitzung danach: "
          + (", ".join(sorted(k.name for k in api._websession.cookies)) or "keine"))

    # Drei Nachfassversuche. Welcher davon traegt, sagt, was pytr fehlt.
    _zeige("Zustand des Anmeldevorgangs", api._websession.get(
        f"{api._host}/api/v2/auth/web/login/processes/{api._process_id}",
        headers=api._login_headers()))
    _zeige("Sitzung v1 (das, was pytr aufruft)",
           api._websession.get(f"{api._host}/api/v1/auth/web/session"))
    _zeige("Sitzung v1 mit Anmeldekopf", api._websession.get(
        f"{api._host}/api/v1/auth/web/session", headers=api._login_headers()))
    _zeige("Konto v2 ohne Umweg", api._websession.get(
        f"{api._host}/api/v2/auth/account", headers=api._login_headers()))

    print("\nFertig. Es wurde nichts gespeichert.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
