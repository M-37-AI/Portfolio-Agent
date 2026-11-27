"""Abruf ueber die interne Schnittstelle von Trade Republic (via pytr).

Nur lesend. Der Server handelt nicht - nicht weil es technisch unmoeglich
waere, sondern weil eine undokumentierte Schnittstelle ohne Testumgebung kein
Ort fuer automatische Ordererteilung ist. Deshalb ruft dieses Modul keine der
Ordermethoden auf, die pytr anbietet.

Die Schnittstelle ist ein Websocket mit Abonnements: man meldet eine Anfrage
an und bekommt eine Abo-Kennung zurueck, unter der die Antworten eintrudeln.
Zwei Eigenheiten bestimmen den Aufbau dieses Moduls:

* Antworten kommen in beliebiger Reihenfolge. Sie muessen ueber die Abo-Kennung
  zugeordnet werden - wer einfach die naechste Nachricht nimmt, bekommt
  irgendwann die eines anderen Abonnements.
* Kursabonnements laufen weiter, bis man sie abmeldet. Ohne Abmelden fuellt
  sich die Leitung mit Aktualisierungen, die niemand mehr erwartet.

Dies ist der einzige Teil des Projekts, der sich ohne echte Zugangsdaten nicht
pruefen laesst. Genau deshalb haengt nichts von ihm ab: die Antworten werden
sofort in die eigenen Tabellen uebersetzt, und alles Weitere arbeitet auf
diesen Tabellen.
"""

from __future__ import annotations

import asyncio
import logging
import re
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from pathlib import Path

from .quelle import (
    RohDividende, RohDokument, RohEreignis, RohKennzahl, RohKurs,
    RohKurspunkt, RohNachricht, RohPosition, RohStammdaten, RohSuchtreffer,
    RohTransaktion,
)

protokoll = logging.getLogger(__name__)

# Wie lange auf eine einzelne Antwort gewartet wird. Ausbleibende Kurse sind
# der Normalfall - zu manchen Papieren liefert der Broker schlicht keinen.
ANTWORTFRIST = 15.0
KURSFRIST = 10.0
# Hoechstzahl gleichzeitig offener Abonnements. Bei voller Buchungshistorie
# kommen sonst hunderte auf eine Verbindung, und der Broker antwortet
# irgendwann gar nicht mehr.
BUENDEL = 50

#: Die Anmeldeseite des Web-Frontends. Sie traegt ihre eigene Version in einem
#: Meta-Feld, und die wird hier gelesen - nicht geraten.
FRONTEND_SEITE = "https://app.traderepublic.com/login"
_APP_VERSION = re.compile(r'<meta\s+name="app-version"\s+content="([\d.]+)"')


def version_aus_seite(html: str | None) -> str | None:
    """Die Frontend-Version aus der Anmeldeseite, falls sie dasteht.

    Trade Republic verlangt auf den v2-Anmeldewegen die Version des Frontends
    im Kopf. pytr traegt eine fest ein; sie wandert mit jeder Auslieferung
    weiter. Ist sie veraltet, nimmt der Server den Anmeldevorgang an, die App
    bestaetigt ihn - und eine Sitzung wird trotzdem nicht ausgestellt. Der
    Fehler sieht dann aus wie ein geglueckter Login ohne Wirkung.

    >>> version_aus_seite('<meta name="app-version" content="2.2637.14"/>')
    '2.2637.14'
    >>> version_aus_seite("<html>nichts</html>") is None
    True
    """
    treffer = _APP_VERSION.search(html or "")
    return treffer.group(1) if treffer else None


#: Wieviele Ziffern eine Rufnummer mindestens hat, Laendervorwahl eingerechnet.
#: Die kuerzesten nationalen Nummern in Europa liegen bei sieben Ziffern; mit
#: Vorwahl sind neun eine Grenze, unter die nichts Echtes faellt.
MINDESTZIFFERN = 9


def vollstaendige_nummer(nummer: str | None) -> bool:
    """Ob das nach einer ganzen Rufnummer mit Laendervorwahl aussieht.

    Geprueft wird nicht, ob es diese Nummer gibt - das sagt nur Trade Republic
    selbst. Geprueft wird, ob ueberhaupt eine Nummer dasteht: "+49" ist eine
    Vorwahl, die jede Pruefung auf "gesetzt" besteht und trotzdem niemanden
    erreicht.

    >>> vollstaendige_nummer("+491701234567")
    True
    >>> vollstaendige_nummer("+49")
    False
    >>> vollstaendige_nummer(None)
    False
    """
    if not nummer:
        return False
    text = nummer.strip()
    if not text.startswith("+"):
        return False
    return len(re.sub(r"\D", "", text)) >= MINDESTZIFFERN

# Ereignisarten der Zeitleiste auf die eigenen Transaktionsarten abgebildet.
# Was hier nicht steht, wird zu 'sonstiges' - mit Rohtext, damit sich die
# Zuordnung spaeter ohne erneuten Abruf nachziehen laesst.
_ARTEN = {
    "TRADING_TRADE_EXECUTED": "kauf",
    "TRADING_SAVINGSPLAN_EXECUTED": "kauf",
    "TRADING_ORDER_EXECUTED": "kauf",
    "ORDER_EXECUTED": "kauf",
    "SAVINGS_PLAN_EXECUTED": "kauf",
    # Die Abrechnung einer Sparplanausfuehrung. Sie ist keine Dublette der
    # Ausfuehrung, sondern die einzige Buchung dieser Rate - wer sie
    # auslaesst, verliert 32 Kaeufe und damit den Einstand des Fonds.
    "SAVINGS_PLAN_INVOICE_CREATED": "kauf",
    "TRADE_INVOICE": "kauf",
    "BENEFITS_SAVEBACK_EXECUTION": "kauf",
    "BENEFITS_SPARE_CHANGE_EXECUTION": "kauf",
    "SSP_CORPORATE_ACTION_CASH": "dividende",
    "SSP_CORPORATE_ACTION_INVOICE_CASH": "dividende",
    "CREDIT": "dividende",
    "INTEREST_PAYOUT": "zins",
    "INTEREST_PAYOUT_CREATED": "zins",
    "SSP_TAX_CORRECTION": "steuer",
    "BANK_TRANSACTION_INCOMING": "einzahlung",
    "PAYMENT_INBOUND": "einzahlung",
    "PAYMENT_INBOUND_SEPA_DIRECT_DEBIT": "einzahlung",
    "PAYMENT_INBOUND_CREDIT_CARD": "einzahlung",
    "BANK_TRANSACTION_OUTGOING": "auszahlung",
    "PAYMENT_OUTBOUND": "auszahlung",
}

# Ereignisse ohne Geldbewegung. Ein fehlgeschlagener Sparplan sieht aus wie ein
# Kauf und ist keiner - wer ihn mitzaehlt, bekommt Stuecke ins Depot gebucht,
# die nie gekauft wurden, und damit eine falsche FIFO-Lage.
_OHNE_BUCHUNG = frozenset(
    {
        "TRADING_SAVINGSPLAN_EXECUTION_FAILED",
        "TRADING_ORDER_CANCELLED",
        "TRADING_ORDER_REJECTED",
        "ORDER_CANCELED",
        "ORDER_REJECTED",
    }
)

# Arten, zu denen sich das Nachladen des Details lohnt: nur dort stehen
# Stueckzahl, Kurs, Gebuehr und Steuern.
_MIT_DETAIL = frozenset({"kauf", "verkauf", "dividende", "steuer"})

# Terminarten des Unternehmenskalenders. Was hier nicht steht, wird
# 'sonstiges' - mit Titel und Beschreibung, damit es sich spaeter nachziehen
# laesst, ohne erneut abzurufen.
_EREIGNISARTEN = {
    "EARNINGS_RELEASE": "quartalszahlen",
    "EARNINGS_CALL": "earnings_call",
    "DIVIDEND": "dividende",
    "ANNUAL_GENERAL_MEETING": "hauptversammlung",
    "ANALYST_CALL": "analystentermin",
}

# Anleihen werden in Prozent des Nennwerts notiert.
_ANLEIHE_KENNZEICHEN = ("bond", "anleihe")

# Replikationsmethode, wie der Broker sie nennt, auf die eigene Benennung.
# Was hier nicht steht, bleibt 'unbekannt' - und ein Fonds mit unbekannter
# Replikationsart wird durchgerechnet, obwohl er vielleicht ein Swapper ist.
# Deshalb wird eine unbekannte Angabe im Abrufprotokoll vermerkt.
_REPLIKATION = {
    "replication": "physisch",
    "full replication": "physisch",
    "physical": "physisch",
    "sampling": "sampling",
    "optimized sampling": "sampling",
    "swap": "swap",
    "synthetic": "swap",
    "unfunded swap": "swap",
    "funded swap": "swap",
}

# Anlageschwerpunkt auf die Teilfreistellung. Die Saetze selbst stehen in der
# Datenbank; hier wird nur die Art bestimmt.
_TEILFREISTELLUNG = {
    "aktien": "aktienfonds",
    "equity": "aktienfonds",
    "misch": "mischfonds",
    "mixed": "mischfonds",
    "immobilien": "immobilienfonds",
    "real estate": "immobilienfonds",
}


def _klassifikation(details: dict) -> dict:
    """Liest Sektor und Land aus den Stammdaten des Brokers.

    Der Sektor steht in den 'tags' unter type='sector'. Seine Benennung ist die
    von Trade Republic ("Computer & Netzwerk") und deckt sich nicht mit der der
    Emittenten ("IT"). Deshalb wird die Quelle mitgeschrieben: zwei Benennungen
    in einer Auswertung ergeben Sektoren, die es nicht gibt, und das muss
    sichtbar sein statt sich zu vermischen.
    """
    marken = details.get("tags") or []
    sektor = next(
        (m.get("name") for m in marken
         if isinstance(m, dict) and m.get("type") == "sector"),
        None,
    )
    land = (
        (details.get("company") or {}).get("countryOfOrigin")
        or details.get("originCountry")
        or next(
            (m.get("name") for m in marken
             if isinstance(m, dict) and m.get("type") == "country"),
            None,
        )
    )
    kapitalisierung = _dezimal(details.get("marketCap"))
    # Die Marktkapitalisierung kommt mit Waehrungsangabe. Steht dort etwas
    # anderes als Euro, wird sie verworfen statt umgerechnet - ein Kurs von
    # heute auf eine Kapitalisierung von gestern anzuwenden waere geraten.
    waehrung = (details.get("marketCap") or {}).get("currencyId") \
        if isinstance(details.get("marketCap"), dict) else None
    if waehrung and waehrung.upper() != "EUR":
        kapitalisierung = None

    indizes = tuple(
        (str(m.get("id")), str(m.get("name")))
        for m in marken
        if isinstance(m, dict) and m.get("type") == "index" and m.get("id")
    )

    return {
        "sektor": sektor,
        "land": land,
        "klassifikationsquelle": "Trade Republic" if (sektor or land) else None,
        "marktkapitalisierung_eur": kapitalisierung,
        "wkn": details.get("wkn"),
        # Das internationale Kuerzel zuerst: "VSAT" ist ueberall nachschlagbar,
        # "VS1" nur an der deutschen Boerse. Wo es fehlt, bleibt das lokale.
        "ticker": details.get("intlSymbol") or details.get("homeSymbol"),
        "beschreibung": (details.get("company") or {}).get("description"),
        "indizes": indizes,
    }


def _sitzland(details: dict) -> str | None:
    """Das Sitzland zweistellig nach ISO 3166 ("US").

    Steht neben dem Land, weil es eine andere Frage beantwortet: nicht "wo
    sitzt die Firma" zur Anzeige, sondern "wurde dieses Papier dort begeben" -
    daran haengt, ob eine ISIN die Aktie meint oder einen Hinterlegungsschein
    auf sie.

    Bewusst nicht in ``_klassifikation``: dessen Rueckgabe wird in eine
    ``RohPosition`` ausgepackt, und die kennt kein Sitzland. Eine Depotposition
    braucht es auch nicht - die ISIN liegt ja vor. Gebraucht wird es beim
    Suchen nach Namen, wo aus mehreren Papieren eines zu waehlen ist.

    >>> _sitzland({"company": {"countryOfOrigin": " us "}})
    'US'
    >>> _sitzland({"originCountry": "CH"})
    'CH'
    >>> _sitzland({}) is None
    True
    """
    roh = (details.get("company") or {}).get("countryOfOrigin") \
        or details.get("originCountry")
    return (roh or "").strip().upper() or None


def _fondsmerkmale(details: dict) -> dict:
    """Uebersetzt die Fondsangaben des Brokers in die eigenen Felder."""
    fonds = details.get("fundInfo") or {}
    if not fonds:
        return {}

    methode = str(fonds.get("method") or "").strip().lower()
    klasse = str(fonds.get("underlyingClass") or "").strip().lower()

    # Die TER kommt in Prozent ("0.650000"), gerechnet wird mit Anteilen.
    ter = _dezimal(fonds.get("ter"))

    return {
        "emittent": (details.get("issuer") or "").strip().lower() or None,
        "replikationsart": _REPLIKATION.get(methode, "unbekannt"),
        "index_name": fonds.get("index") or None,
        "teilfreistellung_art": next(
            (wert for wort, wert in _TEILFREISTELLUNG.items() if wort in klasse),
            "keine",
        ),
        "ter": ter / 100 if ter is not None else None,
        "bib_url": details.get("kidLink") or None,
    }


def _dezimal(wert) -> Decimal | None:
    """Liest eine Zahl aus den verschiedenen Formen der Schnittstelle.

    Betraege kommen mal blank, mal als {"value": ...}, Kurse als
    {"price": ...}. Alle drei Formen kommen vor, deshalb werden alle drei
    gelesen statt einer angenommen.
    """
    if wert is None:
        return None
    if isinstance(wert, dict):
        for schluessel in ("price", "value", "amount"):
            if schluessel in wert:
                return _dezimal(wert[schluessel])
        return None
    try:
        return Decimal(str(wert))
    except (InvalidOperation, TypeError, ValueError):
        return None


# Trade Republic mischt die Zahlenschreibweisen innerhalb derselben Antwort:
# das Feld "Transaktion" schreibt "1,480867 x 16,882 EUR" mit Dezimalkomma,
# das Feld "Aktien" schreibt "3.556679" mit Dezimalpunkt. Deshalb wird die
# Schreibweise je Feld angegeben und nicht geraten.
_ZIFFERN = re.compile(r"-?[\d.,]+")


def _zahl_aus(text, deutsch: bool = True) -> Decimal | None:
    """Liest die erste Zahl aus einem Anzeigetext."""
    if text is None:
        return None
    roh = str(text).replace("\xa0", " ")
    if roh.strip().lower() in {"kostenlos", "gratis", "keine", "-", ""}:
        return Decimal(0)

    treffer = _ZIFFERN.search(roh)
    if not treffer:
        return None
    zahl = treffer.group(0).strip(".,")
    if deutsch:
        zahl = zahl.replace(".", "").replace(",", ".")
    else:
        zahl = zahl.replace(",", "")
    try:
        return Decimal(zahl)
    except InvalidOperation:
        return None


def _datum(wert) -> date | None:
    if not wert:
        return None
    if isinstance(wert, (int, float)):
        # Die Zeitleiste liefert Millisekunden seit der Epoche.
        return datetime.fromtimestamp(wert / 1000).date()
    text = str(wert).replace("Z", "+00:00")
    try:
        return datetime.fromisoformat(text).date()
    except ValueError:
        return None


def _isin_aus(ereignis: dict) -> str | None:
    """Fischt die ISIN aus einem Zeitleisten-Ereignis.

    Sie steht nicht in einem eigenen Feld, sondern im Verweis auf das Logo
    ("logos/US67066G1040/v2") oder in der hinterlegten Aktion. Beides wird
    versucht; findet sich nichts, bleibt die Buchung ohne ISIN, statt eine
    erfundene zu tragen.
    """
    muster = re.compile(r"\b([A-Z]{2}[A-Z0-9]{9}\d)\b")

    for feld in (ereignis.get("icon"), ereignis.get("id")):
        treffer = muster.search(str(feld or ""))
        if treffer:
            return treffer.group(1)

    aktion = ereignis.get("action") or {}
    treffer = muster.search(str(aktion.get("payload") or ""))
    return treffer.group(1) if treffer else None


def _detailfelder(detail: dict | None) -> dict[str, str]:
    """Zieht die Tabellenzeilen eines Zeitleisten-Details flach.

    Das Detail besteht aus Abschnitten; die interessanten sind die Tabellen mit
    Eintraegen aus Titel und Text ("Transaktion" -> "1,480867 x 16,882 EUR").
    """
    if not detail:
        return {}

    felder: dict[str, str] = {}
    for abschnitt in detail.get("sections") or []:
        if abschnitt.get("type") != "table":
            continue
        daten = abschnitt.get("data")
        if not isinstance(daten, list):
            continue
        for eintrag in daten:
            if not isinstance(eintrag, dict):
                continue
            titel = eintrag.get("title")
            text = (eintrag.get("detail") or {}).get("text")
            if titel and text is not None and titel not in felder:
                felder[titel] = str(text)
    return felder


# "1,480867 x  16,882 EUR" - Stueckzahl, Malzeichen, Kurs. Das Malzeichen ist
# ein echtes Multiplikationszeichen, kein kleines x.
_TRANSAKTION = re.compile(
    r"(?P<stueck>-?[\d.,]+)\s*[x×*]\s*(?P<kurs>-?[\d.,]+)"
)


def _stueck_und_kurs(felder: dict[str, str]) -> tuple[Decimal | None, Decimal | None]:
    """Liest Stueckzahl und Kurs aus den Detailfeldern.

    Drei Schreibweisen kommen vor, und sie unterscheiden sich nicht nur im
    Feldnamen, sondern auch im Dezimalzeichen:

    * "Transaktion" fasst beides in einer Zeile: "1,480867 x 16,882 EUR",
      Dezimalkomma. So schreiben es die neueren Ausfuehrungen.
    * "Anteile" plus "Aktienkurs" stehen getrennt, ebenfalls mit Dezimalkomma.
      So schreiben es die aelteren Abrechnungen - und ohne dieses Feld fehlt
      knapp einem Drittel der Buchungshistorie die Stueckzahl.
    * "Aktien" nennt allein die Stueckzahl, aber mit Dezimalpunkt. So steht es
      in Dividendenabrechnungen.

    Deshalb wird je Feld die passende Schreibweise angesetzt und keine fuer
    alle angenommen.
    """
    zeile = felder.get("Transaktion")
    if zeile:
        treffer = _TRANSAKTION.search(str(zeile).replace("\xa0", " "))
        if treffer:
            return (
                _zahl_aus(treffer.group("stueck")),
                _zahl_aus(treffer.group("kurs")),
            )

    kurs = _zahl_aus(felder.get("Aktienkurs") or felder.get("Anteilspreis"))

    stueck = _zahl_aus(felder.get("Anteile"))
    if stueck is not None:
        return stueck, kurs

    # Dividendenabrechnungen nennen die Stueckzahl mit Dezimalpunkt.
    return _zahl_aus(felder.get("Aktien"), deutsch=False), kurs


class TradeRepublicQuelle:
    """Liest Positionen, Transaktionen, Kurse und Dokumente - sonst nichts."""

    schluessel = "trade_republic"

    def __init__(
        self,
        telefonnummer: str | None,
        pin: str | None,
        sitzungsdatei: Path,
        v2: bool = True,
    ) -> None:
        self._telefonnummer = telefonnummer
        self._pin = pin
        self._sitzungsdatei = Path(sitzungsdatei)
        # Der v2-Anmeldeweg kommt ohne WAF-Token aus. Der alte Weg beschafft
        # sich das Token ueber Playwright - also einen kompletten Chromium,
        # nur um einen Cookie zu holen. Auf einem Rechner, der einen Dienst
        # traegt, ist das die schlechtere Wahl.
        self._v2 = v2
        self._api = None
        self._schleife: asyncio.AbstractEventLoop | None = None
        #: Dokumente fallen beim Laden der Buchungsdetails mit an. None heisst
        #: "noch nicht geholt", eine leere Liste heisst "keine da".
        self._dokumente: list[RohDokument] | None = None

    # -- Ereignisschleife ---------------------------------------------------

    def _lauf(self, koroutine):
        """Fuehrt eine Koroutine in der Schleife dieser Quelle aus.

        Bewusst eine einzige Schleife fuer die Lebensdauer der Quelle, nicht
        asyncio.run() je Aufruf: der Websocket gehoert der Schleife, in der er
        geoeffnet wurde. Ein zweites asyncio.run() bekaeme eine neue Schleife
        und damit einen Websocket, der zur falschen gehoert.
        """
        if self._schleife is None or self._schleife.is_closed():
            self._schleife = asyncio.new_event_loop()
        return self._schleife.run_until_complete(koroutine)

    def schliessen(self) -> None:
        """Beendet Verbindung und Schleife. Mehrfacher Aufruf ist harmlos."""
        if self._schleife is None or self._schleife.is_closed():
            return
        try:
            if self._api is not None:
                self._schleife.run_until_complete(self._api.close())
        except Exception as fehler:  # noqa: BLE001
            protokoll.debug("Verbindung liess sich nicht sauber schliessen: %s", fehler)
        finally:
            self._schleife.close()
            self._schleife = None
            self._api = None

    def __enter__(self) -> TradeRepublicQuelle:
        return self

    def __exit__(self, *_) -> None:
        self.schliessen()

    # -- Anmeldung ----------------------------------------------------------

    def _erzeuge_api(self, fuer_kopplung: bool = False):
        """Baut den pytr-Zugang.

        Fuer den taeglichen Abruf werden Telefonnummer und PIN nicht gebraucht:
        die gekoppelte Sitzung traegt sich selbst. pytr verlangt sie trotzdem
        im Konstruktor, deshalb stehen dort Platzhalter, wenn nichts hinterlegt
        ist. Das ist kein Trick, sondern der Punkt: eine PIN, die im Betrieb
        nicht gebraucht wird, hat auf der Platte nichts verloren.

        Die Platzhalter sind ungefaehrlich, weil dieser Weg sich nie anmeldet -
        er setzt eine bestehende Sitzung fort oder bricht ab.
        """
        if fuer_kopplung and not (self._telefonnummer and self._pin):
            raise RuntimeError(
                "Für die Kopplung müssen TR_TELEFONNUMMER und TR_PIN in "
                "~/.config/portfolio-agent/.env stehen. Danach können sie "
                "wieder heraus - der tägliche Abruf braucht sie nicht."
            )
        # Eine halbe Nummer ist schlimmer als keine: sie geht durch alle
        # eigenen Pruefungen und scheitert erst bei Trade Republic, wo die
        # Meldung nicht mehr sagt, woran es lag.
        if fuer_kopplung and not vollstaendige_nummer(self._telefonnummer):
            raise RuntimeError(
                f"TR_TELEFONNUMMER ist unvollständig ({self._telefonnummer!r}). "
                "Erwartet wird die ganze Nummer mit Ländervorwahl, etwa "
                "+491701234567."
            )

        # Erst nach den eigenen Pruefungen: pytr ist optional (Extra "broker"),
        # die Meldungen oben sollen auch ohne ihn kommen.
        from pytr.api import TradeRepublicApi

        self._sitzungsdatei.parent.mkdir(parents=True, exist_ok=True)
        return TradeRepublicApi(
            phone_no=self._telefonnummer or "+00000000000",
            pin=self._pin or "0000",
            save_cookies=True,
            cookies_file=str(self._sitzungsdatei),
            use_v2_login=self._v2,
            # Leer heisst "kein WAF-Token"; die Vorgabe von pytr ist die
            # Zeichenkette "default", die als echtes Token verschickt wuerde.
            waf_token="" if self._v2 else "playwright",
        )

    def _verbinde(self):
        """Stellt die Sitzung her, moeglichst ohne Zutun.

        Der taegliche Lauf darf keine Eingabe verlangen: er laeuft als Dienst,
        wenn niemand angemeldet ist. Ist die Sitzung abgelaufen, bricht der
        Abruf mit einer Meldung ab, statt auf eine Eingabe zu warten, die
        niemand sieht.
        """
        if self._api is not None:
            return self._api

        api = self._erzeuge_api()
        if not api.resume_websession():
            raise RuntimeError(
                f"Keine gültige Trade-Republic-Sitzung in {self._sitzungsdatei}. "
                "Die Gerätekopplung läuft einmalig und interaktiv; dafür "
                "müssen TR_TELEFONNUMMER und TR_PIN vorübergehend in der "
                ".env stehen:\n"
                "    uv run skripte/abruf.py --koppeln"
            )
        self._api = api
        return api

    def _gleiche_frontend_version_an(self) -> None:
        """Setzt die Frontend-Version auf die, die Trade Republic gerade ausliefert.

        Geht das Lesen schief, bleibt die von pytr stehen. Ein fehlgeschlagener
        Abgleich soll die Kopplung nicht verhindern - er soll sie nur
        wahrscheinlicher machen.
        """
        import httpx
        import pytr.api

        try:
            antwort = httpx.get(FRONTEND_SEITE, timeout=15.0, follow_redirects=True,
                                headers={"User-Agent": "Mozilla/5.0 Chrome/146.0.0.0"})
            antwort.raise_for_status()
            gelesen = version_aus_seite(antwort.text)
        except Exception as fehler:  # noqa: BLE001 - jede Ursache ist dieselbe Lage
            protokoll.warning("Frontend-Version nicht lesbar: %s", fehler)
            gelesen = None

        if not gelesen:
            print(f"Frontend-Version nicht lesbar; es bleibt bei "
                  f"{pytr.api.APP_VERSION} aus pytr.")
            return
        if gelesen != pytr.api.APP_VERSION:
            print(f"Frontend-Version {gelesen} gelesen, pytr trägt "
                  f"{pytr.api.APP_VERSION} - es gilt die gelesene.")
            pytr.api.APP_VERSION = gelesen

    def _warte_auf_bestaetigung(self, api) -> None:
        """Wartet nach dem Authenticator-Code auf die Bestaetigung in der App.

        pytr bringt das Warten mit - es benutzt es nur im anderen Zweig. Fehlt
        die Methode einmal, wird das gesagt und nicht stillschweigend
        uebersprungen: ein uebersprungener Schritt sieht hier aus wie Erfolg.
        """
        warten = getattr(api, "_await_weblogin_confirmation", None)
        if warten is None:
            raise RuntimeError(
                "Diese pytr-Fassung kennt das Warten auf die App-Bestätigung "
                "nicht. Nach dem Authenticator-Code fehlt damit der letzte "
                "Schritt, und die Kopplung kann nicht gelingen."
            )
        print()
        print("Code angenommen. Trade Republic will jetzt zusätzlich die "
              "Bestätigung in der App.")
        print("Der Vorgang wartet hier, bis sie da ist.")
        warten()

    def koppeln(self, *, bei_schritt=None, code_holen=None) -> None:
        """Einmalige interaktive Geraetekopplung mit zweitem Faktor.

        Trade Republic kennt zwei zweite Faktoren: eine Bestaetigung in der App
        und einen Code aus einer Authenticator-App. Welcher gilt, sagt der
        Anmeldevorgang selbst - geraten wird hier nicht.

        **Der Code aus der Authenticator-App ist nicht der letzte Schritt.**
        Danach steht der Anmeldevorgang weiter auf PENDING: Trade Republic
        will zusaetzlich die Bestaetigung in der App. Das Web-Frontend wechselt
        an dieser Stelle sichtbar auf "in der App bestaetigen" und fragt den
        Vorgang alle zwei Sekunden ab, bis er CONFIRMED meldet. pytr hoert nach
        dem Code auf, speichert und meldet Erfolg - und in der Datei steht
        nichts als eine JSESSIONID. Deshalb wird hier weitergewartet.
        """
        # Rueckrufe fuer die Einrichtung im Dashboard: dieselbe Kopplung,
        # nur meldet sie ihre Schritte, statt nur zu drucken und zu fragen.
        melde = bei_schritt or (lambda schritt, **angaben: None)
        api = self._erzeuge_api(fuer_kopplung=True)
        if api.resume_websession():
            print("Sitzung ist bereits gültig, keine Kopplung nötig.")
            melde("bereits")
            return

        self._gleiche_frontend_version_an()
        countdown = api.initiate_weblogin()

        if self._v2 and not api.weblogin_needs_authenticator:
            print()
            print("Bitte die Anmeldung jetzt in der Trade-Republic-App "
                  f"bestätigen (noch {countdown} Sekunden).")
            print("Der Vorgang wartet hier, bis die Bestätigung da ist.")
            melde("app", frist=countdown)
            api.complete_weblogin(None)
        else:
            hinweis = (
                "Code aus der Authenticator-App"
                if self._v2
                else f"Code aus der Trade-Republic-App (Countdown: {countdown})"
            )
            print()
            print(f"{hinweis}:")
            melde("code", art="authenticator" if self._v2 else "app", frist=countdown)
            code = (code_holen() if code_holen else input("Code: ")).strip()
            if not code:
                raise RuntimeError("Ohne Code lässt sich die Kopplung nicht abschließen.")
            api.complete_weblogin(code)
            if self._v2 and api.weblogin_needs_authenticator:
                melde("app", frist=120)
                self._warte_auf_bestaetigung(api)

        api.save_websession()

        # Eine Kopplung, die sich selbst nicht nachweist, ist keine. pytr
        # meldet die Bestaetigung aus der App und speichert danach, was in der
        # Sitzung steht - auch wenn darin kein Anmeldemerkmal steckt. Dann
        # liegt eine Datei da, die aussieht wie eine gueltige Sitzung, und der
        # naechste Abruf scheitert an ihr, ohne dass jemand den Zusammenhang
        # sieht. Deshalb hier ein echter Aufruf, bevor irgendwer "gekoppelt"
        # liest.
        try:
            api.settings()
        except Exception as fehler:  # noqa: BLE001 - jede Ursache ist dieselbe Lage
            raise RuntimeError(
                "Die Anmeldung wurde bestätigt, aber die gespeicherte Sitzung "
                f"trägt nicht: {fehler}\n"
                f"In {self._sitzungsdatei} steht keine benutzbare Anmeldung. "
                "Der Abruf würde daran scheitern, deshalb gilt die Kopplung "
                "als fehlgeschlagen. Häufigste Ursache ist eine veraltete "
                "Frontend-Version im Kopf der Anmeldung; sie wird oben "
                "abgeglichen und die gelesene steht dort. Bleibt es dabei, hat "
                "sich der Anmeldeweg von Trade Republic weiter geändert und "
                "pytr muss nachziehen."
            ) from fehler

        print()
        print(f"Gerät gekoppelt und geprüft. Sitzung liegt in {self._sitzungsdatei}.")
        print("Der tägliche Abruf braucht PIN und Telefonnummer jetzt nicht mehr.")

    # -- Abonnements --------------------------------------------------------

    async def _eine_antwort(self, api, aufruf, *args, frist: float = ANTWORTFRIST):
        """Meldet ein Abonnement an und wartet auf genau dessen Antwort.

        Fremde Nachrichten werden verworfen, nicht verwechselt.
        """
        kennung = await aufruf(*args)
        try:
            while True:
                empfangen, _, antwort = await asyncio.wait_for(api.recv(), frist)
                if empfangen == kennung:
                    return antwort
                protokoll.debug("Nachricht eines fremden Abonnements verworfen: %s",
                                empfangen)
        finally:
            try:
                await api.unsubscribe(kennung)
            except Exception:  # noqa: BLE001, S110
                pass

    async def _viele_antworten(
        self, api, aufruf, schluessel: list, frist: float, buendel: int = BUENDEL
    ) -> dict:
        """Meldet viele Abonnements an und ordnet die Antworten wieder zu.

        Alles auf einmal anmelden und dann einsammeln ist der Unterschied
        zwischen einem und siebzehn Rundlaeufen. Bei voller Buchungshistorie
        waeren es allerdings hunderte gleichzeitiger Abonnements auf einer
        Verbindung - deshalb in Buendeln. Bleibt eine Antwort aus, fehlt genau
        dieser Eintrag; das ist ein Befund, kein Grund abzubrechen.
        """
        if len(schluessel) > buendel:
            ergebnis: dict = {}
            for anfang in range(0, len(schluessel), buendel):
                teil = schluessel[anfang : anfang + buendel]
                ergebnis |= await self._viele_antworten(
                    api, aufruf, teil, frist, buendel
                )
                protokoll.debug("Buendel %d-%d von %d abgearbeitet",
                                anfang, anfang + len(teil), len(schluessel))
            return ergebnis

        offen: dict[str, object] = {}
        for eintrag in schluessel:
            argumente = eintrag if isinstance(eintrag, tuple) else (eintrag,)
            try:
                kennung = await aufruf(*argumente)
            except Exception as fehler:  # noqa: BLE001
                protokoll.warning("Abonnement für %s abgelehnt: %s", argumente[0], fehler)
                continue
            offen[kennung] = argumente[0]

        ergebnis: dict = {}
        while offen:
            try:
                kennung, _, antwort = await asyncio.wait_for(api.recv(), frist)
            except asyncio.TimeoutError:
                protokoll.warning(
                    "Keine Antwort mehr für: %s", ", ".join(map(str, offen.values()))
                )
                break
            if kennung not in offen:
                continue
            # Abmelden, sonst laufen Kursabonnements endlos weiter.
            try:
                await api.unsubscribe(kennung)
            except Exception:  # noqa: BLE001, S110
                pass
            ergebnis[offen.pop(kennung)] = antwort

        for kennung in offen:
            try:
                await api.unsubscribe(kennung)
            except Exception:  # noqa: BLE001, S110
                pass
        return ergebnis

    # -- Lesen --------------------------------------------------------------

    def positionen(self) -> list[RohPosition]:
        return self._lauf(self._positionen())

    async def _positionen(self) -> list[RohPosition]:
        api = self._verbinde()
        bestand = await self._eine_antwort(api, api.compact_portfolio)

        # Das Feld heisst je nach Fassung der Schnittstelle 'isin' oder
        # 'instrumentId'. Beides wird akzeptiert, statt sich auf eine Fassung
        # festzulegen, die sich morgen dreht.
        eintraege = []
        for kategorie in bestand.get("categories", []):
            eintraege.extend(kategorie.get("positions", []))
        if not eintraege:
            eintraege = bestand.get("positions", [])

        isins = [e.get("isin") or e.get("instrumentId") for e in eintraege]
        isins = [i for i in isins if i]
        if not isins:
            return []

        stammdaten = await self._viele_antworten(
            api, api.instrument_details, isins, ANTWORTFRIST
        )

        # Der Kurs haengt am Handelsplatz. Welcher zu einem Papier gehoert,
        # steht in den Stammdaten - ein fest verdrahteter Platz passt nicht zu
        # kanadischen, franzoesischen und amerikanischen Papieren zugleich.
        anfragen = []
        for isin in isins:
            plaetze = (stammdaten.get(isin) or {}).get("exchangeIds") or []
            if plaetze:
                anfragen.append((isin, plaetze[0]))
            else:
                protokoll.warning("Kein Handelsplatz zu %s bekannt.", isin)
        kurse = await self._viele_antworten(api, api.ticker, anfragen, KURSFRIST)

        positionen: list[RohPosition] = []
        for eintrag in eintraege:
            isin = eintrag.get("isin") or eintrag.get("instrumentId")
            if not isin:
                continue
            details = stammdaten.get(isin) or {}
            stueck = _dezimal(eintrag.get("netSize") or eintrag.get("size")) or Decimal(0)
            kurs = _dezimal((kurse.get(isin) or {}).get("last"))

            art = details.get("typeId")
            # Anleihen notieren in Prozent des Nennwerts.
            if kurs is not None and str(art or "").lower() in _ANLEIHE_KENNZEICHEN:
                kurs = kurs / 100

            positionen.append(
                RohPosition(
                    isin=isin,
                    bezeichnung=details.get("shortName") or details.get("name") or isin,
                    stueck=stueck,
                    kurs=kurs,
                    waehrung=details.get("currency") or "EUR",
                    wert_eur=(kurs * stueck) if kurs is not None else None,
                    art=art,
                    rohdaten={"instrument": details},
                    **_fondsmerkmale(details),
                    **_klassifikation(details),
                )
            )
        return positionen

    def transaktionen(self, seit: date | None = None) -> list[RohTransaktion]:
        return self._lauf(self._transaktionen(seit))

    async def _transaktionen(self, seit: date | None) -> list[RohTransaktion]:
        api = self._verbinde()
        roh: list[tuple[dict, date]] = []
        nach = None
        seiten = 0

        # Erster Durchgang: die Zeitleiste selbst. Sie traegt Betrag, Datum und
        # Art, aber weder Stueckzahl noch Kurs.
        while True:
            antwort = await self._eine_antwort(api, api.timeline_transactions, nach)
            ereignisse = antwort.get("items", [])
            if not ereignisse:
                break
            seiten += 1

            fertig = False
            for ereignis in ereignisse:
                zeitpunkt = _datum(ereignis.get("timestamp"))
                if seit and zeitpunkt and zeitpunkt < seit:
                    # Die Zeitleiste kommt absteigend; ab hier ist alles aelter.
                    fertig = True
                    break
                if zeitpunkt is None or not ereignis.get("id"):
                    continue
                if ereignis.get("eventType") in _OHNE_BUCHUNG:
                    continue
                roh.append((ereignis, zeitpunkt))

            nach = (antwort.get("cursors") or {}).get("after")
            if fertig or not nach:
                break

        # Zweiter Durchgang: Details nur fuer die Arten, bei denen etwas
        # drinsteht. Ohne Stueckzahl und Kurs gaebe es keine FIFO-Lage - und
        # eine halbe FIFO-Lage waere schlimmer als keine.
        braucht_detail = [
            e["id"] for e, _ in roh
            if _ARTEN.get(str(e.get("eventType") or "").upper(), "sonstiges") in _MIT_DETAIL
        ]
        details: dict = {}
        if braucht_detail:
            protokoll.info("Lade Details zu %d von %d Buchungen",
                           len(braucht_detail), len(roh))
            details = await self._viele_antworten(
                api, api.timeline_detail_v2, braucht_detail, ANTWORTFRIST
            )

        ergebnis = []
        dokumente: list[RohDokument] = []
        for ereignis, zeitpunkt in roh:
            detail = details.get(ereignis["id"])
            umgesetzt = self._als_transaktion(ereignis, zeitpunkt, detail)
            if umgesetzt:
                ergebnis.append(umgesetzt)
            if detail:
                dokumente += _dokumente_aus_detail(
                    ereignis["id"], detail, zeitpunkt, _isin_aus(ereignis)
                )
        self._dokumente = dokumente
        protokoll.info(
            "Zeitleiste: %d Seiten, %d Buchungen, %d mit Detail, %d Dokumente",
            seiten, len(ergebnis), len(details), len(dokumente),
        )
        return ergebnis

    def _als_transaktion(
        self, ereignis: dict, zeitpunkt: date, detail: dict | None = None
    ) -> RohTransaktion | None:
        kennung = ereignis.get("id")
        typ = str(ereignis.get("eventType") or ereignis.get("type") or "").upper()
        betrag = _dezimal(ereignis.get("amount")) or Decimal(0)
        art = _ARTEN.get(typ, "sonstiges")

        # Ein Verkauf unterscheidet sich im Zeitstrahl nur durch das Vorzeichen
        # vom Kauf: bei einem Kauf fliesst Geld ab.
        if art == "kauf" and betrag > 0:
            art = "verkauf"

        felder = _detailfelder(detail)
        stueck, kurs = _stueck_und_kurs(felder)
        waehrung = "EUR"
        if isinstance(ereignis.get("amount"), dict):
            waehrung = ereignis["amount"].get("currency") or "EUR"

        return RohTransaktion(
            transaktion_id=str(kennung),
            datum=zeitpunkt,
            art=art,
            betrag_eur=betrag,
            isin=_isin_aus(ereignis),
            stueck=stueck,
            kurs=kurs,
            gebuehren_eur=abs(_zahl_aus(felder.get("Gebühr")) or Decimal(0)),
            steuern_eur=abs(
                _zahl_aus(felder.get("Steuern") or felder.get("Steuer")) or Decimal(0)
            ),
            waehrung=waehrung,
            rohtext=f"{typ}: {ereignis.get('title', '')} - {ereignis.get('subtitle', '')}",
        )

    def nachrichten(self, isins: list[str]) -> list[RohNachricht]:
        """Meldungen je Wertpapier, wie der Broker sie fuehrt."""
        return self._lauf(self._nachrichten(isins))

    async def _nachrichten(self, isins: list[str]) -> list[RohNachricht]:
        api = self._verbinde()
        antworten = await self._viele_antworten(
            api, api.news, list(isins), ANTWORTFRIST
        )

        ergebnis: list[RohNachricht] = []
        for isin, antwort in antworten.items():
            # Der Broker liefert eine Liste; eine leere ist kein Fehler,
            # sondern die Auskunft, dass es zu diesem Papier nichts gibt.
            for meldung in antwort if isinstance(antwort, list) else []:
                kennung = str(meldung.get("id") or "")
                zeitpunkt = meldung.get("createdAt")
                if not kennung or zeitpunkt is None:
                    continue
                ergebnis.append(
                    RohNachricht(
                        nachricht_id=f"{isin}-{kennung}",
                        isin=isin,
                        veroeffentlicht_am=datetime.fromtimestamp(zeitpunkt / 1000),
                        schlagzeile=meldung.get("headline") or "ohne Schlagzeile",
                        zusammenfassung=meldung.get("summary"),
                        anbieter=meldung.get("provider"),
                        url=meldung.get("url"),
                    )
                )
        return ergebnis

    def ereignisse(self, isins: list[str]) -> list[RohEreignis]:
        """Der Unternehmenskalender: Termine, keine Zahlen.

        Wann Quartalszahlen veroeffentlicht wurden, liefert der Broker
        strukturiert. Was darin stand, nicht - das steht im Text der Meldungen
        und im Geschaeftsbericht und wird gelesen.
        """
        return self._lauf(self._ereignisse(isins))

    async def _ereignisse(self, isins: list[str]) -> list[RohEreignis]:
        api = self._verbinde()
        antworten = await self._viele_antworten(
            api, api.stock_details, list(isins), ANTWORTFRIST
        )

        ergebnis: list[RohEreignis] = []
        for isin, antwort in antworten.items():
            if not isinstance(antwort, dict):
                continue
            # Vergangene und kuenftige Termine kommen getrennt und werden
            # zusammengefuehrt: die Unterscheidung ergibt sich aus dem Datum
            # und muss nicht gespeichert werden.
            for termin in (antwort.get("pastEvents") or []) + (antwort.get("events") or []):
                kennung = str(termin.get("id") or "")
                zeitpunkt = _datum(termin.get("timestamp"))
                if not kennung or zeitpunkt is None:
                    continue
                ergebnis.append(
                    RohEreignis(
                        ereignis_id=f"{isin}-{kennung}",
                        isin=isin,
                        art=_EREIGNISARTEN.get(
                            str(termin.get("type") or "").upper(), "sonstiges"
                        ),
                        zeitpunkt=zeitpunkt,
                        titel=termin.get("title") or "Termin",
                        beschreibung=termin.get("description"),
                        webcast_url=termin.get("webcastUrl"),
                    )
                )
        return ergebnis

    def kennzahlen(self, isins: list[str]) -> list[RohKennzahl]:
        """Kennzahlen und gezahlte Dividenden je Einzelwert, Stand heute.

        Derselbe Aufruf liefert Kursziele und Analystenurteile. Die werden
        nicht gelesen: das sind Prognosen, und Prognosen gehoeren ins
        Logbuch, nicht neben Tatsachen in eine Tabelle.
        """
        return self._lauf(self._kennzahlen(isins))

    async def _kennzahlen(self, isins: list[str]) -> list[RohKennzahl]:
        api = self._verbinde()
        antworten = await self._viele_antworten(
            api, api.stock_details, list(isins), ANTWORTFRIST
        )
        heute = date.today()
        ergebnis: list[RohKennzahl] = []
        for isin, antwort in antworten.items():
            if not isinstance(antwort, dict):
                continue
            firma = antwort.get("company") or {}
            dividenden = []
            for d in antwort.get("dividends") or []:
                ex = _datum(d.get("exDate"))
                betrag = _dezimal(d.get("amount"))
                if ex is None or betrag is None:
                    continue
                dividenden.append(RohDividende(
                    isin=isin, ex_datum=ex, betrag=betrag,
                    waehrung=d.get("amountCurrency"), zahltag=_datum(d.get("paymentDate")),
                ))
            ergebnis.append(RohKennzahl(
                isin=isin, stand=heute,
                rechtsname=(firma.get("name") or "").strip() or None,
                kgv=_dezimal(firma.get("peRatioSnapshot")),
                kbv=_dezimal(firma.get("pbRatioSnapshot")),
                dividendenrendite=_dezimal(firma.get("dividendYieldSnapshot")),
                marktkapitalisierung=_dezimal(firma.get("marketCapSnapshot")),
                waehrung=firma.get("marketCapCurrency"),
                beta=_dezimal(firma.get("beta")),
                gewinn_je_aktie=_dezimal(firma.get("eps")),
                gewinn_je_aktie_waehrung=firma.get("epsCurrency"),
                mitarbeiter=int(firma["employeeCount"]) if firma.get("employeeCount") else None,
                gruendungsjahr=int(firma["yearFounded"]) if firma.get("yearFounded") else None,
                dividenden=tuple(dividenden),
            ))
        return ergebnis

    def kurshistorie(self, isins: list[str]) -> list[RohKurspunkt]:
        """Kursreihe je Papier, so weit sie der Broker zurueckreicht.

        Genutzt wird das Abo 'aggregateHistoryLight'. Der Name, den pytr
        anbietet ('aggregateHistory'), ist abgeschaltet - der Broker antwortet
        darauf mit BAD_SUBSCRIPTION_TYPE. Faellt auch dieser weg, bleibt die
        Zeitachse leer und sagt das; die uebrigen Auswertungen ruehrt es nicht
        an, weil sie am Schnappschuss haengen.
        """
        return self._lauf(self._kurshistorie(isins))

    async def _kurshistorie(self, isins: list[str]) -> list[RohKurspunkt]:
        api = self._verbinde()
        stammdaten = await self._viele_antworten(
            api, api.instrument_details, list(isins), ANTWORTFRIST
        )

        async def reihe(isin: str, platz: str):
            return await api.subscribe({
                "type": "aggregateHistoryLight",
                "id": f"{isin}.{platz}",
                "range": "max",
            })

        anfragen = []
        for isin in isins:
            plaetze = (stammdaten.get(isin) or {}).get("exchangeIds") or []
            if plaetze:
                anfragen.append((isin, plaetze[0]))
            else:
                protokoll.warning("Kein Handelsplatz zu %s - keine Historie.", isin)

        antworten = await self._viele_antworten(api, reihe, anfragen, ANTWORTFRIST)

        ergebnis: list[RohKurspunkt] = []
        for isin, antwort in antworten.items():
            for punkt in (antwort or {}).get("aggregates") or []:
                zeitpunkt = _datum(punkt.get("time"))
                schluss = _dezimal(punkt.get("close"))
                if zeitpunkt is None or schluss is None:
                    continue
                ergebnis.append(
                    RohKurspunkt(
                        isin=isin,
                        datum=zeitpunkt,
                        schluss=schluss,
                        bereinigt=_dezimal(punkt.get("adjValue")),
                        waehrung="EUR",
                    )
                )
        protokoll.info("Kurshistorie: %d Punkte zu %d Papieren",
                       len(ergebnis), len(antworten))
        return ergebnis

    def kurse(self, isins: list[str]) -> list[RohKurs]:
        return self._lauf(self._kurse(isins))

    async def _kurse(self, isins: list[str]) -> list[RohKurs]:
        api = self._verbinde()
        stammdaten = await self._viele_antworten(
            api, api.instrument_details, list(isins), ANTWORTFRIST
        )
        anfragen = [
            (isin, (stammdaten.get(isin) or {}).get("exchangeIds", [None])[0])
            for isin in isins
            if (stammdaten.get(isin) or {}).get("exchangeIds")
        ]
        antworten = await self._viele_antworten(api, api.ticker, anfragen, KURSFRIST)

        heute = date.today()
        ergebnis = []
        for isin, antwort in antworten.items():
            kurs = _dezimal((antwort or {}).get("last"))
            if kurs is not None:
                ergebnis.append(RohKurs(isin=isin, datum=heute, kurs=kurs, waehrung="EUR"))
        return ergebnis

    # -- Suche: der Weg zu Firmen ohne ISIN ---------------------------------

    def suche(self, begriffe: list[str]) -> dict[str, list[RohSuchtreffer]]:
        """Sucht Wertpapiere nach Namen.

        Der einzige Weg zu einer Firma, die nur ueber einen Fonds im Depot
        steckt: Bestandsdateien nennen Namen, die Stammdaten haengen an der
        ISIN. Geliefert werden Vorschlaege - welcher davon gilt, entscheidet
        ``zuordnung.namenssuche`` und nicht die Rangfolge des Brokers.
        """
        return self._lauf(self._suche(begriffe))

    async def _suche(self, begriffe: list[str]) -> dict[str, list[RohSuchtreffer]]:
        api = self._verbinde()
        antworten = await self._viele_antworten(
            api, api.search, list(begriffe), ANTWORTFRIST
        )
        ergebnis: dict[str, list[RohSuchtreffer]] = {}
        for begriff, antwort in antworten.items():
            treffer = []
            for eintrag in (antwort or {}).get("results") or []:
                isin = (eintrag.get("isin") or "").strip()
                name = (eintrag.get("name") or "").strip()
                if not isin or not name:
                    continue
                treffer.append(RohSuchtreffer(
                    name=name, isin=isin,
                    laender=frozenset(
                        str(m.get("name")) for m in (eintrag.get("tags") or [])
                        if isinstance(m, dict) and m.get("type") == "country"
                        and m.get("name")
                    ),
                ))
            ergebnis[begriff] = treffer
        return ergebnis

    def stammdaten(self, isins: list[str]) -> dict[str, RohStammdaten]:
        """Stammdaten zu ISINs, die nicht im Depot liegen muessen."""
        return self._lauf(self._stammdaten(isins))

    async def _stammdaten(self, isins: list[str]) -> dict[str, RohStammdaten]:
        api = self._verbinde()
        antworten = await self._viele_antworten(
            api, api.instrument_details, list(isins), ANTWORTFRIST
        )
        ergebnis = {}
        for isin, antwort in antworten.items():
            if not antwort:
                continue
            merkmale = _klassifikation(antwort)
            ergebnis[isin] = RohStammdaten(
                isin=isin,
                name=(antwort.get("shortName") or antwort.get("name") or "").strip()
                     or None,
                sitzland=_sitzland(antwort),
                sektor=merkmale["sektor"],
                land=merkmale["land"],
                waehrung=(antwort.get("currency") or "").strip().upper() or None,
                klassifikationsquelle=merkmale["klassifikationsquelle"],
                marktkapitalisierung_eur=merkmale["marktkapitalisierung_eur"],
                wkn=merkmale["wkn"],
                ticker=merkmale["ticker"],
                beschreibung=merkmale["beschreibung"],
                indizes=merkmale["indizes"],
            )
        return ergebnis

    def dokumente(self, seit: date | None = None) -> list[RohDokument]:
        """Dokumente aus den Zeitleisten-Details.

        Die Zeitleiste selbst fuehrt keine Dokumente - sie stehen in den
        Details der einzelnen Ereignisse. Die werden fuer die Buchungen
        ohnehin geladen, deshalb faellt hier kein einziger zusaetzlicher Abruf
        an: was beim Holen der Stueckzahlen durch die Leitung kam, wird gleich
        mit ausgewertet.
        """
        if self._dokumente is None:
            self.transaktionen(seit)
        return self._dokumente or []


def _dokumente_aus_detail(
    ereignis_id: str, detail: dict, zeitpunkt: date | None, isin: str | None
) -> list[RohDokument]:
    """Liest die Dokumentverweise aus einem Zeitleisten-Detail.

    Die Adressen sind vorsignierte Links mit ablaufendem Token. Sie werden
    trotzdem abgelegt, weil ein abgelaufener Link immer noch sagt, dass es das
    Dokument gibt - und der naechste Abruf ihn erneuert. Die Kennung ist
    deshalb aus Ereignis und Titel gebildet und nicht aus der Adresse.
    """
    gefunden: list[RohDokument] = []
    for abschnitt in detail.get("sections") or []:
        if abschnitt.get("type") != "documents":
            continue
        for eintrag in abschnitt.get("data") or []:
            if not isinstance(eintrag, dict):
                continue
            titel = eintrag.get("title") or "ohne Titel"
            adresse = (eintrag.get("action") or {}).get("payload")
            gefunden.append(
                RohDokument(
                    dokument_id=f"{ereignis_id}-{titel}",
                    titel=titel,
                    datum=zeitpunkt,
                    isin=isin,
                    art=abschnitt.get("title") or "Dokument",
                    pfad=adresse if isinstance(adresse, str) else None,
                )
            )
    return gefunden
