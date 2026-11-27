"""Konfiguration aus der Umgebung.

Zugangsdaten gehoeren nicht ins Verzeichnis des Projekts. Gelesen wird deshalb
aus ~/.config/portfolio-agent/.env; der Pfad laesst sich ueber
PORTFOLIO_AGENT_ENV_DATEI umbiegen. Eine .env im Projekt wird bewusst nicht
gesucht - was nicht gefunden wird, kann auch nicht versehentlich eingecheckt
werden.
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

from dotenv import load_dotenv

STANDARD_ENV_DATEI = Path.home() / ".config" / "portfolio-agent" / ".env"


def _lade_env() -> None:
    pfad = Path(os.environ.get("PORTFOLIO_AGENT_ENV_DATEI", STANDARD_ENV_DATEI))
    if pfad.is_file():
        load_dotenv(pfad, override=False)


@dataclass(frozen=True)
class Konfiguration:
    umgebung: str
    datenbank_url: str
    daten_verzeichnis: Path
    abzug_verzeichnis: Path
    tr_telefonnummer: str | None
    tr_pin: str | None
    tr_sitzungsdatei: Path
    tr_login_v2: bool
    zeitzone: str
    #: Kontakt fuer den User-Agent bei der SEC. None heisst: dort wird nicht
    #: angeklopft. Eine Adresse wird nicht erfunden und nicht ungefragt gesetzt.
    sec_kontakt: str | None
    #: Welches Sprachmodell die Kommentare schreibt ("anthropic:claude-sonnet-5",
    #: "ollama:llama3.1"). None: keine Kommentare, und die Seite sagt es.
    kommentar_modell: str | None
    anthropic_api_key: str | None
    ollama_adresse: str
    #: Ob Betraege in Euro an das Modell gehen. Vorgabe nein: Gewichte in
    #: Prozent tragen dieselbe Auskunft und verraten die Depotgroesse nicht.
    kommentar_mit_betraegen: bool
    #: Ob der naechtliche Lauf das Briefing gleich mitschreibt. Vorgabe nein,
    #: und zwar auch dann, wenn ein Modell eingerichtet ist: wer den Knopf
    #: drueckt, schickt die Schlagzeilen bewusst weg. Ein Dienst, der es jede
    #: Nacht unbeaufsichtigt tut, ist eine zweite Entscheidung.
    briefing_im_tageslauf: bool
    #: Woher die Depotdaten kommen: "trade_republic" (Vorgabe) oder "csv"
    #: (Dateien unter <daten>/csv, hochgeladen in der Einrichtung).
    depot_quelle: str = "trade_republic"

    @property
    def ist_betrieb(self) -> bool:
        return self.umgebung == "betrieb"


@lru_cache(maxsize=1)
def konfiguration() -> Konfiguration:
    _lade_env()
    umgebung = os.environ.get("PORTFOLIO_AGENT_UMGEBUNG", "entwicklung").lower()

    # Entwicklung und Betrieb liegen in getrennten Datenbanken. Ein Seed-Lauf
    # darf niemals in die Betriebsdaten greifen, deshalb die Trennung ueber die
    # Umgebungsvariable statt ueber ein Kommandozeilenflag.
    schluessel = (
        "DATENBANK_URL_BETRIEB" if umgebung == "betrieb" else "DATENBANK_URL_ENTWICKLUNG"
    )
    url = os.environ.get(schluessel) or os.environ.get("DATENBANK_URL")
    if not url:
        raise RuntimeError(
            f"{schluessel} ist nicht gesetzt. Siehe .env.example; die Datei "
            f"gehoert nach {STANDARD_ENV_DATEI}."
        )

    basis = Path(
        os.environ.get("PORTFOLIO_AGENT_DATEN", Path.home() / ".local/share/portfolio-agent")
    ).expanduser()

    return Konfiguration(
        umgebung=umgebung,
        datenbank_url=url,
        daten_verzeichnis=basis,
        abzug_verzeichnis=Path(
            os.environ.get("PORTFOLIO_AGENT_ABZUG", basis / "abzug")
        ).expanduser(),
        tr_telefonnummer=os.environ.get("TR_TELEFONNUMMER"),
        tr_pin=os.environ.get("TR_PIN"),
        tr_sitzungsdatei=Path(
            os.environ.get("TR_SITZUNGSDATEI", basis / "tr-sitzung")
        ).expanduser(),
        # Der v2-Anmeldeweg ist die Vorgabe, weil er ohne WAF-Token und damit
        # ohne Playwright auskommt. Der Schalter bleibt, falls Trade Republic
        # ihn wieder abschaltet - dann braucht der alte Weg Playwright.
        tr_login_v2=os.environ.get("TR_LOGIN_V2", "ja").lower()
        not in {"nein", "false", "0"},
        zeitzone=os.environ.get("PORTFOLIO_AGENT_ZEITZONE", "Europe/Berlin"),
        sec_kontakt=(os.environ.get("SEC_KONTAKT") or "").strip() or None,
        kommentar_modell=(os.environ.get("KOMMENTAR_MODELL") or "").strip() or None,
        anthropic_api_key=(os.environ.get("ANTHROPIC_API_KEY") or "").strip() or None,
        ollama_adresse=os.environ.get("OLLAMA_ADRESSE", "http://127.0.0.1:11434"),
        kommentar_mit_betraegen=os.environ.get("KOMMENTAR_MIT_BETRAEGEN", "nein").lower()
        in {"ja", "true", "1"},
        briefing_im_tageslauf=os.environ.get("BRIEFING_IM_TAGESLAUF", "nein").lower()
        in {"ja", "true", "1"},
        depot_quelle="csv" if os.environ.get("DEPOT_QUELLE", "").strip().lower() == "csv"
        else "trade_republic",
    )
