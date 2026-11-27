"""Das Dashboard: eine lokale Seite auf dem Mac mini.

Bewusst nur auf 127.0.0.1. Das Depot einer einzelnen Person hinter einer
Anmeldung ins Netz zu haengen waere ein zweites Projekt - und ein Dienst, den
man weitergibt, ist genau das, was hier nicht entstehen soll.

Die Oberflaeche rechnet nichts selbst. Sie ruft dieselben Funktionen auf wie
die MCP-Werkzeuge; wo hier eine Zahl steht, steht sie auch dort. Eine zweite
Rechenschicht waere eine zweite Wahrheit.

Starlette und uvicorn bringt das MCP-SDK ohnehin mit - die Oberflaeche kostet
keine zusaetzliche Abhaengigkeit.
"""

from __future__ import annotations

import asyncio
import logging
import threading
from datetime import date, datetime, timezone
from decimal import Decimal
import re
from pathlib import Path

from starlette.applications import Starlette
from starlette.requests import Request
from starlette.responses import FileResponse, HTMLResponse, JSONResponse, RedirectResponse
from starlette.routing import Mount, Route
from starlette.staticfiles import StaticFiles

from ..befunde import (
    regelwerk,
    betriebsbefunde, depotbefunde, sortiere, steuerbefunde,
)
from ..darstellung import eur, quote
from ..datenbank import abfrage, eine_zeile, verbindung
from ..durchschau import rechne_abweichung, verdichte
from ..zeitreihe import auf_jahr, geldgewichtet, rechne_zeitreihe
from ..kennzahlen import (
    aktives_gewicht, rechne_beitraege, rechne_konzentration,
)
from ..durchschau.verdichtung import ACHSEN
from ..finanzen.lage import finanzdetail, finanzlage
from ..management.hinweise import als_json as hinweise_als_json
from ..management.hinweise import hinweise
from ..management.lage import managementlage
from ..management.risiko import als_json as risiko_als_json
from ..management.risiko import risikoprofil
from ..management.simulation import NeuePosition, Posten
from ..management.simulation import als_json as simulation_als_json
from ..management.simulation import simuliere
from ..konfiguration import konfiguration
from ..chat.route import chat, chat_anbieter
from .einrichtung_routen import ROUTEN as EINRICHTUNG_ROUTEN
from ..prognosen.falsifizierbarkeit import pruefe_falsifizierbarkeit
from ..speicher import (
    namenskandidaten,
    alle_buchungen, depotpositionen, firmennamen, klassifikationen,
    kurshistorie_je_isin, neuester_schnappschuss, wertentwicklungen,
    zielallokation, nachrichtenfeed, nachrichtenstand, nachrichtenzahl_je_firma,
)
from ..steuer.fifo import rechne_teilverkauf
from ..zuordnung.laender import deutscher_name
from ..zuordnung.suche import eindeutig as eindeutig_nach_name
from ..zuordnung.suche import finde as finde_nach_name
from ..steuer.lage import (
    ertraege_im_jahr, fifolage_zu, freibetrag_offen, lade_saetze, topfstand,
)
from ..steuer.saetze import Steuerparameterfehlt

protokoll = logging.getLogger(__name__)
SEITE = Path(__file__).parent / "seite.html"
#: CSS, JS und Fremdbibliotheken (D3) der Oberflaeche, ausgeliefert unter /static/.
STATISCH = Path(__file__).parent / "static"


def _letzter_fehler() -> dict | None:
    """Fehler nur, wenn der juengste Lauf eines Schritts fehlgeschlagen ist.

    Ein Fehler von gestern, der seither behoben ist, ist kein Befund - er waere
    ein Dauerhinweis auf eine Vergangenheit, die niemanden mehr betrifft.
    """
    return eine_zeile(
        """
        with juengste as (
            select distinct on (schritt) schritt, status, meldung
            from abruf_protokoll
            order by schritt, lauf_am desc
        )
        select schritt, meldung from juengste where status = 'fehler' limit 1
        """
    )


def _entwicklung_felder(e) -> dict:
    """Wertentwicklung als flache Felder, oder ausdruecklich nichts.

    Fehlt der Einstand, stehen die Felder auf null und der Grund daneben. Eine
    Null einzusetzen waere die Behauptung, die Position habe nichts gekostet.
    """
    if e is None:
        return {"einstand_eur": None, "buchgewinn_eur": None,
                "buchgewinn_quote": None, "dividenden_eur": None,
                "einstand_belastbar": False, "entwicklung_warnung": None}
    return {
        "einstand_eur": eur(e.einstand_eur) if e.einstand_eur is not None else None,
        "einstandskurs": (
            float(e.einstandskurs) if e.einstandskurs is not None else None
        ),
        "buchgewinn_eur": (
            eur(e.buchgewinn_eur) if e.buchgewinn_eur is not None else None
        ),
        "buchgewinn_quote": (
            quote(e.buchgewinn_quote) if e.buchgewinn_quote is not None else None
        ),
        "dividenden_eur": eur(e.dividenden_eur),
        "gesamt_eur": eur(e.gesamt_eur) if e.gesamt_eur is not None else None,
        "einstand_belastbar": e.einstand_belastbar,
        "entwicklung_warnung": e.warnungen[0] if e.warnungen else None,
    }


def _firmenentwicklung(klumpen, werte: dict) -> dict:
    """Wertentwicklung einer Firma ueber alle Quellen hinweg.

    Fuer den direkt gehaltenen Teil ist der Einstand die FIFO-Lage des Papiers.
    Fuer den Teil, der ueber einen Fonds hereinkommt, gibt es keinen Einstand
    auf Firmenebene - gekauft wurde der Fonds. Angesetzt wird deshalb der
    anteilige Einstand des Fonds: der Anteil der Firma am Fonds mal dessen
    Anschaffungskosten.

    Das heisst: der Fondsanteil erbt die Rendite des Fonds, nicht die der
    Firma. NVIDIA kann im Jahr 60 % gestiegen sein, waehrend der Fonds 20 %
    gemacht hat - die 20 % stehen hier, weil das der Ertrag auf das
    eingesetzte Geld ist. Wo Fondsanteile eingerechnet sind, sagt das Feld
    'fondsanteil' es, und die Anzeige schreibt es dazu.

    Quellen ohne belastbaren Einstand werden uebersprungen; wieviel des
    Firmengewichts danach noch abgedeckt ist, steht in 'abgedeckt'. Eine
    Teilsumme ohne diese Angabe waere ein Ausschnitt, der wie ein Ganzes
    aussieht.
    """
    einstand = Decimal(0)
    wert_gedeckt = Decimal(0)
    wert_gesamt = klumpen.wert_eur
    dividenden = Decimal(0)
    aus_fonds = Decimal(0)
    gruende: list[str] = []

    for beitrag in klumpen.beitraege:
        quelle = werte.get(beitrag.quelle_isin)
        if quelle is None or quelle.einstand_eur is None:
            if quelle is not None and quelle.warnungen:
                gruende.append(f"{beitrag.quelle_name}: {quelle.warnungen[0]}")
            continue

        if beitrag.zuordnungsart == "direktbestand":
            einstand += quelle.einstand_eur
            dividenden += quelle.dividenden_eur
        else:
            # Anteiliger Einstand des Fonds. Der Anteil ist das Gewicht der
            # Firma im Fonds zum Stichtag - er war frueher ein anderer, und
            # genau deshalb ist das eine Naeherung und keine Abrechnung.
            anteil = beitrag.gewicht_in_quelle or Decimal(0)
            einstand += quelle.einstand_eur * anteil
            aus_fonds += beitrag.wert_eur
        wert_gedeckt += beitrag.wert_eur

    if not einstand:
        return {
            "belastbar": False,
            "grund": gruende[0] if gruende
            else "Zu keiner Quelle dieser Firma ist ein Einstand erfasst.",
            "fondsanteil": None,
        }

    abgedeckt = wert_gedeckt / wert_gesamt if wert_gesamt else Decimal(0)
    if abgedeckt < MINDESTABDECKUNG:
        return {
            "belastbar": False,
            "grund": (
                f"Nur {abgedeckt:.1%} des Gewichts dieser Firma haben einen "
                f"Einstand (Schwelle {MINDESTABDECKUNG:.0%}). Eine Rendite "
                "darauf sähe aus wie eine Aussage über die ganze Position."
                + (f" {gruende[0]}" if gruende else "")
            ),
            "fondsanteil": None,
        }

    return {
        "belastbar": True,
        "einstand_eur": eur(einstand),
        "wert_eur": eur(wert_gedeckt),
        "buchgewinn_eur": eur(wert_gedeckt - einstand),
        "buchgewinn_quote": quote((wert_gedeckt - einstand) / einstand),
        "dividenden_eur": eur(dividenden),
        #: Anteil des Firmengewichts, der ueber Fonds hereinkommt und deshalb
        #: die Rendite des Fonds traegt, nicht die der Firma.
        "fondsanteil": quote(aus_fonds / wert_gedeckt) if wert_gedeckt else None,
        #: Anteil des Firmengewichts mit belastbarem Einstand.
        "abgedeckt": quote(abgedeckt),
        "unvollstaendig": gruende[:2],
    }


def _durchschau(stichtag: str | None = None):
    """Laedt und rechnet - ueber denselben Weg wie das MCP-Werkzeug."""
    from ..server.werkzeuge.durchschau import lade_und_rechne

    return lade_und_rechne(stichtag)


# --- Endpunkte -------------------------------------------------------------

# Seite und statische Dateien: der Browser darf sie behalten, muss aber vor
# jeder Nutzung nachfragen (ETag). Sonst zeigt er nach einer Aenderung alte Skripte.
NACHFRAGEN = {"Cache-Control": "no-cache"}


class StatischNachfragen(StaticFiles):
    async def get_response(self, path, scope):
        antwort = await super().get_response(path, scope)
        antwort.headers.update(NACHFRAGEN)
        return antwort


def _stand_statisch() -> str:
    """Jüngste Änderungszeit der statischen Dateien als Versionsmarke."""
    ordner = Path(__file__).parent / "static"
    return str(int(max((d.stat().st_mtime for d in ordner.rglob("*") if d.is_file()), default=0)))


EINRICHTUNG = Path(__file__).parent / "einrichtung.html"


def _mit_versionen(pfad: Path) -> str:
    # Versionsmarke an /static/-Verweise, damit kein Browser alte CSS/JS aus dem Zwischenspeicher nimmt.
    v = _stand_statisch()
    return re.sub(r'((?:src|href)="/static/[^"?]+)"', rf'\1?v={v}"', pfad.read_text(encoding="utf-8"))


def _erststart() -> bool:
    try:
        from ..einrichtung import erststart
        return erststart()
    except Exception:  # noqa: BLE001 - im Zweifel das Dashboard zeigen
        return False


async def seite(anfrage: Request) -> HTMLResponse:
    if await asyncio.to_thread(_erststart):
        return RedirectResponse("/einrichtung", status_code=307)
    return HTMLResponse(_mit_versionen(SEITE), headers=NACHFRAGEN)


async def einrichtung_seite(anfrage: Request) -> HTMLResponse:
    return HTMLResponse(_mit_versionen(EINRICHTUNG), headers=NACHFRAGEN)


#: Der angestossene Abruf laeuft in einem Nebenfaden und dauert Minuten. Hier
#: steht, was aus ihm geworden ist - die Seite fragt nach, statt zu warten.
#: Ein Woerterbuch und ein Schloss genuegen: die Seite haengt an 127.0.0.1 und
#: hat genau einen Benutzer. Ein zweiter Lauf wird abgelehnt, nicht gereiht.
_abruf = {"laeuft": False, "begonnen": None, "beendet": None,
          "ergebnis": None, "fehler": None}
_abruf_schloss = threading.Lock()


def _abruf_ausfuehren() -> None:
    """Der volle Lauf, wie ihn auch der taegliche Dienst macht.

    Dieselbe Funktion, dieselben Schritte, dieselbe Reihenfolge. Ein zweiter
    Ablauf neben dem des Dienstes waere ein zweites Ergebnis, und der
    Unterschied faellt erst auf, wenn die Zahlen auseinandergehen.
    """
    from ..abruf.tageslauf import buchungen_ab, voller_lauf
    from ..abruf.wahl import depotquelle, ist_csv
    from ..konfiguration import konfiguration

    konf = konfiguration()
    tag = date.today()
    try:
        quelle = depotquelle(konf, tag)
        # Eine CSV traegt ihre Buchungen ganz; ein Fenster gibt es dort nicht.
        vollzug = voller_lauf(konf, quelle, stichtag=tag,
                              transaktionen_seit=None if ist_csv(konf) else buchungen_ab(None, tag))
        _abruf["ergebnis"] = vollzug.als_json()
        _abruf["fehler"] = None
    except Exception as fehler:  # noqa: BLE001 - jede Ursache gehoert auf die Seite
        protokoll.exception("Abruf ueber die Oberflaeche fehlgeschlagen")
        _abruf["ergebnis"] = None
        _abruf["fehler"] = str(fehler).strip().splitlines()[0]
    finally:
        _abruf["beendet"] = datetime.now(timezone.utc).isoformat()
        with _abruf_schloss:
            _abruf["laeuft"] = False


def _abrufstand() -> dict:
    return {
        "laeuft": _abruf["laeuft"],
        "begonnen": _abruf["begonnen"],
        "beendet": _abruf["beendet"],
        "ergebnis": _abruf["ergebnis"],
        "fehler": _abruf["fehler"],
    }


async def abruf_starten(anfrage: Request) -> JSONResponse:
    """Stoesst den vollen Abruf an und kehrt sofort zurueck.

    Der Lauf dauert Minuten; eine Antwort, die so lange auf sich warten laesst,
    sieht aus wie ein Fehler. Deshalb startet er im Nebenfaden, und die Seite
    fragt den Stand ab.
    """
    with _abruf_schloss:
        if _abruf["laeuft"]:
            return JSONResponse({"gestartet": False, **_abrufstand()}, status_code=409)
        _abruf["laeuft"] = True
        _abruf["begonnen"] = datetime.now(timezone.utc).isoformat()
        _abruf["beendet"] = None
        _abruf["ergebnis"] = None
        _abruf["fehler"] = None
    threading.Thread(target=_abruf_ausfuehren, daemon=True,
                     name="abruf-von-hand").start()
    return JSONResponse({"gestartet": True, **_abrufstand()})


async def abrufstand(anfrage: Request) -> JSONResponse:
    return JSONResponse(_abrufstand())


async def veraenderung(anfrage: Request) -> JSONResponse:
    """Was sich seit dem vorletzten Stand geaendert hat.

    Die Frage, auf die es bisher keine Antwort gab. Ein Depotwert von heute ist
    eine Zahl; derselbe neben dem von gestern ist eine Auskunft.

    Verglichen werden die beiden juengsten Schnappschuesse. Gibt es nur einen,
    gibt es keinen Vergleich - und das steht dann da, statt einer Null.
    """
    from ..veraenderung import Stand, als_json as wandel_als_json, vergleiche

    staende = abfrage(
        "select schnappschuss_id, stichtag from schnappschuss "
        "order by stichtag desc, schnappschuss_id desc limit 2"
    )
    if len(staende) < 2:
        return JSONResponse({
            "vorhanden": False,
            "hinweis": "Es gibt erst einen Stand. Ein Vergleich braucht zwei; "
                       "der naechste Abruf liefert den zweiten.",
        })

    def bestand(schnappschuss_id: int) -> list[Stand]:
        return [
            Stand(isin=z["isin"], name=z["name"] or z["isin"],
                  stueck=z["stueck"], kurs=z["kurs"], wert_eur=z["wert_eur"])
            for z in abfrage(
                "select b.isin, coalesce(w.name, b.rohtext_name) as name, "
                "       b.stueck, b.kurs, b.wert_eur "
                "from bestand b left join wertpapier w on w.isin = b.isin "
                "where b.schnappschuss_id = %s",
                (schnappschuss_id,),
            )
        ]

    jung, alt_stand = staende[0], staende[1]
    antwort = wandel_als_json(
        vergleiche(bestand(alt_stand["schnappschuss_id"]),
                   bestand(jung["schnappschuss_id"]))
    )
    antwort["vorhanden"] = True
    antwort["von"] = alt_stand["stichtag"].isoformat()
    antwort["bis"] = jung["stichtag"].isoformat()
    return JSONResponse(antwort)


async def uebersicht(anfrage: Request) -> JSONResponse:
    schnappschuss, ergebnis, fehlend = _durchschau()
    if fehlend:
        return JSONResponse({"vorhanden": False, **fehlend})

    # Buchgewinn nur ueber die Positionen mit belastbarem Einstand. Wieviel
    # des Depots das abdeckt, steht daneben - sonst waere die Summe eine
    # Aussage ueber ein Depot, das es so nicht gibt.
    werte = wertentwicklungen(schnappschuss["schnappschuss_id"])
    mit_einstand = [w for w in werte.values() if w.einstand_eur is not None]
    gewinn = sum((w.buchgewinn_eur for w in mit_einstand), Decimal(0))
    einstand = sum((w.einstand_eur for w in mit_einstand), Decimal(0))
    gedeckt = sum((w.wert_eur for w in mit_einstand), Decimal(0))

    letzter = eine_zeile(
        "select lauf_am, schritt, status, meldung from abruf_protokoll "
        "order by lauf_am desc limit 1"
    )
    fehler = _letzter_fehler()

    return JSONResponse({
        "vorhanden": True,
        "stichtag": ergebnis.stichtag.isoformat(),
        "quelle": schnappschuss["quelle"],
        "erzeugt_am": schnappschuss["erzeugt_am"].isoformat(),
        "gesamtwert_eur": eur(ergebnis.gesamtwert_eur),
        "aufloesungsquote": quote(ergebnis.aufloesungsquote),
        "aufgeloest_eur": eur(ergebnis.aufgeloest_eur),
        "nicht_aufgeloest_eur": eur(ergebnis.nicht_aufgeloest_eur),
        "probe_geht_auf": ergebnis.geht_auf,
        "firmen": len(ergebnis.klumpen),
        "buchgewinn": {
            "eur": eur(gewinn),
            "quote": quote(gewinn / einstand) if einstand else None,
            "einstand_eur": eur(einstand),
            "positionen": len(mit_einstand),
            "positionen_gesamt": len(werte),
            "abgedeckter_anteil": (
                quote(gedeckt / ergebnis.gesamtwert_eur)
                if ergebnis.gesamtwert_eur else None
            ),
        },
        "letzter_lauf": {
            "am": letzter["lauf_am"].isoformat(),
            "schritt": letzter["schritt"],
            "status": letzter["status"],
        } if letzter else None,
        "letzter_fehler": fehler["meldung"] if fehler else None,
    })


async def positionen(anfrage: Request) -> JSONResponse:
    schnappschuss = neuester_schnappschuss()
    if schnappschuss is None:
        return JSONResponse({"positionen": []})

    zeilen = abfrage(
        """
        select b.isin, b.rohtext_name, b.stueck, b.kurs, b.waehrung, b.wert_eur,
               w.name, w.art, w.replikationsart, w.index_name, w.emittent,
               w.bestandsquelle, w.teilfreistellung_art, k.ter
        from bestand b
        left join wertpapier w on w.isin = b.isin
        left join fondskosten k on k.isin = b.isin
        where b.schnappschuss_id = %(id)s
        order by b.wert_eur desc
        """,
        {"id": schnappschuss["schnappschuss_id"]},
    )
    gesamt = sum((z["wert_eur"] for z in zeilen), Decimal(0))
    entwicklung = wertentwicklungen(schnappschuss["schnappschuss_id"])

    return JSONResponse({
        "gesamtwert_eur": eur(gesamt),
        "positionen": [{
            **_entwicklung_felder(entwicklung.get(z["isin"])),
            "isin": z["isin"],
            "name": z["name"] or z["rohtext_name"],
            "stueck": float(z["stueck"]),
            "kurs": float(z["kurs"]) if z["kurs"] is not None else None,
            "waehrung": z["waehrung"],
            "wert_eur": eur(z["wert_eur"]),
            "gewicht": quote(z["wert_eur"] / gesamt) if gesamt else None,
            "art": z["art"] or "unbekannt",
            "replikationsart": z["replikationsart"],
            "index_name": z["index_name"],
            "emittent": z["emittent"],
            "durchschaubar": bool(z["bestandsquelle"]) or z["art"] != "fonds",
            "teilfreistellung_art": z["teilfreistellung_art"],
            "ter": quote(z["ter"]) if z["ter"] is not None else None,
        } for z in zeilen],
    })


# Die Stufen der Zuordnung, von der verlaesslichsten zur unsichersten. Die
# Reihenfolge ist die Aussage: eine ISIN hat der Emittent mitgeliefert, ein
# exakter Name ist ein Treffer, ein gekuerzter hat Tokens weggeworfen, ein
# unscharfer hat geraten.
_STUFEN = [
    ("direktbestand", "Direktbestand über ISIN", True,
     "Der Broker nennt die ISIN; es ist nichts zu vergleichen."),
    ("isin", "Fondszeile über ISIN", True,
     "Der Emittent liefert die ISIN in der Bestandsdatei mit."),
    ("name_exakt", "Exakter Name", True,
     "Stammform stimmt nach Abzug von Rechtsform und Gattungszusatz überein."),
    ("name_gekuerzt", "Von hinten gekürzt", True,
     "Tokens am Ende fielen weg, bis der Rest eindeutig war."),
    ("name_unscharf", "Unscharfer Namensvergleich", False,
     "Geraten - als unsicher markiert und nicht stillschweigend übernommen."),
]

# Was nicht auf der Leiter steht: korrekt als Nicht-Firma erkannt, gar nicht
# zugeordnet, oder erst gar nicht durchschaubar.
_ABSEITS = {
    "keine_firma": ("Keine Firma", "neutral",
                    "Kasse, Derivate, Sicherheiten - richtig erkannt und "
                    "bewusst nicht auf Firmen verteilt."),
    "unbekannt": ("Nicht zugeordnet", "offen",
                  "Bestandszeilen, zu denen keine Firma im Index steht."),
    "nicht_durchschaubar": ("Nicht durchschaubar", "offen",
                            "Swapbasierte Fonds, fehlende Bestandsdateien und "
                            "der nicht ausgewiesene Teil der Fondsbestände."),
}

# Unterhalb dieser Abdeckung wird keine Rendite mehr ausgewiesen. Eine Zahl,
# die sich auf ein halbes Prozent des Gewichts stuetzt, sieht aus wie eine
# Aussage ueber die Position und ist keine - Rocket Lab stand mit +50 % da,
# weil der Direktbestand keinen Einstand hatte und nur der Fondssplitter uebrig
# blieb. Die Grenze ist eine Konvention und steht deshalb in der Begruendung.
MINDESTABDECKUNG = Decimal("0.5")

_REST_AUF_STUFE = {
    "kasse": "keine_firma", "derivat": "keine_firma",
    "sicherheit": "keine_firma", "sonstiges": "keine_firma",
    "unbekannte_firma": "unbekannt",
    "swapbasiert": "nicht_durchschaubar", "bestand_fehlt": "nicht_durchschaubar",
    "fondsrest": "nicht_durchschaubar", "ueberdeckung": "nicht_durchschaubar",
}


async def zeitachse(anfrage: Request) -> JSONResponse:
    """Depotwert und Rendite im Verlauf.

    Das Raster sind die Stichtage der Kurshistorie - der Broker liefert
    Wochenschlusskurse. Ein feineres Raster waere erfunden.
    """
    buchungen = alle_buchungen()
    kurse = kurshistorie_je_isin()
    if not buchungen or not kurse:
        return JSONResponse({
            "vorhanden": False,
            "hinweis": (
                "Für die Zeitachse fehlen Buchungen oder Kursreihen. Die "
                "Historie holt der tägliche Abruf; ohne sie gibt es nur den "
                "Schnappschuss von heute."
            ),
        })

    # Nur Stichtage ab der ersten Buchung: davor gab es kein Depot, und eine
    # Nulllinie ueber Jahre sagt nichts.
    erste = min(b.datum for b in buchungen)
    stichtage = sorted({d for reihe in kurse.values() for d, _ in reihe if d >= erste})
    reihe = rechne_zeitreihe(buchungen, kurse, stichtage)
    if len(reihe.punkte) < 2:
        return JSONResponse({"vorhanden": False,
                             "hinweis": "Zu wenige Stichtage für einen Verlauf."})

    letzter = reihe.punkte[-1]
    # Auch die geldgewichtete Rendite nur ueber den messbaren Zeitraum: mit
    # Zahlungen aus der Zeit vor der Kursreihe waere ihr Anfangswert unbekannt.
    ab = reihe.gemessen_ab
    fluesse = [(p.datum, p.fluss) for p in reihe.punkte
               if p.fluss and (ab is None or p.datum >= ab)]
    startwert = next((p.wert for p in reihe.punkte if p.datum == ab), Decimal(0))
    if startwert:
        fluesse.insert(0, (ab, startwert))
    mwr = geldgewichtet(fluesse, letzter.wert, letzter.datum)
    tage = (letzter.datum - ab).days if ab else 0
    rueckgang = reihe.groesster_rueckgang

    return JSONResponse({
        "vorhanden": True,
        "von": reihe.punkte[0].datum.isoformat(),
        "bis": letzter.datum.isoformat(),
        "tage": tage,
        "gemessen_ab": ab.isoformat() if ab else None,
        "punkte": [{
            "datum": p.datum.isoformat(),
            "wert": eur(p.wert),
            "index": float(round(p.index * 100, 4)),
            "fluss": eur(p.fluss) if p.fluss else None,
            "vollstaendig": p.vollstaendig,
        } for p in reihe.punkte],
        "zeitgewichtet": quote(reihe.zeitgewichtet),
        "zeitgewichtet_jaehrlich": quote(auf_jahr(reihe.zeitgewichtet, tage)),
        "geldgewichtet_jaehrlich": quote(mwr),
        "groesster_rueckgang": {
            "quote": quote(rueckgang[0]),
            "von": rueckgang[1].isoformat(),
            "bis": rueckgang[2].isoformat(),
        } if rueckgang else None,
        "endwert_eur": eur(letzter.wert),
        "warnungen": reihe.warnungen,
        "hinweis": (
            "Zeitgewichtet misst die Entwicklung des Depots unabhängig von den "
            "Zuflüssen - wie gut war die Auswahl. Geldgewichtet gewichtet jede "
            "Periode mit dem Kapital, das darin steckte - was ist angekommen. "
            "Gemessen wird das Wertpapierdepot ohne Verrechnungskonto; ein Kauf "
            "gilt als Zufluss, ein Verkauf als Abfluss."
        ),
    })


async def kennzahlen(anfrage: Request) -> JSONResponse:
    """Konzentration und Ergebnisbeitrag - die zwei Fragen vor der Rendite.

    Die Konzentration wird zweimal gerechnet: auf Positionsebene und nach der
    Durchschau. Der Unterschied ist die eigentliche Auskunft - ein Depot aus
    vier ETFs sieht auf Positionsebene konzentriert aus und ist es nicht,
    eines aus vier Einzelaktien sieht genauso aus und ist es sehr wohl.
    """
    schnappschuss, ergebnis, fehlend = _durchschau()
    if fehlend:
        return JSONResponse({"vorhanden": False, **fehlend})

    gesamt = ergebnis.gesamtwert_eur
    positionen = depotpositionen(schnappschuss["schnappschuss_id"])

    auf_position = rechne_konzentration(
        [p.wert_eur / gesamt for p in positionen] if gesamt else []
    )
    nach_durchschau = rechne_konzentration(
        [k.wert_eur / gesamt for k in ergebnis.klumpen] if gesamt else []
    )

    # Beitraege auf Positionsebene: dort ist der Einstand definiert. Auf
    # Firmenebene waere er fuer Fondsanteile nur anteilig geschaetzt.
    werte = wertentwicklungen(schnappschuss["schnappschuss_id"])
    namen = {p.isin: p.rohtext_name for p in positionen}
    posten = [
        (isin, namen.get(isin, isin), w.einstand_eur, w.buchgewinn_eur)
        for isin, w in werte.items()
        if w.einstand_eur is not None and w.buchgewinn_eur is not None
    ]
    gedeckt = sum(
        (w.wert_eur for w in werte.values() if w.einstand_eur is not None),
        Decimal(0),
    )
    ergebnisbeitraege = rechne_beitraege(posten, gesamt, gedeckt)

    # Aktives Gewicht gegen die von Hand gepflegte Sollstruktur.
    aktiv = {}
    for achse in ("sektor", "land"):
        soll = zielallokation(achse, ergebnis.stichtag)
        if not soll:
            continue
        verdichtung = verdichte(ergebnis, achse, klassifikationen())
        ist = {g.schluessel: g.gewicht for g in verdichtung.gruppen}
        wert = aktives_gewicht(ist, soll)
        if wert is not None:
            aktiv[achse] = quote(wert)

    def als_dict(k):
        return None if k is None else {
            "anzahl": k.anzahl,
            "groesste": quote(k.groesste),
            "top_fuenf": quote(k.top_fuenf),
            "top_zehn": quote(k.top_zehn),
            "effektive_anzahl": float(round(k.effektive_anzahl, 1)),
        }

    return JSONResponse({
        "vorhanden": True,
        "konzentration": {
            "auf_positionsebene": als_dict(auf_position),
            "nach_durchschau": als_dict(nach_durchschau),
        },
        "aktives_gewicht": aktiv,
        "beitraege": {
            "rendite_gesamt": quote(ergebnisbeitraege.rendite_gesamt),
            "einstand_gesamt_eur": eur(ergebnisbeitraege.einstand_gesamt),
            "gewinn_gesamt_eur": eur(ergebnisbeitraege.gewinn_gesamt),
            "abgedeckt": quote(ergebnisbeitraege.abgedeckt)
            if ergebnisbeitraege.abgedeckt is not None else None,
            "probe_geht_auf": ergebnisbeitraege.probe_geht_auf,
            "warnungen": ergebnisbeitraege.warnungen,
            "posten": [{
                "isin": b.schluessel,
                "name": b.name,
                "einstand_eur": eur(b.einstand_eur),
                "gewinn_eur": eur(b.gewinn_eur),
                "beitrag": quote(b.beitrag),
                "rendite": quote(b.rendite),
            } for b in ergebnisbeitraege.beitraege],
        },
    })


async def position_detail(anfrage: Request) -> JSONResponse:
    """Nachrichten und Termine zu einem Einzelwert, Bestandteile zu einem Fonds.

    Ruft dieselben Funktionen auf wie das MCP-Werkzeug - eine zweite Fassung
    koennte anders antworten, und dann gaebe es zwei Wahrheiten.
    """
    from ..server.werkzeuge.position import (
        _fondsbestandteile, _nachrichten, _unternehmen,
    )

    isin = anfrage.path_params["isin"].strip().upper()
    wertpapier = eine_zeile(
        "select isin, name, art, replikationsart, index_name, emittent "
        "from wertpapier where isin = %(isin)s",
        {"isin": isin},
    )
    if wertpapier is None:
        return JSONResponse({"gefunden": False, "isin": isin})

    antwort = {
        "gefunden": True, "isin": isin, "name": wertpapier["name"],
        "art": wertpapier["art"],
        "nachrichten": _nachrichten(isin, 12),
    }
    if wertpapier["art"] == "fonds":
        antwort |= _fondsbestandteile(isin, wertpapier, 40)
    else:
        antwort |= _unternehmen(isin)
    return JSONResponse(antwort)


# Mehr Zeilen liest niemand am Stueck; wer eine Firma sucht, grenzt ein.
HOECHSTZAHL_MELDUNGEN = 300

NACHRICHTEN_HINWEIS = (
    "Schlagzeilen sind zugeordnet, nicht gelesen: eine Meldung steht unter einer "
    "Firma, weil ihre Schlagzeile die Firma nennt. Nur Einzelwerte - zu einem "
    "Fonds gibt es keine Nachrichten, nur zu dem, was drinsteckt."
)


async def nachrichten(anfrage: Request) -> JSONResponse:
    """Der Newsfeed: Meldungen zu den Einzelwerten, juengste zuerst.

    Dieselbe Abfrage wie das MCP-Werkzeug. Dazu je Firma ihr Gewicht und die
    Zahl ihrer Meldungen im Fenster, damit die Auswahl auf der Seite sagt, was
    sie bringt, bevor man klickt.
    """
    schnappschuss = neuester_schnappschuss()
    if schnappschuss is None:
        return JSONResponse({"vorhanden": False, "hinweis": "Noch kein Schnappschuss."})
    try:
        tage = max(1, min(90, int(anfrage.query_params.get("tage", 14))))
    except ValueError:
        tage = 14
    firma = anfrage.query_params.get("firma") or None
    kennung = schnappschuss["schnappschuss_id"]

    meldungen = nachrichtenfeed(kennung, tage, firma, HOECHSTZAHL_MELDUNGEN)
    je_firma = nachrichtenzahl_je_firma(kennung, tage)

    positionen = depotpositionen(kennung)
    gesamt = sum((p.wert_eur for p in positionen), Decimal(0))
    namen = firmennamen()
    firmen = [
        {
            "firmen_id": p.firmen_id, "isin": p.isin,
            "name": namen.get(p.firmen_id or "", p.rohtext_name),
            "gewicht": quote(p.wert_eur / gesamt) if gesamt else None,
            "anzahl": je_firma.get(p.firmen_id, 0),
        }
        for p in positionen if p.art != "fonds"
    ]
    return JSONResponse({
        "vorhanden": True, "tage": tage, "firma": firma,
        "stand": nachrichtenstand(),
        "firmen": firmen, "meldungen": meldungen,
        "hoechstzahl": HOECHSTZAHL_MELDUNGEN,
        "hinweis": NACHRICHTEN_HINWEIS,
    })


async def nachrichten_abrufen(anfrage: Request) -> JSONResponse:
    """Google News auf Knopfdruck - der eine Abruf, den das Dashboard selbst macht.

    Er braucht keinen Schluessel und keine Sitzung beim Broker; deshalb darf
    ihn die Seite anstossen, waehrend der Brokerabruf dem taeglichen Lauf
    vorbehalten bleibt. Laeuft in einem Nebenfaden: ein Dutzend Anfragen mit
    Pausen dauern Sekunden, und solange soll die Seite nicht stehen.
    """
    from ..abruf.lauf import Laufergebnis, hole_nachrichten
    from ..nachrichten.google_news import GoogleNewsQuelle

    quelle = GoogleNewsQuelle()
    ergebnis = Laufergebnis(stichtag=date.today())
    neu = await asyncio.to_thread(hole_nachrichten, [quelle], ergebnis)
    return JSONResponse({
        "neu": neu, "gesamt": ergebnis.nachrichten,
        "warnungen": ergebnis.warnungen, "stand": nachrichtenstand(),
    })


async def finanzen(anfrage: Request) -> JSONResponse:
    """Finanzdaten je Einzelwert - dieselbe Zusammenstellung wie das Werkzeug."""
    schnappschuss = neuester_schnappschuss()
    if schnappschuss is None:
        return JSONResponse({"vorhanden": False, "hinweis": "Noch kein Schnappschuss."})
    return JSONResponse(finanzlage(schnappschuss["schnappschuss_id"],
                                   konfiguration().sec_kontakt is not None))


async def finanzen_detail(anfrage: Request) -> JSONResponse:
    schnappschuss = neuester_schnappschuss()
    if schnappschuss is None:
        return JSONResponse({"gefunden": False})
    return JSONResponse(finanzdetail(
        schnappschuss["schnappschuss_id"], anfrage.path_params["isin"].strip().upper(),
        konfiguration().sec_kontakt is not None))


async def finanzen_abrufen(anfrage: Request) -> JSONResponse:
    """Abschluesse von der SEC auf Knopfdruck - nur mit Kontakt.

    Der Knopf ist kein Weg um die Entscheidung herum: ohne SEC_KONTAKT sagt
    er, warum nichts passiert, und tut nichts.
    """
    from ..abruf.lauf import Laufergebnis, hole_abschluesse
    from ..finanzen.edgar import EdgarQuelle
    from ..finanzen.lage import SEC_HINWEIS_OHNE_KONTAKT

    kontakt = konfiguration().sec_kontakt
    if not kontakt:
        return JSONResponse({"fehler": SEC_HINWEIS_OHNE_KONTAKT}, status_code=409)
    quelle = EdgarQuelle(kontakt)
    ergebnis = Laufergebnis(stichtag=date.today())
    neu = await asyncio.to_thread(hole_abschluesse, quelle, ergebnis)
    return JSONResponse({"neu": neu, "werte": ergebnis.abschluesse,
                         "ciks_gefunden": ergebnis.ciks_gefunden,
                         "warnungen": ergebnis.warnungen})


async def zuordnung(anfrage: Request) -> JSONResponse:
    """Wie jeder Euro im Depot zu seiner Firma gekommen ist.

    Die Zahlen stammen aus derselben Rechnung wie die Durchschau - deshalb
    summieren sich die Stufen zwingend auf den Depotwert und nicht bloss
    ungefaehr. Eine getrennte Auszaehlung koennte auseinanderlaufen, und dann
    haette man zwei Wahrheiten.
    """
    _, ergebnis, fehlend = _durchschau()
    if fehlend:
        return JSONResponse({"vorhanden": False, **fehlend})

    gesamt = ergebnis.gesamtwert_eur
    werte: dict[str, Decimal] = {}
    zeilen: dict[str, int] = {}

    for klumpen in ergebnis.klumpen:
        for beitrag in klumpen.beitraege:
            werte[beitrag.zuordnungsart] = (
                werte.get(beitrag.zuordnungsart, Decimal(0)) + beitrag.wert_eur
            )
            zeilen[beitrag.zuordnungsart] = zeilen.get(beitrag.zuordnungsart, 0) + 1

    for posten in ergebnis.rest:
        stufe = _REST_AUF_STUFE.get(posten.grund.value, "nicht_durchschaubar")
        werte[stufe] = werte.get(stufe, Decimal(0)) + posten.wert_eur
        zeilen[stufe] = zeilen.get(stufe, 0) + 1

    ausgabe = []
    for schluessel, name, sicher, erklaerung in _STUFEN:
        wert = werte.pop(schluessel, Decimal(0))
        ausgabe.append({
            "schluessel": schluessel, "name": name, "art": "leiter",
            "sicher": sicher, "erklaerung": erklaerung,
            "wert_eur": eur(wert), "gewicht": quote(wert / gesamt) if gesamt else 0,
            "zeilen": zeilen.get(schluessel, 0),
        })
    for schluessel, (name, art, erklaerung) in _ABSEITS.items():
        wert = werte.pop(schluessel, Decimal(0))
        ausgabe.append({
            "schluessel": schluessel, "name": name, "art": art,
            "sicher": None, "erklaerung": erklaerung,
            "wert_eur": eur(wert), "gewicht": quote(wert / gesamt) if gesamt else 0,
            "zeilen": zeilen.get(schluessel, 0),
        })

    # Was uebrig bleibt, ist eine Zuordnungsart, die dieses Modul noch nicht
    # kennt. Sie wird gezeigt statt verschluckt - sonst summierte die Anzeige
    # nicht mehr auf den Depotwert, und niemand saehe warum.
    for schluessel, wert in werte.items():
        ausgabe.append({
            "schluessel": schluessel, "name": f"unbekannte Art: {schluessel}",
            "art": "offen", "sicher": None,
            "erklaerung": "Diese Zuordnungsart kennt die Anzeige noch nicht.",
            "wert_eur": eur(wert), "gewicht": quote(wert / gesamt) if gesamt else 0,
            "zeilen": zeilen.get(schluessel, 0),
        })

    summe = sum(Decimal(str(z["gewicht"])) for z in ausgabe)
    unsicher = sum(
        Decimal(str(z["gewicht"])) for z in ausgabe if z["sicher"] is False
    )
    return JSONResponse({
        "vorhanden": True,
        "gesamtwert_eur": eur(gesamt),
        "stufen": ausgabe,
        "summe_gewicht": quote(summe),
        "unsicher_gewicht": quote(unsicher),
        "geht_auf": ergebnis.geht_auf,
    })


async def durchschau(anfrage: Request) -> JSONResponse:
    achse = anfrage.query_params.get("achse", "firma")
    if achse not in ACHSEN:
        return JSONResponse({"fehler": f"Achse {achse!r} unbekannt"}, status_code=400)

    schnappschuss, ergebnis, fehlend = _durchschau()
    if fehlend:
        return JSONResponse({"vorhanden": False, **fehlend})

    merkmale = klassifikationen()
    verdichtung = verdichte(ergebnis, achse, merkmale)

    # Auf der Firmenachse traegt jede Gruppe genau einen Klumpen - dann laesst
    # sich sagen, aus welchen Fonds sein Gewicht stammt. Auf den uebrigen
    # Achsen buendelt eine Gruppe viele Firmen; eine Quellenliste waere dort
    # eine Aufzaehlung aller Fonds und saehe fuer jede Zeile gleich aus.
    quellen: dict[str, list[dict]] = {}
    entwicklung_je_firma: dict[str, dict] = {}
    # Der Sektor je Firma, wie die Quelle ihn nennt. Nicht vereinheitlicht:
    # ob "IT" und "Informationstechnologie" dasselbe meinen, ist eine Wertung,
    # und die steht dem Leser zu, nicht der Tabelle (siehe laender.py).
    sektor_je_firma: dict[str, str | None] = {}
    if achse == "firma":
        for klumpen in ergebnis.klumpen:
            sektor_je_firma[klumpen.bezeichnung] = (
                merkmale.get(klumpen.schluessel) or {}).get("sektor")
        # Wertentwicklung je Firma - Direktbestand ueber die FIFO-Lage,
        # Fondsanteile ueber den anteiligen Einstand des jeweiligen Fonds.
        werte = wertentwicklungen(schnappschuss["schnappschuss_id"])
        for klumpen in ergebnis.klumpen:
            entwicklung_je_firma[klumpen.bezeichnung] = _firmenentwicklung(
                klumpen, werte
            )

        for klumpen in ergebnis.klumpen:
            je_quelle: dict[str, dict] = {}
            for beitrag in klumpen.beitraege:
                eintrag = je_quelle.setdefault(beitrag.quelle_isin, {
                    "name": beitrag.quelle_name,
                    "isin": beitrag.quelle_isin,
                    "direkt": beitrag.zuordnungsart == "direktbestand",
                    "wert": Decimal(0),
                    "ueber_index": beitrag.ueber_index,
                    "sicher": True,
                })
                eintrag["wert"] += beitrag.wert_eur
                eintrag["sicher"] = eintrag["sicher"] and beitrag.sicher
            quellen[klumpen.bezeichnung] = [
                {
                    "name": q["name"], "isin": q["isin"], "direkt": q["direkt"],
                    "ueber_index": q["ueber_index"], "sicher": q["sicher"],
                    "wert_eur": eur(q["wert"]),
                    "anteil_am_klumpen": quote(q["wert"] / klumpen.wert_eur)
                    if klumpen.wert_eur else None,
                }
                for q in sorted(je_quelle.values(), key=lambda q: -q["wert"])
            ]

    nach_grund: dict[str, dict] = {}
    for posten in ergebnis.rest:
        eintrag = nach_grund.setdefault(
            posten.grund.value,
            {"grund": posten.grund.value, "wert": Decimal(0), "posten": 0,
             "erlaeuterung": posten.erlaeuterung},
        )
        eintrag["wert"] += posten.wert_eur
        eintrag["posten"] += 1

    return JSONResponse({
        "vorhanden": True,
        "achse": achse,
        "gesamtwert_eur": eur(ergebnis.gesamtwert_eur),
        "aufloesungsquote": quote(ergebnis.aufloesungsquote),
        "gruppen": [{
            "schluessel": g.schluessel,
            "wert_eur": eur(g.wert_eur),
            "gewicht": quote(g.gewicht),
            "firmenzahl": len(g.firmen),
            "unsicher": g.unsicher,
            "quellen": quellen.get(g.schluessel, []),
            "sektor": sektor_je_firma.get(g.schluessel),
            "entwicklung": entwicklung_je_firma.get(g.schluessel),
        } for g in verdichtung.gruppen],
        "nicht_aufgeloest": sorted(
            ({"grund": e["grund"], "wert_eur": eur(e["wert"]),
              "gewicht": quote(e["wert"] / ergebnis.gesamtwert_eur),
              "posten": e["posten"], "erlaeuterung": e["erlaeuterung"]}
             for e in nach_grund.values()),
            key=lambda e: -abs(e["wert_eur"]),
        ),
        "klassifikationsquellen": list(verdichtung.quellen),
        "hinweis": verdichtung.hinweis,
    })


async def klumpen_herkunft(anfrage: Request) -> JSONResponse:
    """Woher das Gewicht einer Firma stammt - der Kern der Durchschau."""
    gesucht = anfrage.path_params["firma"].casefold()
    _, ergebnis, fehlend = _durchschau()
    if fehlend:
        return JSONResponse({"gefunden": False})

    treffer = next(
        (k for k in ergebnis.klumpen
         if k.bezeichnung.casefold() == gesucht or k.schluessel.casefold() == gesucht),
        None,
    )
    if treffer is None:
        return JSONResponse({"gefunden": False})

    return JSONResponse({
        "gefunden": True,
        "firma": treffer.bezeichnung,
        "wert_eur": eur(treffer.wert_eur),
        "gewicht": quote(ergebnis.gewicht(treffer)),
        "beitraege": [{
            "quelle": b.quelle_name,
            "quelle_isin": b.quelle_isin,
            "wert_eur": eur(b.wert_eur),
            "gewicht_in_quelle": quote(b.gewicht_in_quelle),
            "ueber_index": b.ueber_index,
            "sicher": b.sicher,
        } for b in sorted(treffer.beitraege, key=lambda b: b.wert_eur, reverse=True)],
    })


async def abweichung(anfrage: Request) -> JSONResponse:
    achse = anfrage.query_params.get("achse", "sektor")
    _, ergebnis, fehlend = _durchschau()
    if fehlend:
        return JSONResponse({"vorhanden": False, **fehlend})

    soll = zielallokation(achse, ergebnis.stichtag)
    verdichtung = verdichte(ergebnis, achse, klassifikationen())
    if not soll:
        return JSONResponse({
            "vorhanden": False,
            "achse": achse,
            "ist": [{"schluessel": g.schluessel, "gewicht": quote(g.gewicht)}
                    for g in verdichtung.gruppen],
            "hinweis": (
                f"Für die Achse '{achse}' ist keine Zielallokation hinterlegt. "
                "Sie wird von Hand gepflegt und bewusst nicht hergeleitet."
            ),
        })

    bericht = rechne_abweichung(verdichtung, soll)
    return JSONResponse({
        "vorhanden": True,
        "achse": achse,
        "summe_soll": quote(bericht.summe_soll),
        "zeilen": [{
            "schluessel": z.schluessel,
            "ist": quote(z.ist_gewicht),
            "soll": quote(z.soll_gewicht) if not z.ohne_ziel else None,
            "abweichung": quote(z.abweichung),
            "abweichung_eur": eur(z.abweichung_eur),
            "ohne_ziel": z.ohne_ziel,
        } for z in bericht.zeilen],
        "hinweis": bericht.hinweis,
    })


async def ziel_speichern(anfrage: Request) -> JSONResponse:
    """Die eine Eingabe, die kein Modell treffen darf - hier von Hand."""
    daten = await anfrage.json()
    achse = daten.get("achse", "sektor")
    if achse not in ACHSEN:
        return JSONResponse({"fehler": "Achse unbekannt"}, status_code=400)

    eintraege = daten.get("eintraege") or []
    summe = sum(Decimal(str(e.get("sollgewicht", 0))) for e in eintraege)
    if summe > 1:
        return JSONResponse(
            {"fehler": f"Die Summe der Zielquoten ist {summe:.2%} und damit "
                       "größer als 100 %."},
            status_code=400,
        )

    with verbindung() as verb, verb.cursor() as zeiger:
        zeiger.execute("delete from zielallokation where achse = %s", (achse,))
        for eintrag in eintraege:
            schluessel = (eintrag.get("schluessel") or "").strip()
            gewicht = Decimal(str(eintrag.get("sollgewicht", 0)))
            if not schluessel or gewicht <= 0:
                continue
            zeiger.execute(
                "insert into zielallokation (achse, schluessel, sollgewicht, "
                "gueltig_ab, notiz) values (%s, %s, %s, current_date, %s)",
                (achse, schluessel, gewicht, "über die Oberfläche gepflegt"),
            )
        verb.commit()
    return JSONResponse({"gespeichert": True, "summe": quote(summe)})


async def steuerlage(anfrage: Request) -> JSONResponse:
    jahr = int(anfrage.query_params.get("jahr", date.today().year))
    try:
        saetze = lade_saetze()
    except Steuerparameterfehlt as fehler:
        return JSONResponse({"vorhanden": False, "hinweis": str(fehler)})

    offen, genutzt, gemeldet = freibetrag_offen(jahr, saetze)
    toepfe, stand_am = topfstand(jahr)
    ertraege = ertraege_im_jahr(jahr)

    return JSONResponse({
        "vorhanden": True,
        "jahr": jahr,
        "sparerpauschbetrag": {
            "gesamt_eur": eur(saetze.sparerpauschbetrag),
            "genutzt_eur": eur(genutzt),
            "offen_eur": eur(offen),
            "aus_brokermeldung": gemeldet,
        },
        "verlusttoepfe": {
            "aktien_eur": eur(toepfe.aktien),
            "sonstige_eur": eur(toepfe.sonstige),
            "stand_am": stand_am.isoformat() if stand_am else None,
        },
        "saetze": {
            "kapitalertragsteuer": quote(saetze.kapitalertragsteuer),
            "solidaritaetszuschlag": quote(saetze.solidaritaetszuschlag),
            "kirchensteuer": quote(saetze.kirchensteuer),
        },
        "ertraege": {art: {"betrag_eur": eur(w["betrag"]),
                           "steuern_eur": eur(w["steuern"]),
                           "anzahl": w["anzahl"]}
                     for art, w in sorted(ertraege.items())},
    })


async def teilverkauf(anfrage: Request) -> JSONResponse:
    """Was ein gedachter Teilverkauf nach FIFO kostet. Es wird nichts verkauft."""
    isin = anfrage.query_params.get("isin", "").strip().upper()
    try:
        stueck = Decimal(anfrage.query_params.get("stueck", "0"))
    except Exception:  # noqa: BLE001
        return JSONResponse({"fehler": "Stückzahl unlesbar"}, status_code=400)
    if not isin or stueck <= 0:
        return JSONResponse({"fehler": "isin und stueck nötig"}, status_code=400)

    from ..server.werkzeuge.steuer import _letzter_kurs

    lage = fifolage_zu(isin)
    if not lage.tranchen:
        return JSONResponse({
            "moeglich": False,
            "hinweis": ("Keine Kaufbuchungen erfasst. Ohne Anschaffungskosten "
                        "gibt es keine FIFO-Lage."),
        })

    kurs = _letzter_kurs(isin)
    if kurs is None:
        return JSONResponse({"moeglich": False, "hinweis": "Kein Kurs erfasst."})

    # Ungekappt uebergeben: die Rechenschicht deckelt selbst und meldet
    # es. Hier zu kappen wuerde die Meldung verschlucken - und der
    # Nutzer saehe nicht, dass er mehr angefragt hat, als da ist.
    verkauf = rechne_teilverkauf(lage, stueck, kurs)
    return JSONResponse({
        "moeglich": True,
        "isin": isin,
        "kurs": float(kurs),
        "bestand_stueck": float(lage.stueck),
        "stueck": float(verkauf.stueck),
        "erloes_eur": eur(verkauf.erloes_brutto),
        "anschaffungskosten_eur": eur(verkauf.anschaffungskosten),
        "gewinn_eur": eur(verkauf.gewinn),
        "durchschnittskurs": float(lage.durchschnittskurs or 0),
        "tranchen": [{
            "kaufdatum": z.kaufdatum.isoformat(),
            "stueck": float(z.stueck),
            "kaufkurs": float(z.kaufkurs),
            "gewinn_eur": eur(z.gewinn),
            "haltedauer_tage": z.haltedauer_tage,
        } for z in verkauf.zuteilungen],
        "warnungen": verkauf.warnungen,
    })


async def dokumente(anfrage: Request) -> JSONResponse:
    zeilen = abfrage(
        """
        select d.dokument_id, d.isin, d.datum, d.art, d.titel, d.pfad,
               (d.text_inhalt is not null) as text_da, w.name
        from dokument d
        left join wertpapier w on w.isin = d.isin
        order by d.datum desc nulls last, d.titel
        limit 200
        """
    )
    return JSONResponse({"dokumente": [{
        "dokument_id": z["dokument_id"],
        "titel": z["titel"],
        "isin": z["isin"],
        "wertpapier": z["name"],
        "datum": z["datum"].isoformat() if z["datum"] else None,
        "art": z["art"],
        "pfad": z["pfad"],
        "text_da": z["text_da"],
    } for z in zeilen]})


async def prognosen(anfrage: Request) -> JSONResponse:
    from ..server.werkzeuge.prognose import _bilanz

    zeilen = abfrage(
        """
        select prognose_id, erstellt_am, aussage, bezug, richtung, schwelle,
               schwelle_prozent, einheit, pruefdatum, kursstand, begruendung,
               status, istwert, pruefnotiz, geprueft_am
        from prognose order by pruefdatum
        """
    )
    abgelehnt = abfrage(
        "select versucht_am, aussage, grund from prognose_abgelehnt "
        "order by versucht_am desc limit 20"
    )
    return JSONResponse({
        "bilanz": _bilanz(),
        "prognosen": [{
            "id": z["prognose_id"],
            "aussage": z["aussage"],
            "bezug": z["bezug"],
            "pruefdatum": z["pruefdatum"].isoformat(),
            "erstellt_am": z["erstellt_am"].isoformat(),
            "kursstand": float(z["kursstand"]) if z["kursstand"] is not None else None,
            "begruendung": z["begruendung"],
            "status": z["status"],
            "istwert": float(z["istwert"]) if z["istwert"] is not None else None,
            "pruefnotiz": z["pruefnotiz"],
        } for z in zeilen],
        "abgelehnt": [{
            "am": z["versucht_am"].isoformat(),
            "aussage": z["aussage"],
            "grund": z["grund"],
        } for z in abgelehnt],
    })


async def prognose_pruefen_form(anfrage: Request) -> JSONResponse:
    """Prueft eine Aussage auf Falsifizierbarkeit, ohne sie einzutragen.

    Damit sieht man beim Tippen, ob eine Aussage angenommen wuerde - und
    warum nicht.
    """
    daten = await anfrage.json()
    ergebnis = pruefe_falsifizierbarkeit(daten.get("aussage", ""))
    return JSONResponse({
        "angenommen": ergebnis.angenommen,
        "fehlend": ergebnis.fehlend,
        "begruendung": ergebnis.begruendung,
        "bezug": ergebnis.bezug,
        "richtung": ergebnis.richtung.value if ergebnis.richtung else None,
        "schwelle": float(ergebnis.schwelle) if ergebnis.schwelle is not None else None,
        "pruefdatum": ergebnis.pruefdatum.isoformat() if ergebnis.pruefdatum else None,
    })


def strukturkennzahlen(schnappschuss_id: int, ergebnis) -> dict | None:
    """Wie breit das Depot steht - Zahl der Namen, Spitzen nach Sektor und Land.

    Eigene Funktion, weil zwei Stellen dieselben Zahlen brauchen: die Seite
    zeigt sie, und das Regelwerk prueft sie. Zweimal gerechnet waeren es
    zwei Wahrheiten.
    """
    if ergebnis is None or not ergebnis.gesamtwert_eur:
        return None
    gesamt = ergebnis.gesamtwert_eur
    positionen = depotpositionen(schnappschuss_id)
    nach = rechne_konzentration([k.wert_eur / gesamt for k in ergebnis.klumpen])
    auf = rechne_konzentration([p.wert_eur / gesamt for p in positionen])
    groesster = max(ergebnis.klumpen, key=lambda k: k.wert_eur) if ergebnis.klumpen else None
    merkmale = klassifikationen()
    spitzen = {}
    for achse in ("sektor", "land"):
        gruppen = [g for g in verdichte(ergebnis, achse, merkmale).gruppen
                   if "nicht klassifiziert" not in g.schluessel]
        if gruppen:
            g = max(gruppen, key=lambda g: g.gewicht)
            spitzen[achse] = {"name": g.schluessel, "gewicht": quote(g.gewicht),
                              "firmen": len(g.firmen)}
    direkt = sum((p.wert_eur for p in positionen if p.art != "fonds"), Decimal(0))
    unsicher = sum((k.wert_eur for k in ergebnis.klumpen if k.unsicher), Decimal(0))
    return {
        "firmen": nach.anzahl if nach else 0,
        "positionen": len(positionen),
        "groesste_firma": {"name": groesster.bezeichnung,
                           "gewicht": quote(groesster.wert_eur / gesamt)} if groesster else None,
        "top_fuenf": quote(nach.top_fuenf) if nach else None,
        "top_zehn": quote(nach.top_zehn) if nach else None,
        "effektive_anzahl": float(round(nach.effektive_anzahl, 1)) if nach else None,
        "effektive_anzahl_positionen": float(round(auf.effektive_anzahl, 1)) if auf else None,
        "aufloesung": quote(ergebnis.aufloesungsquote),
        "unsicher": quote(unsicher / gesamt),
        "direkt": quote(direkt / gesamt),
        "spitzen": spitzen,
    }


def _befundlage() -> dict:
    """Befunde und Regelwerk aus denselben Eingaben - eine Rechnung, zwei Sichten."""
    schnappschuss, ergebnis, fehlend = _durchschau()
    alle = []
    verdichtung = bericht = None
    if not fehlend:
        verdichtung = verdichte(ergebnis, "sektor", klassifikationen())
        soll = zielallokation("sektor", ergebnis.stichtag)
        bericht = rechne_abweichung(verdichtung, soll) if soll else None
        alle += depotbefunde(ergebnis, verdichtung, bericht)

    jahr = date.today().year
    offen = Decimal(0); toepfe = None
    try:
        saetze = lade_saetze()
        offen, _, gemeldet = freibetrag_offen(jahr, saetze)
        toepfe, _ = topfstand(jahr)
        alle += steuerbefunde(jahr, offen, saetze.sparerpauschbetrag, gemeldet,
                              toepfe.aktien, toepfe.sonstige)
    except Steuerparameterfehlt as fehler:
        protokoll.warning("Steuerbefunde uebersprungen: %s", fehler)

    fonds = abfrage("select isin, name, bestandsquelle from wertpapier where art = 'fonds'")
    ohne_quelle = [(z["isin"], z["name"]) for z in fonds if z["bestandsquelle"] is None]
    faellig = eine_zeile(
        "select count(*) as anzahl from prognose "
        "where status = 'offen' and pruefdatum <= current_date"
    )
    fehler_zeile = _letzter_fehler()
    stichtag = schnappschuss["stichtag"] if schnappschuss else None
    faellige = faellig["anzahl"] if faellig else 0
    letzter_fehler = fehler_zeile["meldung"] if fehler_zeile else None
    alle += betriebsbefunde(stichtag, ohne_quelle, faellige, letzter_fehler)

    management = (managementlage(schnappschuss["schnappschuss_id"], ergebnis)
                  if not fehlend else None)
    kennzahlen = (strukturkennzahlen(schnappschuss["schnappschuss_id"], ergebnis)
                  if not fehlend else None)
    regeln = regelwerk(
        None if fehlend else ergebnis, verdichtung, bericht,
        jahr=jahr, freibetrag_offen=offen,
        topf_aktien=toepfe.aktien if toepfe else Decimal(0),
        topf_sonstige=toepfe.sonstige if toepfe else Decimal(0),
        stichtag=stichtag, fonds_gesamt=len(fonds), fonds_ohne_quelle=len(ohne_quelle),
        faellige_prognosen=faellige, letzter_fehler=letzter_fehler,
        management=management, kennzahlen=kennzahlen,
    )
    return {"schnappschuss": schnappschuss, "ergebnis": None if fehlend else ergebnis,
            "fehlend": fehlend, "befunde": sortiere(alle), "regeln": regeln,
            "management": management, "kennzahlen": kennzahlen}


def _simulationsbestand(lage: dict) -> list[Posten]:
    """Das heutige Depot als Posten - Firma für Firma, mit ihren Merkmalen.

    Grundlage ist die Durchschau, nicht die Positionsliste: eine Firma, die
    direkt und über einen Fonds gehalten wird, ist ein Posten mit einem
    Gewicht. Alles andere ergäbe eine Streuung, die es nicht gibt.
    """
    ergebnis = lage["ergebnis"]
    if ergebnis is None:
        return []
    merkmale = klassifikationen()
    themen = {z["firmen_id"]: z["thema"]
              for z in abfrage("select firmen_id, thema from thema")}
    management = lage["management"] or {}
    je_firma = {f["firmen_id"]: f for f in (management.get("firmen") or [])
                if f.get("firmen_id")}

    posten = []
    for klumpen in ergebnis.klumpen:
        merkmal = merkmale.get(klumpen.schluessel) or {}
        firma = je_firma.get(klumpen.schluessel, {})
        netto = firma.get("nettoergebnis")
        posten.append(Posten(
            schluessel=klumpen.schluessel,
            name=klumpen.bezeichnung,
            wert_eur=float(klumpen.wert_eur),
            sektor=merkmal.get("sektor"),
            land=merkmal.get("land"),
            thema=themen.get(klumpen.schluessel),
            beta=firma.get("beta"),
            verlust=(float(netto["wert"]) < 0) if netto else None,
        ))
    return posten


def _loese_position_auf(daten: dict) -> tuple[NeuePosition, list[str]]:
    """Aus der Eingabe eine Position - ergänzt um alles, was schon bekannt ist.

    Eine ISIN, die im Depot oder in einer Bestandsdatei vorkommt, bringt
    Sektor, Land und Beta mit. Ein Fonds mit hinterlegtem Bestand wird
    durchgeschaut. Was sich nicht auflösen lässt, bleibt bei dem, was
    eingegeben wurde - geraten wird nichts.
    """
    gefunden: list[str] = []
    isin = (daten.get("isin") or "").strip().upper() or None
    name = (daten.get("name") or "").strip()

    # Ohne ISIN: den getippten Namen in dem suchen, was das Depot kennt. Eine
    # ISIN nachzuschlagen, um eine Frage zu stellen, ist eine Huerde vor der
    # Frage - also wird hier gesucht statt verlangt.
    if not isin and name:
        treffer = finde_nach_name(name, namenskandidaten())
        eindeutiger = eindeutig_nach_name(treffer)
        if eindeutiger is not None:
            isin = eindeutiger.isin
            if eindeutiger.art:
                daten = {**daten, "art": daten.get("art") or eindeutiger.art}
            gefunden.append(f"\u201e{name}\u201c erkannt als {eindeutiger.name}"
                            + (f" ({eindeutiger.isin})" if eindeutiger.isin else "")
                            + ".")
            name = eindeutiger.name
            if not eindeutiger.isin and eindeutiger.firmen_id:
                # Firma ohne eigenes Papier: Merkmale kommen aus der
                # Klassifikation, ein Beta gibt es dann nicht.
                merkmal = klassifikationen().get(eindeutiger.firmen_id) or {}
                sektor_treffer = merkmal.get("sektor")
                land_treffer = merkmal.get("land")
                daten = {**daten,
                         "sektor": daten.get("sektor") or sektor_treffer,
                         "land": daten.get("land") or land_treffer}
        elif treffer:
            gefunden.append(f"\u201e{name}\u201c ist nicht eindeutig: "
                            + ", ".join(t.name for t in treffer[:4])
                            + ". Gerechnet wird mit den Angaben von Hand.")
        else:
            gefunden.append(f"\u201e{name}\u201c ist im Depot nicht bekannt. "
                            "Gerechnet wird "
                            "mit den Angaben von Hand.")
    art = (daten.get("art") or "").strip() or "aktie"
    sektor = (daten.get("sektor") or "").strip() or None
    land = (daten.get("land") or "").strip() or None
    thema = (daten.get("thema") or "").strip() or None

    schluessel = None
    beta = None
    verlust = None
    bestandteile: list[Posten] = []

    if isin:
        zeile = eine_zeile(
            "select w.isin, w.name, w.art, w.firmen_id, k.sektor, k.land "
            "from wertpapier w left join klassifikation k on k.firmen_id = w.firmen_id "
            "where w.isin = %(isin)s", {"isin": isin})
        if zeile:
            name = name or zeile["name"]
            art = zeile["art"] or art
            schluessel = zeile["firmen_id"]
            sektor = sektor or zeile["sektor"]
            land = land or zeile["land"]
            gefunden.append(f"{isin} ist bekannt: {zeile['name']}.")
        kennzahl = eine_zeile(
            "select beta from kennzahl where isin = %(isin)s "
            "order by stand desc limit 1", {"isin": isin})
        if kennzahl and kennzahl["beta"] is not None:
            beta = float(kennzahl["beta"])
            gefunden.append(f"Beta {beta:.2f} aus den Kennzahlen des Brokers.")

    if daten.get("beta") not in (None, ""):
        beta = float(daten["beta"])

    if art == "fonds" and isin:
        stichtag = eine_zeile(
            "select max(stichtag) as tag from fondsbestand where fonds_isin = %(isin)s",
            {"isin": isin})
        if stichtag and stichtag["tag"]:
            merkmale = klassifikationen()
            zeilen = abfrage(
                "select f.rohtext_name, f.gewicht, f.sektor_roh, f.land_roh, "
                "       coalesce(w.firmen_id, f.titel_isin, f.rohtext_name) as schluessel "
                "from fondsbestand f left join wertpapier w on w.isin = f.titel_isin "
                "where f.fonds_isin = %(isin)s and f.stichtag = %(tag)s",
                {"isin": isin, "tag": stichtag["tag"]})
            for z in zeilen:
                merkmal = merkmale.get(z["schluessel"]) or {}
                bestandteile.append(Posten(
                    schluessel=z["schluessel"], name=z["rohtext_name"],
                    wert_eur=float(z["gewicht"]),
                    sektor=merkmal.get("sektor") or z["sektor_roh"],
                    land=merkmal.get("land") or deutscher_name(z["land_roh"]),
                ))
            gefunden.append(f"Bestandsdatei vom {stichtag['tag']}: "
                            f"{len(bestandteile)} Titel.")

    position = NeuePosition(
        name=name or isin or "Neue Position",
        betrag_eur=float(daten.get("betrag_eur") or 0),
        art=art, sektor=sektor, land=land, thema=thema, beta=beta,
        verlust=verlust, bestandteile=tuple(bestandteile), schluessel=schluessel,
    )
    return position, gefunden


async def wertpapiersuche(anfrage: Request) -> JSONResponse:
    """Vorschlaege zu einem getippten Namen - fuer die Liste am Eingabefeld.

    Sucht in dem, was das Depot kennt. Was nicht darin steht, ist deshalb
    nicht ausgeschlossen: die Simulation rechnet auch mit einem Namen, den
    niemand kennt, nur eben mit den Angaben von Hand.
    """
    begriff = (anfrage.query_params.get("q") or "").strip()
    if len(begriff) < 2:
        return JSONResponse({"treffer": []})
    treffer = finde_nach_name(begriff, namenskandidaten())
    return JSONResponse({"treffer": [
        {"name": t.name, "isin": t.isin, "art": t.art, "genau": t.genau}
        for t in treffer]})


async def simulation(anfrage: Request) -> JSONResponse:
    """Was eine neue Position mit der Aufstellung machen würde.

    Rechnet nichts fest: kein Schreibvorgang, keine Prognose, kein Rat. Die
    Antwort sagt, wie die Zahlen des Depots nach diesem Kauf aussähen, und wo
    sie das nicht sagen kann.
    """
    daten = await anfrage.json()
    try:
        betrag = float(daten.get("betrag_eur") or 0)
    except (TypeError, ValueError):
        return JSONResponse({"fehler": "Betrag nicht lesbar."}, status_code=400)
    if betrag <= 0:
        return JSONResponse({"fehler": "Ohne Betrag lässt sich nichts rechnen."},
                            status_code=400)

    lage = _befundlage()
    bestand = _simulationsbestand(lage)
    if not bestand:
        return JSONResponse({"fehler": "Noch keine Durchschau - erst abrufen."},
                            status_code=409)

    position, gefunden = _loese_position_auf(daten)
    vergleich = simuliere(bestand, position, lage["management"])
    antwort = simulation_als_json(vergleich)
    antwort["aufloesung"] = gefunden
    antwort["position"] = {
        "name": position.name, "art": position.art, "betrag_eur": position.betrag_eur,
        "sektor": position.sektor, "land": position.land, "thema": position.thema,
        "beta": position.beta, "bestandteile": len(position.bestandteile),
        "im_depot": bool(position.schluessel
                         and any(p.schluessel == position.schluessel for p in bestand)),
    }
    return JSONResponse(antwort)


def _befund_json(b) -> dict:
    return {
        "bereich": b.bereich.value, "dringlichkeit": b.dringlichkeit.value,
        "titel": b.titel, "text": b.text, "schwelle": b.schwelle,
        "zahlen": b.zahlen, "naechster_schritt": b.naechster_schritt,
    }


def analysedaten() -> dict:
    """Die Seite Analyse: Kennzahlen zur Struktur, Management, Befunde, Regelwerk.

    Alles gerechnet, nichts geraten: die Kennzahlen kommen aus der Durchschau,
    die Befunde aus Schwellen, die dabeistehen, und das Regelwerk nennt auch,
    was geprueft wurde und nichts ergab. Als Funktion, damit der Kommentar
    dieselben Zahlen liest wie die Seite.
    """
    lage = _befundlage()
    ergebnis = lage["ergebnis"]
    kennzahlen = lage["kennzahlen"]
    zaehler = {"frist": 0, "beachten": 0, "hinweis": 0}
    for b in lage["befunde"]:
        zaehler[b.dringlichkeit.value] += 1
    regeln = [{
        "schluessel": r.schluessel, "name": r.name, "bereich": r.bereich.value,
        "ist": r.ist, "schwelle": r.schwelle, "bestanden": r.bestanden,
        "wert": r.wert, "grenze": r.grenze, "richtung": r.richtung, "einheit": r.einheit,
    } for r in lage["regeln"]]
    profil = risikoprofil(kennzahlen, lage["management"])
    return {
        "vorhanden": ergebnis is not None,
        "stichtag": lage["schnappschuss"]["stichtag"].isoformat() if lage["schnappschuss"] else None,
        "hinweis": lage["fehlend"].get("hinweis") if lage["fehlend"] else None,
        "kennzahlen": kennzahlen,
        "management": lage["management"],
        "befunde": [_befund_json(b) for b in lage["befunde"]],
        "bilanz": zaehler,
        "regeln": regeln,
        "risikoprofil": risiko_als_json(profil),
        "hinweise": hinweise_als_json(hinweise(regeln, kennzahlen, lage["management"])),
    }


async def analyse(anfrage: Request) -> JSONResponse:
    return JSONResponse(analysedaten())


async def kommentar_lesen(anfrage: Request) -> JSONResponse:
    """Der juengste Kommentar einer Art - und ob ein Modell konfiguriert ist."""
    from ..kommentar.manager import kommentar_archiv, lies_kommentar
    from ..kommentar.modell import modell_aus_konfiguration

    art = anfrage.query_params.get("art", "manager")
    konf = konfiguration()
    _, grund = modell_aus_konfiguration(konf.kommentar_modell, konf.anthropic_api_key)
    return JSONResponse({
        "kommentar": lies_kommentar(art), "archiv": kommentar_archiv(art),
        "modell_bereit": grund is None, "modell": konf.kommentar_modell, "grund": grund,
    })


async def kommentar_erstellen(anfrage: Request) -> JSONResponse:
    """Einen Kommentar schreiben lassen - nur mit konfiguriertem Modell."""
    from ..kommentar.manager import erstelle_kommentar, speichere_kommentar
    from ..kommentar.modell import modell_aus_konfiguration

    konf = konfiguration()
    modell, grund = modell_aus_konfiguration(konf.kommentar_modell, konf.anthropic_api_key,
                                             konf.ollama_adresse)
    if modell is None:
        return JSONResponse({"fehler": grund}, status_code=409)
    daten = analysedaten()
    if not daten.get("vorhanden"):
        return JSONResponse({"fehler": "Kein Schnappschuss - nichts zu kommentieren."}, status_code=409)
    try:
        k = await asyncio.to_thread(erstelle_kommentar, modell, daten, konf.kommentar_mit_betraegen)
    except Exception as fehler:  # noqa: BLE001
        return JSONResponse({"fehler": f"Modell antwortet nicht: {fehler}"}, status_code=502)
    speichere_kommentar(k)
    return JSONResponse({"gespeichert": True, "datum": k.datum.isoformat(), "modell": k.modell,
                         "hinweise": k.hinweise})


async def einstellungen(anfrage: Request) -> JSONResponse:
    """Was in der ``.env`` steht - als Zustand, nicht als Inhalt.

    Die Seite hat Schalter, die keine Schalter sind: sie stehen in einer Datei
    ausserhalb des Projekts, und dort gehoeren sie hin. Aber wer sie nicht
    sieht, sucht sie auf der Seite, findet nichts und haelt eine Vorgabe fuer
    einen Fehler. Deshalb steht hier, was eingerichtet ist, wie die Zeile
    heisst, die es umstellt, und wo sie steht.

    **Werte, die geheim sind, kommen hier nicht vor.** PIN und Telefonnummer
    werden nicht gelesen, nicht durchgereicht und nicht verkuerzt gezeigt -
    "gesetzt" oder "nicht gesetzt" ist die ganze Auskunft, die die Seite
    braucht. Die Datei selbst ist der Ort, an dem so etwas steht.
    """
    from ..konfiguration import STANDARD_ENV_DATEI
    from ..kommentar.modell import modell_aus_konfiguration

    konf = konfiguration()
    _, grund = modell_aus_konfiguration(konf.kommentar_modell, konf.anthropic_api_key,
                                        konf.ollama_adresse)
    return JSONResponse({
        "datei": str(STANDARD_ENV_DATEI),
        "eintraege": [
            {"name": "Umgebung", "zeile": "PORTFOLIO_AGENT_UMGEBUNG",
             "wert": konf.umgebung, "an": konf.ist_betrieb,
             "erklaerung": "betrieb ist das echte Depot, entwicklung der Demo-Seed."},
            {"name": "Kommentarmodell", "zeile": "KOMMENTAR_MODELL",
             "wert": konf.kommentar_modell or "nicht gesetzt",
             "an": grund is None,
             "erklaerung": grund or "Schreibt Managerkommentar und Briefing."},
            {"name": "Beträge an das Modell", "zeile": "KOMMENTAR_MIT_BETRAEGEN",
             "wert": "ja" if konf.kommentar_mit_betraegen else "nein",
             "an": konf.kommentar_mit_betraegen,
             "erklaerung": "Vorgabe nein - Gewichte in Prozent tragen dieselbe "
                           "Auskunft und verraten die Depotgröße nicht."},
            {"name": "Briefing im Tageslauf", "zeile": "BRIEFING_IM_TAGESLAUF",
             "wert": "ja" if konf.briefing_im_tageslauf else "nein",
             "an": konf.briefing_im_tageslauf,
             "erklaerung": "Ob der nächtliche Lauf das Briefing mitschreibt. "
                           "Vorgabe nein, auch mit eingerichtetem Modell: ein "
                           "Dienst, der jede Nacht unbeaufsichtigt Schlagzeilen "
                           "verschickt, ist eine zweite Entscheidung."},
            {"name": "SEC-Kontakt", "zeile": "SEC_KONTAKT",
             "wert": "gesetzt" if konf.sec_kontakt else "nicht gesetzt",
             "an": bool(konf.sec_kontakt),
             "erklaerung": "Die SEC verlangt eine erreichbare Adresse im Kopf "
                           "jeder Anfrage. Ohne sie keine Abschlüsse und keine "
                           "Pflichtmeldungen."},
            # Nicht "sind Nummer und PIN gesetzt": der Lauf meldet sich mit der
            # gespeicherten Sitzung an. Fehlt die, scheitert er nachts, und
            # zwar unabhaengig davon, was in der Datei steht.
            {"name": "Broker-Anmeldung", "zeile": "TR_SITZUNGSDATEI",
             "wert": "Sitzung vorhanden" if konf.tr_sitzungsdatei.exists()
                     else "keine Sitzung",
             "an": konf.tr_sitzungsdatei.exists(),
             "erklaerung": "Der nächtliche Lauf meldet sich mit der gespeicherten "
                           "Sitzung an. Gekoppelt wird von Hand: "
                           "uv run skripte/abruf.py --koppeln. PIN und Nummer "
                           "stehen nur in der Datei und werden hier nie gezeigt."},
        ],
    })


async def briefing_lesen(anfrage: Request) -> JSONResponse:
    """Das juengste Briefing, mit der Maszzeile zu seiner eigenen Eingabe.

    Die Zahlen darueber kommen nicht aus dem Feed von jetzt, sondern aus der
    Eingabe, die beim Text liegt. Sonst stuende ueber einem Text von gestern
    die Meldungszahl von heute.
    """
    from ..kommentar.briefing import masszahlen
    from ..kommentar.manager import kommentar_archiv, lies_kommentar
    from ..kommentar.modell import modell_aus_konfiguration

    konf = konfiguration()
    _, grund = modell_aus_konfiguration(konf.kommentar_modell, konf.anthropic_api_key,
                                        konf.ollama_adresse)
    briefing = lies_kommentar("briefing")
    return JSONResponse({
        "briefing": briefing,
        "masszahlen": masszahlen(briefing["eingaben"] or {}) if briefing else None,
        "archiv": kommentar_archiv("briefing"),
        "modell_bereit": grund is None, "modell": konf.kommentar_modell, "grund": grund,
        # Damit die Fussnote sagen kann, ob es von selbst wiederkommt. Wer das
        # nicht liest, drueckt jeden Morgen einen Knopf, den ein Dienst haette
        # druecken koennen - oder wartet auf einen Dienst, der nicht laeuft.
        "im_tageslauf": konf.briefing_im_tageslauf,
    })


async def briefing_erstellen(anfrage: Request) -> JSONResponse:
    """Das Briefing schreiben lassen - Vorsortierung hier, Text im Modell.

    Der Knopf steht neben dem Newsfeed, weil er dort hingehoert: was er
    anstoesst, liest denselben Feed, den die Seite darunter zeigt. Anders als
    beim Nachrichtenabruf geht dabei etwas ausser Haus - der Prompt mit den
    Schlagzeilen. Deshalb nur auf Knopfdruck und nur mit einem Modell, das in
    der ``.env`` steht.
    """
    from ..kommentar.briefing import briefinglage, erstelle_briefing, merke_meldungen
    from ..kommentar.manager import speichere_kommentar
    from ..kommentar.modell import modell_aus_konfiguration

    konf = konfiguration()
    modell, grund = modell_aus_konfiguration(konf.kommentar_modell, konf.anthropic_api_key,
                                             konf.ollama_adresse)
    if modell is None:
        return JSONResponse({"fehler": grund}, status_code=409)
    try:
        tage = max(1, min(7, int(anfrage.query_params.get("tage", 1))))
    except ValueError:
        tage = 1

    lage = await asyncio.to_thread(briefinglage, tage)
    if lage is None:
        return JSONResponse({"fehler": "Kein Schnappschuss - erst abrufen."}, status_code=409)
    if not lage.eingaben["meldungen"]:
        return JSONResponse(
            {"fehler": f"Keine Geschichten in {tage} Tag(en) - nichts zu briefen."},
            status_code=409)
    try:
        briefing = await asyncio.to_thread(erstelle_briefing, modell, lage)
    except Exception as fehler:  # noqa: BLE001
        return JSONResponse({"fehler": f"Modell antwortet nicht: {fehler}"}, status_code=502)
    speichere_kommentar(briefing)
    merke_meldungen(briefing.datum, lage.kennungen)
    return JSONResponse({"gespeichert": True, "datum": briefing.datum.isoformat(),
                         "modell": briefing.modell, "hinweise": briefing.hinweise})


async def befunde_liste(anfrage: Request) -> JSONResponse:
    """Alle Befunde - gerechnet, mit Schwelle, ohne Wertung."""
    return JSONResponse({"befunde": [_befund_json(b) for b in _befundlage()["befunde"]]})


async def protokoll_liste(anfrage: Request) -> JSONResponse:
    zeilen = abfrage(
        "select lauf_am, schritt, quelle, status, meldung, zeilen, dauer_ms "
        "from abruf_protokoll order by lauf_am desc limit 60"
    )
    return JSONResponse({"eintraege": [{
        "am": z["lauf_am"].isoformat(),
        "schritt": z["schritt"],
        "quelle": z["quelle"],
        "status": z["status"],
        "meldung": z["meldung"],
        "zeilen": z["zeilen"],
        "dauer_ms": z["dauer_ms"],
    } for z in zeilen]})


async def stammdatenlage(anfrage: Request) -> JSONResponse:
    """Wie weit die Firmen des Depots mit Stammdaten hinterlegt sind.

    Die Zahl, auf die es ankommt, ist nicht "wie viele Firmen haben Daten",
    sondern "wie viel Depotgewicht haengt an Firmen ohne Daten". Eine Firma
    mit 0,01 % Gewicht ohne Marktkapitalisierung ist kein Problem;
    einundvierzig davon sind auch keins, wenn sie zusammen 2 % ausmachen. Ohne
    das Gewicht daneben liest sich "41 von 181 offen" wie ein Viertel.
    """
    zahlen = eine_zeile(
        """
        select count(*) filter (where k.marktkapitalisierung_eur is not null)
                   as mit_kapital,
               count(*) as firmen,
               count(*) filter (where i.isin is not null) as mit_isin
        from firma f
        left join klassifikation k on k.firmen_id = f.firmen_id
        left join firma_isin i on i.firmen_id = f.firmen_id
        """
    ) or {}
    offene = abfrage(
        "select firmen_id, rohtext, stammform, frage, grund, vorschlaege, "
        "versucht_am from namenssuche_offen order by rohtext"
    )
    namen = firmennamen()

    # Das Gewicht der offenen Firmen aus der laufenden Durchschau. Der
    # Schluessel eines Klumpens ist die firmen_id - dieselbe, die in
    # namenssuche_offen steht.
    gewichte: dict[str, Decimal] = {}
    _, ergebnis, fehlend = _durchschau()
    if not fehlend and ergebnis.gesamtwert_eur:
        gewichte = {
            klumpen.schluessel: klumpen.wert_eur / ergebnis.gesamtwert_eur
            for klumpen in ergebnis.klumpen
        }

    eintraege = [{
        "firmen_id": z["firmen_id"],
        "name": namen.get(z["firmen_id"], z["rohtext"]),
        "rohtext": z["rohtext"],
        "frage": z["frage"],
        "grund": z["grund"],
        "vorschlaege": z["vorschlaege"] or [],
        "versucht_am": z["versucht_am"].isoformat() if z["versucht_am"] else None,
        "gewicht": float(gewichte.get(z["firmen_id"], 0)),
    } for z in offene]
    eintraege.sort(key=lambda e: -e["gewicht"])

    return JSONResponse({
        "firmen": zahlen.get("firmen", 0),
        "mit_kapital": zahlen.get("mit_kapital", 0),
        "mit_isin": zahlen.get("mit_isin", 0),
        "offen": len(eintraege),
        "offenes_gewicht": sum(e["gewicht"] for e in eintraege),
        "eintraege": eintraege,
    })


def erzeuge_app() -> Starlette:
    app = Starlette(routes=[
        Route("/", seite),
        Route("/einrichtung", einrichtung_seite),
        *EINRICHTUNG_ROUTEN,
        Route("/api/uebersicht", uebersicht),
        Route("/api/chat", chat, methods=["POST"]),
        Route("/api/chat/anbieter", chat_anbieter),
        Route("/api/positionen", positionen),
        Route("/api/durchschau", durchschau),
        Route("/api/zuordnung", zuordnung),
        Route("/api/kennzahlen", kennzahlen),
        Route("/api/zeitachse", zeitachse),
        Route("/api/position/{isin}", position_detail),
        Route("/api/durchschau/{firma}", klumpen_herkunft),
        Route("/api/abweichung", abweichung),
        Route("/api/ziel", ziel_speichern, methods=["POST"]),
        Route("/api/steuerlage", steuerlage),
        Route("/api/teilverkauf", teilverkauf),
        Route("/api/dokumente", dokumente),
        Route("/api/prognosen", prognosen),
        Route("/api/prognose/pruefen", prognose_pruefen_form, methods=["POST"]),
        Route("/api/befunde", befunde_liste),
        Route("/api/analyse", analyse),
        Route("/api/simulation", simulation, methods=["POST"]),
        Route("/api/wertpapiersuche", wertpapiersuche),
        Route("/api/kommentar", kommentar_lesen),
        Route("/api/kommentar/erstellen", kommentar_erstellen, methods=["POST"]),
        Route("/api/briefing", briefing_lesen),
        Route("/api/einstellungen", einstellungen),
        Route("/api/briefing/erstellen", briefing_erstellen, methods=["POST"]),
        Route("/api/protokoll", protokoll_liste),
        Route("/api/stammdatenlage", stammdatenlage),
        Route("/api/nachrichten", nachrichten),
        Route("/api/veraenderung", veraenderung),
        Route("/api/abruf", abruf_starten, methods=["POST"]),
        Route("/api/abruf", abrufstand),
        Route("/api/nachrichten/abruf", nachrichten_abrufen, methods=["POST"]),
        Route("/api/finanzen", finanzen),
        Route("/api/finanzen/abruf", finanzen_abrufen, methods=["POST"]),
        Route("/api/finanzen/{isin}", finanzen_detail),
        Mount("/static", app=StatischNachfragen(directory=STATISCH), name="static"),
    ])
    # Dummy-Modus fuers Video: Betraege verfremdet, Anteile echt (siehe dummy.py).
    from ..dummy import DummyMiddleware, dummy_aktiv
    if dummy_aktiv():
        logging.getLogger("portfolio-agent").warning("Dummy-Modus: Betraege werden verfremdet.")
        return DummyMiddleware(app)
    return app
