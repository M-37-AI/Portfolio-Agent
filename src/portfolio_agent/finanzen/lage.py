"""Die Finanzlage je Position - zusammengestellt fuer Dashboard und Werkzeug.

Eine Fassung fuer beide: das Dashboard und das MCP-Werkzeug rufen dieselben
Funktionen. Eine zweite koennte anders antworten, und dann gaebe es zwei
Wahrheiten.
"""

from __future__ import annotations

from datetime import date, timedelta
from decimal import Decimal
from typing import Any

from ..darstellung import quote
from ..datenbank import abfrage
from ..speicher import depotpositionen, firmennamen
from .perioden import reihen

SEC_HINWEIS_OHNE_KONTAKT = (
    "Abschlüsse von der SEC werden nicht abgerufen: SEC_KONTAKT ist nicht gesetzt. "
    "Die SEC verlangt eine Kontaktangabe im User-Agent, und eine Adresse wird "
    "nicht erfunden. Eintrag in ~/.config/portfolio-agent/.env, dann "
    "uv run skripte/abruf.py --nur-finanzen."
)


def _zahl(wert) -> str | None:
    return None if wert is None else str(wert)


def _kennzahlen_je_isin(isins: list[str]) -> dict[str, dict]:
    zeilen = abfrage(
        """
        select distinct on (isin) isin, stand, rechtsname, kgv, kbv, dividendenrendite,
               marktkapitalisierung, waehrung, beta, gewinn_je_aktie,
               gewinn_je_aktie_waehrung, mitarbeiter, gruendungsjahr, quelle
        from kennzahl where isin = any(%(isins)s)
        order by isin, stand desc
        """, {"isins": isins})
    return {z["isin"]: z for z in zeilen}


def _cik_je_firma(firmen_ids: list[str]) -> dict[str, dict]:
    return {z["firmen_id"]: z for z in abfrage(
        "select firmen_id, cik, sec_name, begruendung, kandidaten, versucht_am "
        "from firma_cik where firmen_id = any(%(ids)s)", {"ids": firmen_ids})}


def _abschlusswerte(cik: int) -> list[dict]:
    return abfrage(
        "select kennzahl, periode_art, periode_ende, periode_start, wert, konzept, "
        "taxonomie, einheit, rahmen, formular, eingereicht_am "
        "from abschlusswert where cik = %(cik)s order by periode_ende", {"cik": cik})


def _letzter_bericht(werte: list[dict]) -> dict | None:
    if not werte:
        return None
    juengster = max(werte, key=lambda w: (w["eingereicht_am"] or date.min, w["periode_ende"]))
    return {"formular": juengster["formular"], "periode_ende": juengster["periode_ende"].isoformat(),
            "eingereicht_am": juengster["eingereicht_am"].isoformat()
            if juengster["eingereicht_am"] else None}


def _sec_lage(firmen_id: str | None, ciks: dict[str, dict], sec_aktiv: bool) -> dict:
    """Ob und was die SEC zu dieser Firma hat - oder warum nicht."""
    eintrag = ciks.get(firmen_id or "")
    if eintrag and eintrag["cik"]:
        werte = _abschlusswerte(eintrag["cik"])
        return {"cik": eintrag["cik"], "sec_name": eintrag["sec_name"],
                "begruendung": eintrag["begruendung"], "werte": werte,
                "letzter_bericht": _letzter_bericht(werte),
                # Registriert, aber ohne Abschluss in XBRL: Volatus reicht bei
                # der SEC nur Mitteilungen ein, die Zahlen stehen in Kanada.
                "grund": None if werte else
                "bei der SEC registriert, aber kein Abschluss in XBRL eingereicht"}
    if eintrag:
        return {"cik": None, "sec_name": None, "begruendung": eintrag["begruendung"],
                "werte": [], "letzter_bericht": None,
                "grund": eintrag["begruendung"], "kandidaten": eintrag["kandidaten"] or []}
    return {"cik": None, "sec_name": None, "begruendung": None, "werte": [],
            "letzter_bericht": None,
            "grund": "noch nicht gesucht" if sec_aktiv else "SEC nicht abgefragt (SEC_KONTAKT fehlt)"}


def _kennzahlen_ausgabe(k: dict | None) -> dict | None:
    if k is None:
        return None
    return {
        "stand": k["stand"].isoformat(), "quelle": k["quelle"],
        "kgv": _zahl(k["kgv"]), "kbv": _zahl(k["kbv"]),
        "dividendenrendite": _zahl(k["dividendenrendite"]),
        "marktkapitalisierung": _zahl(k["marktkapitalisierung"]), "waehrung": k["waehrung"],
        "beta": _zahl(k["beta"]), "gewinn_je_aktie": _zahl(k["gewinn_je_aktie"]),
        "gewinn_je_aktie_waehrung": k["gewinn_je_aktie_waehrung"],
        "mitarbeiter": k["mitarbeiter"],
    }


def finanzlage(schnappschuss_id: int, sec_aktiv: bool) -> dict[str, Any]:
    """Die Uebersicht: je Einzelwert Kennzahlen, letztes Jahr und SEC-Stand."""
    positionen = [p for p in depotpositionen(schnappschuss_id) if p.art != "fonds"]
    gesamt = sum((p.wert_eur for p in depotpositionen(schnappschuss_id)), Decimal(0))
    namen = firmennamen()
    kennzahlen = _kennzahlen_je_isin([p.isin for p in positionen])
    ciks = _cik_je_firma([p.firmen_id for p in positionen if p.firmen_id])

    ausgabe = []
    for p in positionen:
        k = kennzahlen.get(p.isin)
        sec = _sec_lage(p.firmen_id, ciks, sec_aktiv)
        jahr = reihen(sec["werte"], "jahr", 1) if sec["werte"] else None
        letztes_jahr = None
        if jahr and jahr["spalten"]:
            letztes_jahr = {"beschriftung": jahr["spalten"][-1]["beschriftung"]}
            for zeile in jahr["zeilen"]:
                if zeile["schluessel"] in ("umsatz", "nettoergebnis", "nettomarge",
                                           "operativer_cashflow", "kasse"):
                    zelle = zeile["werte"][-1]
                    letztes_jahr[zeile["schluessel"]] = {
                        "wert": zelle["wert"], "waehrung": zeile["waehrung"]} if zelle else None
        ausgabe.append({
            "isin": p.isin, "firmen_id": p.firmen_id,
            "name": namen.get(p.firmen_id or "", p.rohtext_name),
            "rechtsname": k["rechtsname"] if k else None,
            "gewicht": quote(p.wert_eur / gesamt) if gesamt else None,
            "kennzahlen": _kennzahlen_ausgabe(k),
            "letztes_jahr": letztes_jahr,
            "sec": {sch: sec[sch] for sch in ("cik", "sec_name", "begruendung",
                                             "letzter_bericht", "grund")},
        })

    staende = [k["stand"] for k in kennzahlen.values()]
    return {
        "vorhanden": True,
        "stand": max(staende).isoformat() if staende else None,
        "sec_aktiv": sec_aktiv,
        "sec_hinweis": None if sec_aktiv else SEC_HINWEIS_OHNE_KONTAKT,
        "positionen": ausgabe,
    }


def _kursreihe(isin: str) -> dict[str, Any]:
    """Der Kurs, so weit der Broker zurueckreicht, und die Spanne der letzten 52 Wochen.

    Bereinigt um Splits, damit die Reihe keinen Sprung hat; die Spanne ist
    Minimum und Maximum, keine Bewertung.
    """
    zeilen = abfrage(
        "select datum, coalesce(bereinigt, schluss) as kurs, waehrung "
        "from kurshistorie where isin = %(isin)s order by datum", {"isin": isin})
    if not zeilen:
        return {"kurse": [], "waehrung": None, "spanne_52w": None}
    seit = zeilen[-1]["datum"] - timedelta(days=365)
    jahr = [Decimal(z["kurs"]) for z in zeilen if z["datum"] >= seit]
    return {
        "kurse": [{"datum": z["datum"].isoformat(), "kurs": str(z["kurs"])} for z in zeilen],
        "waehrung": zeilen[-1]["waehrung"],
        "spanne_52w": {"tief": str(min(jahr)), "hoch": str(max(jahr)),
                       "letzter": str(zeilen[-1]["kurs"]),
                       "stand": zeilen[-1]["datum"].isoformat()} if jahr else None,
    }


def finanzdetail(schnappschuss_id: int, isin: str, sec_aktiv: bool) -> dict[str, Any]:
    """Eine Position tief: Kennzahlen, Abschlussreihen in beiden Ansichten,
    Kursreihe, Dividenden, naechster Termin."""
    position = next((p for p in depotpositionen(schnappschuss_id)
                     if p.isin == isin and p.art != "fonds"), None)
    if position is None:
        return {"gefunden": False, "isin": isin}
    namen = firmennamen()
    k = _kennzahlen_je_isin([isin]).get(isin)
    sec = _sec_lage(position.firmen_id, _cik_je_firma(
        [position.firmen_id] if position.firmen_id else []), sec_aktiv)
    dividenden = abfrage(
        "select ex_datum, zahltag, betrag, waehrung from dividende where isin = %(isin)s "
        "order by ex_datum desc limit 12", {"isin": isin})
    termine = abfrage(
        "select art, zeitpunkt, titel from unternehmensereignis "
        "where isin = %(isin)s and zeitpunkt >= current_date order by zeitpunkt limit 3",
        {"isin": isin})
    return {
        "gefunden": True, "isin": isin, "firmen_id": position.firmen_id,
        "name": namen.get(position.firmen_id or "", position.rohtext_name),
        "rechtsname": k["rechtsname"] if k else None,
        "kennzahlen": _kennzahlen_ausgabe(k),
        "sec": {sch: sec[sch] for sch in ("cik", "sec_name", "begruendung",
                                         "letzter_bericht", "grund")},
        "reihen_quartal": reihen(sec["werte"], "quartal") if sec["werte"] else None,
        "reihen_jahr": reihen(sec["werte"], "jahr") if sec["werte"] else None,
        "kurs": _kursreihe(isin),
        "dividenden": [{"ex_datum": d["ex_datum"].isoformat(),
                        "zahltag": d["zahltag"].isoformat() if d["zahltag"] else None,
                        "betrag": str(d["betrag"]), "waehrung": d["waehrung"]}
                       for d in dividenden],
        "termine": [{"art": t["art"], "datum": t["zeitpunkt"].isoformat(), "titel": t["titel"]}
                    for t in termine],
    }
