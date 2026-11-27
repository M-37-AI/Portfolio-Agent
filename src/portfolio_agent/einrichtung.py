"""Einrichtung über die Oberfläche: Datenquelle, KI-Modell, Steuer, SEC-Kontakt.

Bisher stand alles in einer Datei außerhalb des Projekts, von Hand gepflegt,
und die Gerätekopplung lief im Terminal. Für jemanden, der den Agenten zum
ersten Mal startet, ist das eine Hürde. Diese Seite schreibt dieselbe Datei,
mit denselben Zeilen, und koppelt über denselben Weg wie das Terminal.

Regeln:

- **Telefonnummer und PIN werden nicht gespeichert.** Sie gehen direkt in die
  Kopplung und sind danach weg. Auf der Platte bleibt nur der
  Sitzungsschlüssel, so wie nach ``skripte/abruf.py --koppeln``.
- **Geheimes wird nur geschrieben, nie zurückgegeben.** Für API-Schlüssel und
  den SEC-Kontakt meldet die Seite nur "hinterlegt" oder "nicht hinterlegt".
- **Nur bekannte Zeilen.** Die Seite setzt eine feste Liste von Schlüsseln mit
  geprüften Werten. Alles andere in der Datei bleibt, wie es ist.
- **Demo-Betrieb** (``PORTFOLIO_AGENT_EINRICHTUNG_DEMO=ja``): Es wird nichts
  geschrieben und nichts an Trade Republic geschickt. Die Kopplung läuft zum
  Schein ab, damit sich die Einrichtung zeigen lässt, ohne echte Daten.
"""

from __future__ import annotations

import os
import queue
import re
import tempfile
import threading
import time
from datetime import datetime
from decimal import Decimal
from pathlib import Path

from .konfiguration import STANDARD_ENV_DATEI, _lade_env, konfiguration

JA = {"ja", "true", "1", "yes", "an"}

#: Schlüssel, die die Seite schreiben darf, und das Muster ihres Werts.
ERLAUBT: dict[str, str] = {
    "EINRICHTUNG_BESTAETIGT": r"ja",
    "DEPOT_QUELLE": r"trade_republic|csv",
    "KOMMENTAR_MODELL": r"(anthropic|ollama):[A-Za-z0-9._\-:/]{1,80}",
    "ANTHROPIC_API_KEY": r"[\x21-\x7e]{10,300}",
    "OPENROUTER_API_KEY": r"[\x21-\x7e]{10,300}",
    "OLLAMA_ADRESSE": r"https?://[A-Za-z0-9.\-]+(:\d{1,5})?/?",
    "KOMMENTAR_MIT_BETRAEGEN": r"ja|nein",
    "STEUER_VERANLAGUNG": r"einzel|zusammen",
    "STEUER_KIRCHENSTEUER": r"ja|nein",
    "STEUER_BUNDESLAND": r"BW|BY|BE|BB|HB|HH|HE|MV|NI|NW|RP|SL|SN|ST|SH|TH",
    "SEC_KONTAKT": r"[^\s=#\"'\\][^=#\"'\\\n\r]{1,60} [^\s@\"'\\]+@[^\s@\"'\\]+\.[A-Za-z]{2,}",
}
#: Werte, die die Seite nie zurückgibt.
GEHEIM = {"ANTHROPIC_API_KEY", "OPENROUTER_API_KEY", "SEC_KONTAKT"}

CSV_GRENZE = 5_000_000
ISIN = re.compile(r"[A-Z]{2}[A-Z0-9]{9}\d")

VORLAGEN = {
    "positionen": (
        "isin;bezeichnung;stueck;kurs;waehrung\n"
        "IE00B4L5Y983;iShares Core MSCI World UCITS ETF;25;98,40;EUR\n"
        "US0378331005;Apple;4;210,15;EUR\n"
        "DE0007164600;SAP;6;245,30;EUR\n"
    ),
    "buchungen": (
        "datum;art;isin;stueck;kurs;betrag_eur;gebuehren_eur\n"
        "15.01.2026;kauf;IE00B4L5Y983;25;90,00;-2250,00;1,00\n"
        "03.03.2026;kauf;US0378331005;4;195,50;-782,00;1,00\n"
        "12.05.2026;dividende;US0378331005;;;3,10;0\n"
    ),
}

#: Zustand im Demo-Betrieb: lebt nur im Speicher des Servers.
_DEMO: dict = {}


def ist_demo() -> bool:
    _lade_env()   # der Schalter steht in der .env, die sonst erst die Konfiguration laedt
    return os.environ.get("PORTFOLIO_AGENT_EINRICHTUNG_DEMO", "nein").strip().lower() in JA


def env_datei() -> Path:
    return Path(os.environ.get("PORTFOLIO_AGENT_ENV_DATEI", STANDARD_ENV_DATEI)).expanduser()


def _kurz(pfad: Path | str) -> str:
    text = str(pfad)
    heim = str(Path.home())
    return "~" + text[len(heim):] if text.startswith(heim) else text


def _wert(schluessel: str, vorgabe: str = "") -> str:
    """Wert einer Zeile. Im Demo-Betrieb nur das, was in der Demo gesetzt wurde."""
    if ist_demo():
        return str(_DEMO.get(schluessel, vorgabe))
    return os.environ.get(schluessel, vorgabe).strip()


# --- .env schreiben ----------------------------------------------------------

def _pruefe(werte: dict[str, str | None]) -> None:
    for schluessel, wert in werte.items():
        if schluessel not in ERLAUBT:
            raise ValueError(f"{schluessel} lässt sich hier nicht setzen.")
        if wert is not None and not re.fullmatch(ERLAUBT[schluessel], wert):
            raise ValueError(_fehlertext(schluessel))


def _fehlertext(schluessel: str) -> str:
    return {
        "SEC_KONTAKT": "Bitte Name und eine gültige E-Mail-Adresse angeben.",
        "ANTHROPIC_API_KEY": "Der API-Schlüssel sieht nicht vollständig aus.",
        "OPENROUTER_API_KEY": "Der OpenRouter-Schlüssel sieht nicht vollständig aus.",
        "OLLAMA_ADRESSE": "Die Ollama-Adresse muss mit http:// oder https:// beginnen.",
        "KOMMENTAR_MODELL": "Bitte ein Modell auswählen.",
    }.get(schluessel, f"Ungültiger Wert für {schluessel}.")


def _zeile(schluessel: str, wert: str) -> str:
    return f'{schluessel}="{wert}"' if re.search(r"\s", wert) else f"{schluessel}={wert}"


def setze_env(werte: dict[str, str | None]) -> None:
    """Setzt Zeilen in der .env. ``None`` entfernt eine Zeile.

    Andere Zeilen und Kommentare bleiben stehen. Geschrieben wird über eine
    Zwischendatei mit Rechten 600, dann ersetzt. Danach gilt der neue Stand
    sofort, ohne Neustart.
    """
    _pruefe(werte)
    if ist_demo():
        for schluessel, wert in werte.items():
            if wert is None:
                _DEMO.pop(schluessel, None)
            else:
                _DEMO[schluessel] = wert
        return

    pfad = env_datei()
    alt = pfad.read_text(encoding="utf-8").splitlines() if pfad.is_file() else []
    offen = dict(werte)
    erledigt: set[str] = set()
    neu: list[str] = []
    for zeile in alt:
        treffer = re.match(r"\s*(?:export\s+)?([A-Za-z_][A-Za-z0-9_]*)\s*=", zeile)
        name = treffer.group(1) if treffer else None
        if name in erledigt:
            continue                      # doppelte Zeile: nur eine bleibt
        if name in offen:
            wert = offen.pop(name)
            erledigt.add(name)
            if wert is not None:
                neu.append(_zeile(name, wert))
            continue
        neu.append(zeile)
    rest = {k: v for k, v in offen.items() if v is not None}
    if rest:
        marke = "# --- Über die Einrichtung im Dashboard gesetzt ---"
        if marke not in neu:
            if neu and neu[-1].strip():
                neu.append("")
            neu.append(marke)
        neu += [_zeile(k, v) for k, v in rest.items()]

    pfad.parent.mkdir(parents=True, exist_ok=True)
    griff, zwischen = tempfile.mkstemp(dir=pfad.parent, prefix=".env.")
    try:
        with os.fdopen(griff, "w", encoding="utf-8") as datei:
            datei.write("\n".join(neu) + "\n")
        os.chmod(zwischen, 0o600)
        os.replace(zwischen, pfad)
    except BaseException:
        Path(zwischen).unlink(missing_ok=True)
        raise

    for schluessel, wert in werte.items():
        if wert is None:
            os.environ.pop(schluessel, None)
        else:
            os.environ[schluessel] = wert
    konfiguration.cache_clear()


def speichere(werte: dict) -> None:
    """Werte aus der Seite: leer heißt bei Geheimem "behalten", sonst "entfernen"."""
    sauber: dict[str, str | None] = {}
    for schluessel, wert in (werte or {}).items():
        if wert is None:
            sauber[schluessel] = None
            continue
        wert = str(wert).strip()
        if not wert:
            if schluessel in GEHEIM:
                continue
            sauber[schluessel] = None
        else:
            sauber[schluessel] = wert
    if sauber:
        setze_env(sauber)


# --- Zustand -----------------------------------------------------------------

def _csv_ordner() -> Path:
    return konfiguration().daten_verzeichnis / "csv"


def _csv_stand() -> dict:
    if ist_demo():
        return dict(_DEMO.get("_csv") or {"positionen": 0, "buchungen": 0, "stand": None})
    try:
        ordner = _csv_ordner()
    except Exception:  # noqa: BLE001 - ohne Konfiguration gibt es auch keine Dateien
        return {"positionen": 0, "buchungen": 0, "stand": None}
    pos, buch = ordner / "positionen.csv", ordner / "buchungen.csv"
    if not pos.is_file():
        return {"positionen": 0, "buchungen": 0, "stand": None}
    try:
        from .abruf.csv_quelle import CSVQuelle
        quelle = CSVQuelle(pos, buch if buch.is_file() else None)
        n_pos, n_buch = len(quelle.positionen()), len(quelle.transaktionen())
    except Exception:  # noqa: BLE001
        n_pos, n_buch = 0, 0
    stand = datetime.fromtimestamp(pos.stat().st_mtime).strftime("%d.%m.%Y, %H:%M")
    return {"positionen": n_pos, "buchungen": n_buch, "stand": stand}


def _tr_gekoppelt() -> bool:
    if ist_demo():
        return bool(_DEMO.get("_tr"))
    try:
        datei = konfiguration().tr_sitzungsdatei
    except Exception:  # noqa: BLE001
        return False
    return datei.is_file() and datei.stat().st_size > 0


def _schnappschuesse() -> int | None:
    try:
        from .datenbank import eine_zeile
        zeile = eine_zeile("select count(*) as n from schnappschuss")
        return int(zeile["n"]) if zeile else 0
    except Exception:  # noqa: BLE001 - keine Datenbank ist eine Auskunft, kein Absturz
        return None


def bestaetigt() -> bool:
    return _wert("EINRICHTUNG_BESTAETIGT").lower() in JA


def erststart() -> bool:
    """Ob ``/`` auf die Einrichtung leiten soll: nie bestätigt und noch kein Stand."""
    if ist_demo() or bestaetigt():
        return False
    return _schnappschuesse() == 0


def zustand() -> dict:
    from .chat.treiber import programm

    gekoppelt = _tr_gekoppelt()
    csv = _csv_stand()
    quelle = _wert("DEPOT_QUELLE").lower() or ("trade_republic" if gekoppelt else "")
    bereit = (quelle == "trade_republic" and gekoppelt) or (quelle == "csv" and csv["positionen"] > 0)
    modell = _wert("KOMMENTAR_MODELL")
    anthropic = bool(_wert("ANTHROPIC_API_KEY"))
    openrouter = bool(_wert("OPENROUTER_API_KEY"))
    claude, codex = bool(programm("claude")), bool(programm("codex"))
    try:
        sitzung = _kurz(konfiguration().tr_sitzungsdatei)
    except Exception:  # noqa: BLE001
        sitzung = "~/.local/share/portfolio-agent/tr-sitzung"
    steuer = {
        "veranlagung": _wert("STEUER_VERANLAGUNG", "einzel").lower() or "einzel",
        "kirchensteuer": _wert("STEUER_KIRCHENSTEUER", "nein").lower() in JA,
        "bundesland": _wert("STEUER_BUNDESLAND").upper(),
        "gesetzt": bool(_wert("STEUER_VERANLAGUNG")),
    }
    sec = bool(_wert("SEC_KONTAKT"))
    staende = _schnappschuesse()

    if modell.startswith("anthropic:") and not anthropic:
        modell_text, modell_ok = "Claude gewählt, aber kein API-Schlüssel hinterlegt", "fehler"
    elif modell:
        art, _, name = modell.partition(":")
        modell_text = f"Claude über die Anthropic-API ({name})" if art == "anthropic" else f"Ollama, lokal ({name})"
        modell_ok = "ok"
    else:
        modell_text, modell_ok = "aus, keine Kommentare und kein Briefing", "leer"
    chat = [n for n, da in (("Claude Code", claude), ("Codex", codex), ("OpenRouter", openrouter)) if da]

    pruefung = [
        {"name": "Datenbank", "status": "ok" if staende is not None else "fehler",
         "text": (f"erreichbar, {staende} Depotstände" if staende else "erreichbar, noch leer")
         if staende is not None else "nicht erreichbar, bitte PostgreSQL starten"},
        {"name": "Datenquelle", "status": "ok" if bereit else "fehler",
         "text": ("Trade Republic, Gerät gekoppelt" if quelle == "trade_republic" and bereit else
                  f"CSV, {csv['positionen']} Positionen" if bereit else
                  "noch nicht eingerichtet")},
        {"name": "Kommentarmodell", "status": modell_ok, "text": modell_text},
        {"name": "Chat", "status": "ok" if chat else "leer",
         "text": ", ".join(chat) if chat else "kein Anbieter gefunden"},
        {"name": "Steuer", "status": "ok" if steuer["gesetzt"] else "leer",
         "text": ("zusammen veranlagt" if steuer["veranlagung"] == "zusammen" else "einzeln veranlagt")
         + (f", Kirchensteuer ({steuer['bundesland'] or 'Land fehlt'})" if steuer["kirchensteuer"] else ", ohne Kirchensteuer")},
        {"name": "SEC-Kontakt", "status": "ok" if sec else "leer",
         "text": "hinterlegt, Quartalszahlen von US-Firmen kommen" if sec else "aus, keine Quartalszahlen von der SEC"},
    ]
    return {
        "demo": ist_demo(),
        "datei": "~/.config/portfolio-agent/.env" if ist_demo() else _kurz(env_datei()),
        "bestaetigt": bestaetigt(),
        "quelle": quelle or None,
        "quelle_bereit": bereit,
        "tr": {"gekoppelt": gekoppelt, "sitzungsdatei": sitzung},
        "csv": csv,
        "ki": {
            "kommentar_modell": modell or None,
            "anthropic_schluessel": anthropic,
            "ollama_adresse": _wert("OLLAMA_ADRESSE", "http://127.0.0.1:11434") or "http://127.0.0.1:11434",
            "mit_betraegen": _wert("KOMMENTAR_MIT_BETRAEGEN", "nein").lower() in JA,
            "openrouter_schluessel": openrouter,
            "claude_code": claude,
            "codex": codex,
        },
        "steuer": steuer,
        "sec": {"gesetzt": sec},
        "schnappschuesse": staende,
        "pruefung": pruefung,
    }


def ollama_modelle() -> list[str]:
    """Modelle, die der lokale Ollama-Dienst kennt. Leer, wenn keiner läuft."""
    import httpx

    adresse = _wert("OLLAMA_ADRESSE", "http://127.0.0.1:11434") or "http://127.0.0.1:11434"
    try:
        antwort = httpx.get(adresse.rstrip("/") + "/api/tags", timeout=2.0)
        antwort.raise_for_status()
        return sorted(m["name"] for m in antwort.json().get("models", []) if m.get("name"))
    except Exception:  # noqa: BLE001
        return []


# --- CSV -------------------------------------------------------------------------

def _zahltext(wert: Decimal | None) -> str | None:
    return None if wert is None else format(wert.normalize(), "f")


def pruefe_csv(positionen: str, buchungen: str | None = None) -> dict:
    """Liest die Dateien so, wie der Abruf sie lesen wird, und meldet, was erkannt wurde."""
    from .abruf.csv_quelle import _SPALTEN_POSITION, _SPALTEN_TRANSAKTION, CSVQuelle, _lies

    if not positionen or not positionen.strip():
        raise ValueError("Die Positionsdatei ist leer.")
    if len(positionen) > CSV_GRENZE or len(buchungen or "") > CSV_GRENZE:
        raise ValueError("Die Datei ist zu groß (mehr als 5 MB).")
    with tempfile.TemporaryDirectory() as ordner:
        pos = Path(ordner) / "positionen.csv"
        pos.write_text(positionen, encoding="utf-8")
        buch = None
        if buchungen and buchungen.strip():
            buch = Path(ordner) / "buchungen.csv"
            buch.write_text(buchungen, encoding="utf-8")
        quelle = CSVQuelle(pos, buch)
        zeilen = _lies(pos, _SPALTEN_POSITION)
        erkannt_pos = list(zeilen[0].keys()) if zeilen else []
        liste = quelle.positionen()
        erkannt_buch: list[str] = []
        transaktionen = []
        if buch:
            zeilen_b = _lies(buch, _SPALTEN_TRANSAKTION)
            erkannt_buch = list(zeilen_b[0].keys()) if zeilen_b else []
            transaktionen = quelle.transaktionen()

    if not liste:
        raise ValueError("In der Positionsdatei steht keine Zeile mit ISIN.")
    warnungen = []
    falsch = [p.isin for p in liste if not ISIN.fullmatch(p.isin)]
    if falsch:
        warnungen.append(f"{len(falsch)} ISIN {'sieht' if len(falsch) == 1 else 'sehen'} ungültig aus: {', '.join(falsch[:5])}")
    ohne_wert = [p.isin for p in liste if p.wert_eur is None]
    if ohne_wert:
        warnungen.append("1 Position ohne Kurs und Wert. Sie zählt erst mit, wenn ein Kurs da ist." if len(ohne_wert) == 1 else
                         f"{len(ohne_wert)} Positionen ohne Kurs und Wert. Sie zählen erst mit, wenn ein Kurs da ist.")
    if "stueck" not in erkannt_pos:
        warnungen.append("Keine Spalte für die Stückzahl erkannt (stueck, anzahl, menge).")
    summe = sum((p.wert_eur for p in liste if p.wert_eur is not None), Decimal(0))
    return {
        "positionen": len(liste),
        "buchungen": len(transaktionen),
        "erkannt": {"positionen": erkannt_pos, "buchungen": erkannt_buch},
        "summe_eur": _zahltext(summe),
        "beispiel": [
            {"isin": p.isin, "bezeichnung": p.bezeichnung, "stueck": _zahltext(p.stueck),
             "kurs": _zahltext(p.kurs), "waehrung": p.waehrung, "wert_eur": _zahltext(p.wert_eur)}
            for p in liste[:8]
        ],
        "warnungen": warnungen,
    }


def speichere_csv(positionen: str, buchungen: str | None = None) -> dict:
    """Prüft, legt die Dateien ab und stellt die Datenquelle auf CSV."""
    ergebnis = pruefe_csv(positionen, buchungen)
    if ist_demo():
        _DEMO["_csv"] = {"positionen": ergebnis["positionen"], "buchungen": ergebnis["buchungen"],
                         "stand": datetime.now().strftime("%d.%m.%Y, %H:%M")}
        _DEMO["DEPOT_QUELLE"] = "csv"
        return ergebnis
    ordner = _csv_ordner()
    ordner.mkdir(parents=True, exist_ok=True)
    os.chmod(ordner, 0o700)
    for name, text in (("positionen.csv", positionen), ("buchungen.csv", buchungen)):
        ziel = ordner / name
        if text and text.strip():
            ziel.write_text(text, encoding="utf-8")
            os.chmod(ziel, 0o600)
        elif name == "buchungen.csv":
            ziel.unlink(missing_ok=True)   # keine alten Buchungen neben neuen Positionen
    setze_env({"DEPOT_QUELLE": "csv"})
    return ergebnis


# --- Gerätekopplung Trade Republic --------------------------------------------

def _frist(sekunden) -> float | None:
    try:
        return time.time() + float(sekunden)
    except (TypeError, ValueError):
        return None


def saubere_nummer(nummer: str) -> str:
    nummer = re.sub(r"[\s\-/().]", "", nummer or "")
    if nummer.startswith("00"):
        nummer = "+" + nummer[2:]
    return nummer


class Kopplung:
    """Die Gerätekopplung als Ablauf mit Zustand, für die Seite.

    Die Kopplung selbst ist ``TradeRepublicQuelle.koppeln`` - dieselbe wie im
    Terminal, samt der Prüfung, dass die gespeicherte Sitzung trägt. Hier läuft
    sie in einem Nebenfaden; statt ``print`` und ``input`` gibt es Phasen, die
    die Seite abfragt, und einen Briefkasten für den Code.

    Phasen: bereit, verbinde, app (in der App bestätigen), code (Code eingeben),
    pruefe, fertig, fehler.
    """

    def __init__(self, fabrik=None) -> None:
        self._fabrik = fabrik
        self._schloss = threading.Lock()
        self._lauf = 0
        self._stand: dict = {"phase": "bereit"}
        self._codes: queue.Queue = queue.Queue()

    def stand(self) -> dict:
        with self._schloss:
            stand = dict(self._stand)
        if stand.get("bis"):
            stand["rest"] = max(0, int(stand["bis"] - time.time()))
        stand.pop("bis", None)
        return stand

    def _setze(self, lauf: int, **stand) -> None:
        with self._schloss:
            if lauf == self._lauf:          # ein abgebrochener Lauf meldet nichts mehr
                self._stand = stand

    def abbrechen(self) -> None:
        with self._schloss:
            self._lauf += 1
            self._stand = {"phase": "bereit"}

    def starten(self, nummer: str, pin: str) -> None:
        from .abruf.trade_republic import vollstaendige_nummer

        nummer = saubere_nummer(nummer)
        if not vollstaendige_nummer(nummer):
            raise ValueError("Bitte die ganze Nummer mit Ländervorwahl eingeben, etwa +49 170 1234567.")
        if not re.fullmatch(r"\d{4}", pin or ""):
            raise ValueError("Die PIN hat vier Ziffern.")
        with self._schloss:
            if self._stand.get("phase") in {"verbinde", "app", "code", "pruefe"}:
                raise ValueError("Eine Kopplung läuft bereits.")
            self._lauf += 1
            lauf = self._lauf
            self._stand = {"phase": "verbinde"}
            self._codes = queue.Queue()
        ziel, argumente = (self._demo, (lauf,)) if ist_demo() else (self._echt, (lauf, nummer, pin))
        threading.Thread(target=ziel, args=argumente, daemon=True, name="tr-kopplung").start()

    def code(self, code: str) -> None:
        code = re.sub(r"\s", "", code or "")
        if not re.fullmatch(r"\d{4,8}", code):
            raise ValueError("Der Code besteht aus Ziffern.")
        with self._schloss:
            if self._stand.get("phase") != "code":
                raise ValueError("Gerade wird kein Code erwartet.")
        self._codes.put(code)

    def _demo(self, lauf: int) -> None:
        time.sleep(1.5)
        self._setze(lauf, phase="app", bis=_frist(60))
        time.sleep(6)
        with self._schloss:
            if lauf != self._lauf:
                return
        _DEMO["_tr"] = True
        _DEMO["DEPOT_QUELLE"] = "trade_republic"
        self._setze(lauf, phase="fertig")

    def _echt(self, lauf: int, nummer: str, pin: str) -> None:
        quelle = None

        def bei_schritt(schritt: str, **angaben) -> None:
            if schritt == "app":
                self._setze(lauf, phase="app", bis=_frist(angaben.get("frist")))
            elif schritt == "code":
                self._setze(lauf, phase="code", art=angaben.get("art") or "app",
                            bis=_frist(angaben.get("frist")))

        def code_holen() -> str:
            try:
                code = self._codes.get(timeout=300)
            except queue.Empty:
                raise RuntimeError("Kein Code eingegangen. Die Kopplung ist abgelaufen, bitte neu starten.") from None
            self._setze(lauf, phase="pruefe")
            return code

        try:
            if self._fabrik is not None:
                fabrik = self._fabrik
            else:
                from .abruf.trade_republic import TradeRepublicQuelle as fabrik
            konf = konfiguration()
            quelle = fabrik(nummer, pin, konf.tr_sitzungsdatei, konf.tr_login_v2)
            quelle.koppeln(bei_schritt=bei_schritt, code_holen=code_holen)
            with self._schloss:
                abgebrochen = lauf != self._lauf
            if not abgebrochen:
                setze_env({"DEPOT_QUELLE": "trade_republic"})
            self._setze(lauf, phase="fertig")
        except Exception as fehler:  # noqa: BLE001 - jede Ursache gehört auf die Seite
            text = str(fehler).strip().splitlines()[0] if str(fehler).strip() else type(fehler).__name__
            for geheim in (pin, nummer):
                if geheim:
                    text = text.replace(geheim, "…")
            self._setze(lauf, phase="fehler", fehler=text[:400])
        finally:
            if quelle is not None:
                quelle._pin = None              # noqa: SLF001 - nicht länger als nötig im Speicher
                quelle._telefonnummer = None    # noqa: SLF001
                schliessen = getattr(quelle, "schliessen", None)
                if schliessen:
                    try:
                        schliessen()
                    except Exception:  # noqa: BLE001, S110
                        pass


KOPPLUNG = Kopplung()
