"""Der taegliche Abruf: aus einer Depotquelle wird ein Tagesschnappschuss.

Der Zustand ist ein Schnappschuss pro Tag, kein Live-Durchgriff. Ein Modell,
das in einer Analyse zwanzig Werkzeugaufrufe macht, darf nicht zwanzigmal beim
Broker anklopfen. Nebeneffekt: der Server bleibt benutzbar, wenn die
Schnittstelle sich dreht - dann sind die Zahlen eben von gestern, was bei einem
Depot vollkommen reicht.

Der Lauf ist wiederholbar: ein zweiter Lauf am selben Tag ueberschreibt den
Schnappschuss, statt einen zweiten anzulegen.
"""

from __future__ import annotations

import logging
import re
import time
from dataclasses import dataclass, field
from datetime import date, timedelta
from decimal import Decimal

import httpx

from ..datenbank import verbindung
from ..zuordnung import FirmenIndex, Zuordnungsart, ordne_zu, stammform
from ..zuordnung.namenssuche import (
    HOECHSTZAHL_ANFRAGEN, Kandidat, Namenstreffer, anfragen, waehle,
)
from .emittenten import Leseproblem, lies
from .quelle import Depotquelle, Nachrichtenauftrag, Nachrichtenquelle, Namensquelle
from ..finanzen.edgar import Firmensuche, cik_treffer

protokoll = logging.getLogger(__name__)

_UNSAUBER = re.compile(r"[^a-z0-9]+")


@dataclass
class Laufergebnis:
    stichtag: date
    schnappschuss_id: int | None = None
    positionen: int = 0
    transaktionen: int = 0
    kurse: int = 0
    dokumente: int = 0
    kurspunkte: int = 0
    nachrichten: int = 0
    ereignisse: int = 0
    kennzahlen: int = 0
    abschluesse: int = 0
    ciks_gefunden: int = 0
    fondsbestaende: dict[str, int] = field(default_factory=dict)
    #: Firmen aus Fondsbestaenden, denen ueber die Namenssuche eine ISIN
    #: zugeordnet werden konnte - und wie viele offen blieben.
    namen_zugeordnet: int = 0
    namen_offen: int = 0
    neue_firmen: list[str] = field(default_factory=list)
    warnungen: list[str] = field(default_factory=list)

    @property
    def erfolgreich(self) -> bool:
        return self.schnappschuss_id is not None


def _firmen_id_aus(name: str) -> str:
    kern = _UNSAUBER.sub("_", stammform(name).lower()).strip("_")
    return kern[:60] or "unbenannt"


def _protokolliere(zeiger, schritt: str, quelle: str, status: str,
                   meldung: str = "", zeilen: int | None = None,
                   dauer_ms: int | None = None) -> None:
    zeiger.execute(
        "insert into abruf_protokoll (schritt, quelle, status, meldung, zeilen, dauer_ms) "
        "values (%s, %s, %s, %s, %s, %s)",
        (schritt, quelle, status, meldung[:2000], zeilen, dauer_ms),
    )


def fuehre_abruf_aus(
    quelle: Depotquelle,
    stichtag: date | None = None,
    transaktionen_seit: date | None = None,
    mit_fondsbestaenden: bool = True,
) -> Laufergebnis:
    """Holt alles ab und schreibt es in die eigenen Tabellen."""
    tag = stichtag or date.today()
    ergebnis = Laufergebnis(stichtag=tag)

    with verbindung() as verb, verb.cursor() as zeiger:
        _positionen(zeiger, quelle, tag, ergebnis)
        verb.commit()

        _transaktionen(zeiger, quelle, transaktionen_seit, ergebnis)
        verb.commit()

        _kurse(zeiger, quelle, tag, ergebnis)
        _dokumente(zeiger, quelle, transaktionen_seit, ergebnis)
        verb.commit()

        _nachrichten_und_termine(zeiger, quelle, ergebnis)
        verb.commit()

        _kennzahlen(zeiger, quelle, ergebnis)
        verb.commit()

        _kurshistorie(zeiger, quelle, ergebnis)
        verb.commit()

    if mit_fondsbestaenden:
        hole_fondsbestaende(tag, ergebnis)
        # Erst nach den Bestandsdateien: vorher gibt es die Firmen noch nicht,
        # denen hier eine ISIN gesucht wird. Die Suche laeuft einmal je Firma,
        # die Stammdaten dagegen bei jedem Lauf - eine ISIN aendert sich nicht,
        # eine Marktkapitalisierung taeglich.
        ordne_namen_zu(quelle, ergebnis)
        hole_stammdaten_nach(quelle, ergebnis)

    return ergebnis


def _positionen(zeiger, quelle: Depotquelle, tag: date, ergebnis: Laufergebnis) -> None:
    begonnen = time.monotonic()
    try:
        positionen = quelle.positionen()
    except Exception as fehler:  # noqa: BLE001
        _protokolliere(zeiger, "positionen", quelle.schluessel, "fehler", str(fehler))
        ergebnis.warnungen.append(f"Positionen nicht abrufbar: {fehler}")
        return

    zeiger.execute(
        """
        insert into schnappschuss (stichtag, quelle, vollstaendig, meldung)
        values (%s, %s, true, %s)
        on conflict (stichtag, quelle) do update
            set erzeugt_am = now(), vollstaendig = true, meldung = excluded.meldung
        returning schnappschuss_id
        """,
        (tag, quelle.schluessel, f"{len(positionen)} Positionen"),
    )
    schnappschuss_id = zeiger.fetchone()["schnappschuss_id"]
    ergebnis.schnappschuss_id = schnappschuss_id
    # Ein zweiter Lauf am selben Tag ersetzt den Bestand, statt ihn zu ergaenzen.
    zeiger.execute("delete from bestand where schnappschuss_id = %s", (schnappschuss_id,))

    index = _index(zeiger)
    for position in positionen:
        if position.wert_eur is None:
            ergebnis.warnungen.append(
                f"{position.isin}: kein Kurs geliefert, Position ohne Wert "
                "uebersprungen"
            )
            continue

        _sichere_wertpapier(zeiger, position, index, ergebnis)
        zeiger.execute(
            """
            insert into bestand (schnappschuss_id, isin, rohtext_name, stueck,
                                 kurs, waehrung, wert_eur)
            values (%s, %s, %s, %s, %s, %s, %s)
            on conflict (schnappschuss_id, isin) do update
                set stueck = excluded.stueck, kurs = excluded.kurs,
                    wert_eur = excluded.wert_eur
            """,
            (schnappschuss_id, position.isin, position.bezeichnung, position.stueck,
             position.kurs, position.waehrung, position.wert_eur),
        )
        ergebnis.positionen += 1

    _protokolliere(zeiger, "positionen", quelle.schluessel, "ok",
                   f"{ergebnis.positionen} Positionen", ergebnis.positionen,
                   int((time.monotonic() - begonnen) * 1000))


def _index(zeiger) -> FirmenIndex:
    from ..speicher import firmenindex

    return firmenindex()


def _sichere_wertpapier(zeiger, position, index: FirmenIndex, ergebnis: Laufergebnis) -> None:
    """Legt Stammdaten an, soweit sie aus dem Abruf hervorgehen.

    Bei Direktbestaenden wird eine Firma angelegt, wenn die Zuordnung gar
    nichts findet: ISIN und Name des Brokers sind dann die kanonische Auskunft
    ueber ein Papier, das der Index noch nicht kennt, und ein neuer Eintrag
    kann nichts falsch zusammenfuehren.

    Aus Fondsbestaenden werden bewusst keine Firmen angelegt. Ein Weltfonds
    haelt anderthalbtausend Namen; automatisch angelegt wuerden daraus
    anderthalbtausend Beinahe-Dubletten, die jede kuenftige Zuordnung
    verschlechtern.
    """
    zeiger.execute("select isin, firmen_id, art from wertpapier where isin = %s",
                   (position.isin,))
    vorhanden = zeiger.fetchone()
    if vorhanden and vorhanden["firmen_id"]:
        # Stammdaten stehen, aber Sektor und Land koennen inzwischen
        # dazugekommen sein - die Klassifikation wird deshalb auch dann
        # nachgezogen, wenn sonst nichts mehr zu tun ist.
        _klassifikation_sichern(zeiger, vorhanden["firmen_id"], position)
        _fondszusatz(zeiger, position, ergebnis)
        return

    art = _art_aus(position)
    firmen_id = None

    if art == "aktie":
        zuordnung = ordne_zu(position.bezeichnung, index, position.isin)
        if zuordnung.firmen_id and zuordnung.art in (
            Zuordnungsart.ISIN, Zuordnungsart.NAME_EXAKT
        ):
            firmen_id = zuordnung.firmen_id
        elif zuordnung.art is Zuordnungsart.UNBEKANNT:
            firmen_id = _lege_firma_an(zeiger, position, ergebnis)
        elif zuordnung.firmen_id:
            # Gekuerzt oder unscharf: verwendet, aber vermerkt. Eine falsche
            # Zusammenfuehrung auf Firmenebene ist teurer als eine fehlende.
            firmen_id = zuordnung.firmen_id
            ergebnis.warnungen.append(
                f"{position.isin} ({position.bezeichnung}) wurde per "
                f"{zuordnung.art.value} auf {zuordnung.firmen_id} gelegt - "
                "pruefen und als Alias festschreiben"
            )

    if vorhanden:
        # coalesce: was von Hand eingetragen wurde, bleibt stehen. Der Broker
        # ergaenzt nur, was noch fehlt - sonst ueberschriebe der naechtliche
        # Lauf jede Korrektur.
        zeiger.execute(
            """
            update wertpapier set
                name = %(name)s,
                waehrung = coalesce(waehrung, %(waehrung)s),
                firmen_id = coalesce(%(firmen_id)s, firmen_id),
                emittent = coalesce(emittent, %(emittent)s),
                index_name = coalesce(index_name, %(index_name)s),
                replikationsart = case
                    when replikationsart is null or replikationsart = 'unbekannt'
                    then coalesce(%(replikationsart)s, replikationsart)
                    else replikationsart end,
                teilfreistellung_art = case
                    when teilfreistellung_art is null or teilfreistellung_art = 'keine'
                    then coalesce(%(teilfreistellung)s, teilfreistellung_art)
                    else teilfreistellung_art end
            where isin = %(isin)s
            """,
            {"name": position.bezeichnung, "waehrung": position.waehrung,
             "firmen_id": firmen_id, "isin": position.isin,
             "emittent": position.emittent, "index_name": position.index_name,
             "replikationsart": position.replikationsart,
             "teilfreistellung": position.teilfreistellung_art},
        )
        _fondszusatz(zeiger, position, ergebnis)
        _klassifikation_sichern(zeiger, vorhanden["firmen_id"] or firmen_id, position)
        return

    zeiger.execute(
        """
        insert into wertpapier (isin, name, art, waehrung, replikationsart,
                                index_name, teilfreistellung_art, emittent,
                                firmen_id, notiz)
        values (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
        on conflict (isin) do nothing
        """,
        (position.isin, position.bezeichnung, art, position.waehrung,
         (position.replikationsart or "unbekannt") if art == "fonds" else None,
         position.index_name,
         position.teilfreistellung_art or ("aktienfonds" if art == "fonds" else "keine"),
         position.emittent,
         firmen_id,
         "aus Abruf angelegt"),
    )
    _fondszusatz(zeiger, position, ergebnis)
    _klassifikation_sichern(zeiger, firmen_id, position)

    if art == "fonds":
        fehlt = []
        if not position.emittent:
            fehlt.append("Emittent")
        if (position.replikationsart or "unbekannt") == "unbekannt":
            fehlt.append("Replikationsart")
        # Die Bestandsquelle liefert kein Broker: sie ist die Adresse der
        # taeglichen CSV beim Emittenten und laesst sich aus der ISIN nicht
        # herleiten.
        fehlt.append("Bestandsquelle")
        ergebnis.warnungen.append(
            f"{position.isin} ({position.bezeichnung}) ist neu als Fonds "
            f"angelegt. Es fehlt noch: {', '.join(fehlt)}. Ohne Bestandsquelle "
            "ist der Fonds nicht durchschaubar und erscheint als nicht "
            "aufgeloest."
        )


def _klassifikation_sichern(zeiger, firmen_id: str, position) -> None:
    """Uebernimmt Sektor und Land des Brokers, wo noch nichts hinterlegt ist.

    coalesce: eine von Hand gepflegte Klassifikation bleibt stehen. Der Broker
    ergaenzt nur, was fehlt.

    **Eine Ausnahme: die Bestandsdatei weicht.** Wo bisher eine Angabe aus
    einer Fonds-Bestandsdatei stand, gewinnt der Broker. Nicht weil er
    genauer waere, sondern weil sonst zwei Benennungen in einer Achse landen:
    iShares schreibt "IT", der Broker "Internet & Software" - und beides
    nebeneinander zerlegt einen Sektor in zwei Zeilen, die sich nicht addieren
    lassen. Von zwei Benennungen ist die durchgaengige die richtige, und
    durchgaengig ist die des Brokers, weil sie fuer alle Firmen zu haben ist.
    """
    if not firmen_id or not (position.sektor or position.land
                             or position.marktkapitalisierung_eur):
        return
    zeiger.execute(
        """
        insert into klassifikation
            (firmen_id, sektor, land, waehrung, quelle, stand,
             marktkapitalisierung_eur, wkn, ticker, beschreibung,
             stand_kapitalisierung)
        values (%s, %s, %s, %s, %s, current_date, %s, %s, %s, %s, current_date)
        on conflict (firmen_id) do update set
            sektor   = case when klassifikation.quelle = 'Bestandsdatei'
                       then coalesce(excluded.sektor, klassifikation.sektor)
                       else coalesce(klassifikation.sektor, excluded.sektor) end,
            land     = case when klassifikation.quelle = 'Bestandsdatei'
                       then coalesce(excluded.land, klassifikation.land)
                       else coalesce(klassifikation.land, excluded.land) end,
            waehrung = coalesce(klassifikation.waehrung, excluded.waehrung),
            quelle   = case when klassifikation.quelle = 'Bestandsdatei'
                            and excluded.sektor is not null
                       then excluded.quelle
                       else coalesce(klassifikation.quelle, excluded.quelle) end,
            wkn      = coalesce(klassifikation.wkn, excluded.wkn),
            ticker   = coalesce(klassifikation.ticker, excluded.ticker),
            beschreibung = coalesce(excluded.beschreibung, klassifikation.beschreibung),
            -- Die Marktkapitalisierung aendert sich taeglich; sie wird
            -- ueberschrieben, nicht ergaenzt, und traegt ihren Stand mit.
            marktkapitalisierung_eur = coalesce(
                excluded.marktkapitalisierung_eur,
                klassifikation.marktkapitalisierung_eur),
            stand_kapitalisierung = case
                when excluded.marktkapitalisierung_eur is not null
                then current_date else klassifikation.stand_kapitalisierung end
        """,
        (firmen_id, position.sektor, position.land, position.waehrung,
         position.klassifikationsquelle, position.marktkapitalisierung_eur,
         position.wkn, position.ticker, position.beschreibung),
    )

    for index_id, index_name in position.indizes:
        zeiger.execute(
            "insert into firma_index (firmen_id, index_id, index_name, quelle, stand) "
            "values (%s, %s, %s, 'Trade Republic', current_date) "
            "on conflict (firmen_id, index_id) do update set stand = current_date",
            (firmen_id, index_id, index_name),
        )


def _fondszusatz(zeiger, position, ergebnis: Laufergebnis) -> None:
    """Schreibt TER und Basisinformationsblatt weg, soweit die Quelle sie kennt.

    Die TER stammt hier vom Broker. Das Basisinformationsblatt ist die
    belastbarere Quelle - deshalb wird sein Link als Dokument abgelegt, damit
    das Modell die Angabe nachlesen kann, statt sie zu glauben.
    """
    if position.ter is not None:
        zeiger.execute(
            """
            insert into fondskosten (isin, ter, stand, quelle)
            values (%s, %s, current_date, 'Broker-Stammdaten')
            on conflict (isin) do update set
                ter = coalesce(fondskosten.ter, excluded.ter),
                stand = excluded.stand
            """,
            (position.isin, position.ter),
        )

    if position.bib_url:
        zeiger.execute(
            """
            insert into dokument (dokument_id, isin, art, titel, pfad, quelle)
            values (%s, %s, 'Basisinformationsblatt', %s, %s, 'broker')
            on conflict (dokument_id) do nothing
            """,
            (f"bib-{position.isin}", position.isin,
             f"Basisinformationsblatt {position.bezeichnung}", position.bib_url),
        )


def _art_aus(position) -> str:
    kennung = (position.art or "").lower()
    if kennung in {"fund", "etf", "fonds"}:
        return "fonds"
    if kennung in {"bond", "anleihe"}:
        return "anleihe"
    if kennung in {"stock", "aktie", "share"}:
        return "aktie"
    # Ohne Auskunft des Brokers entscheidet die ISIN-Herkunft: Fondsdomizile
    # sind fast immer IE oder LU.
    if position.isin[:2] in {"IE", "LU"}:
        return "fonds"
    return "aktie"


def _lege_firma_an(zeiger, position, ergebnis: Laufergebnis) -> str:
    firmen_id = _firmen_id_aus(position.bezeichnung)
    zeiger.execute("select firmen_id from firma where firmen_id = %s", (firmen_id,))
    if zeiger.fetchone():
        firmen_id = f"{firmen_id}_{position.isin[-4:].lower()}"

    zeiger.execute(
        "insert into firma (firmen_id, name, stammform, notiz) values (%s, %s, %s, %s) "
        "on conflict (firmen_id) do nothing",
        (firmen_id, position.bezeichnung, stammform(position.bezeichnung),
         "aus Direktbestand angelegt"),
    )
    zeiger.execute(
        "insert into firma_isin (isin, firmen_id, quelle) values (%s, %s, 'abruf') "
        "on conflict (isin) do nothing",
        (position.isin, firmen_id),
    )
    ergebnis.neue_firmen.append(f"{firmen_id} ({position.bezeichnung})")
    return firmen_id


def _transaktionen(zeiger, quelle: Depotquelle, seit: date | None,
                   ergebnis: Laufergebnis) -> None:
    begonnen = time.monotonic()
    try:
        posten = quelle.transaktionen(seit)
    except Exception as fehler:  # noqa: BLE001
        _protokolliere(zeiger, "transaktionen", quelle.schluessel, "fehler", str(fehler))
        ergebnis.warnungen.append(f"Transaktionen nicht abrufbar: {fehler}")
        return

    for eintrag in posten:
        # Die Broker-Kennung macht den Lauf wiederholbar: ein zweiter Abruf
        # legt dieselbe Buchung nicht erneut an.
        zeiger.execute(
            """
            insert into transaktion (transaktion_id, isin, datum, art, stueck, kurs,
                                     betrag_eur, gebuehren_eur, steuern_eur,
                                     waehrung, rohtext, quelle)
            values (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
            on conflict (transaktion_id) do update
                -- Alle abgeleiteten Felder werden nachgezogen, nicht nur die
                -- Betraege: ein verbesserter Parser muss auf den bereits
                -- gespeicherten Buchungen wirken koennen, sonst bliebe die
                -- Historie auf dem Stand des ersten Abrufs stehen.
                set isin = coalesce(excluded.isin, transaktion.isin),
                    art = excluded.art,
                    stueck = coalesce(excluded.stueck, transaktion.stueck),
                    kurs = coalesce(excluded.kurs, transaktion.kurs),
                    betrag_eur = excluded.betrag_eur,
                    gebuehren_eur = excluded.gebuehren_eur,
                    steuern_eur = excluded.steuern_eur,
                    rohtext = excluded.rohtext
            """,
            (eintrag.transaktion_id, eintrag.isin, eintrag.datum, eintrag.art,
             eintrag.stueck, eintrag.kurs, eintrag.betrag_eur, eintrag.gebuehren_eur,
             eintrag.steuern_eur, eintrag.waehrung, eintrag.rohtext[:4000],
             quelle.schluessel),
        )
        ergebnis.transaktionen += 1

    _protokolliere(zeiger, "transaktionen", quelle.schluessel, "ok",
                   f"{ergebnis.transaktionen} Buchungen", ergebnis.transaktionen,
                   int((time.monotonic() - begonnen) * 1000))


def _kurse(zeiger, quelle: Depotquelle, tag: date, ergebnis: Laufergebnis) -> None:
    zeiger.execute(
        "select distinct isin from bestand where schnappschuss_id = %s",
        (ergebnis.schnappschuss_id,),
    )
    isins = [z["isin"] for z in zeiger.fetchall()]
    if not isins:
        return

    try:
        kurse = quelle.kurse(isins)
    except Exception as fehler:  # noqa: BLE001
        _protokolliere(zeiger, "kurse", quelle.schluessel, "fehler", str(fehler))
        ergebnis.warnungen.append(f"Kurse nicht abrufbar: {fehler}")
        return

    for kurs in kurse:
        zeiger.execute(
            "insert into kurs (isin, datum, kurs, waehrung, quelle) "
            "values (%s, %s, %s, %s, %s) "
            "on conflict (isin, datum) do update set kurs = excluded.kurs",
            (kurs.isin, kurs.datum, kurs.kurs, kurs.waehrung, quelle.schluessel),
        )
        ergebnis.kurse += 1

    _protokolliere(zeiger, "kurse", quelle.schluessel, "ok",
                   f"{ergebnis.kurse} Kurse", ergebnis.kurse)


def _dokumente(zeiger, quelle: Depotquelle, seit: date | None,
               ergebnis: Laufergebnis) -> None:
    try:
        dokumente = quelle.dokumente(seit)
    except Exception as fehler:  # noqa: BLE001
        _protokolliere(zeiger, "dokumente", quelle.schluessel, "fehler", str(fehler))
        ergebnis.warnungen.append(f"Dokumente nicht abrufbar: {fehler}")
        return

    for dokument in dokumente:
        if not dokument.dokument_id:
            continue
        zeiger.execute(
            """
            insert into dokument (dokument_id, isin, datum, art, titel, pfad, quelle)
            values (%s, %s, %s, %s, %s, %s, %s)
            on conflict (dokument_id) do update set
                -- Die Adressen laufen ab; der naechste Abruf erneuert sie.
                pfad = excluded.pfad, abgerufen_am = now()
            """,
            (dokument.dokument_id, dokument.isin, dokument.datum, dokument.art,
             dokument.titel, dokument.pfad, quelle.schluessel),
        )
        ergebnis.dokumente += 1

    _protokolliere(zeiger, "dokumente", quelle.schluessel, "ok",
                   f"{ergebnis.dokumente} Dokumente", ergebnis.dokumente)


def _schreibe_zeilen(zeiger, fonds_isin: str, tag: date, zeilen, index: FirmenIndex) -> None:
    """Schreibt eine gelesene Bestandsdatei samt Zuordnung weg.

    Der Rohtext jeder Zeile bleibt erhalten, damit eine bessere Zuordnung
    spaeter ohne erneuten Abruf nachgerechnet werden kann.
    """
    zeiger.execute(
        "delete from fondsbestand where fonds_isin = %s and stichtag = %s",
        (fonds_isin, tag),
    )
    for nummer, zeile in enumerate(zeilen, start=1):
        zuordnung = ordne_zu(zeile.bezeichnung, index, zeile.isin, zeile.anlageklasse)
        zeiger.execute(
            """
            insert into fondsbestand
                (fonds_isin, stichtag, laufende_nr, rohtext_name, titel_isin,
                 gewicht, wert_fondswaehrung, sektor_roh, anlageklasse_roh,
                 land_roh, waehrung_roh, firmen_id, zuordnungsart,
                 zuordnung_sicher, zuordnung_guete, zuordnung_begruendung, topf)
            values (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
            """,
            (fonds_isin, tag, nummer, zeile.bezeichnung,
             zeile.isin if zeile.isin and len(zeile.isin) == 12 else None,
             zeile.gewicht, zeile.wert, zeile.sektor, zeile.anlageklasse,
             zeile.land, zeile.waehrung, zuordnung.firmen_id, zuordnung.art.value,
             zuordnung.sicher, zuordnung.guete, zuordnung.begruendung,
             zuordnung.topf.value if zuordnung.topf else None),
        )


def lies_bestandsdatei_von_hand(
    fonds_isin: str, pfad, emittent: str | None = None, tag: date | None = None
) -> int:
    """Nimmt eine von Hand heruntergeladene Bestandsdatei auf.

    Emittenten stellen ihre Dateien gelegentlich hinter Zustimmungsdialoge oder
    aendern die Adresse. Dann ist der Weg ueber die Datei der kuerzere - und er
    laeuft durch genau denselben Parser und dieselbe Zuordnung wie der
    automatische Abruf, damit beide Wege dasselbe Ergebnis liefern.
    """
    from pathlib import Path as _Pfad

    from ..speicher import firmenindex

    stichtag = tag or date.today()
    with verbindung() as verb, verb.cursor() as zeiger:
        zeiger.execute("select emittent, name from wertpapier where isin = %s",
                       (fonds_isin,))
        eintrag = zeiger.fetchone()
        haus = emittent or (eintrag or {}).get("emittent")
        if not haus:
            raise Leseproblem(
                f"Zu {fonds_isin} ist kein Emittent hinterlegt und keiner "
                "angegeben. Ohne Haus ist das Dateiformat unbekannt."
            )

        zeilen = lies(_Pfad(pfad).read_bytes(), haus)
        _schreibe_zeilen(zeiger, fonds_isin, stichtag, zeilen, firmenindex())
        _protokolliere(zeiger, "fondsbestand", fonds_isin, "ok",
                       f"{len(zeilen)} Zeilen aus Datei {pfad}", len(zeilen))
        verb.commit()
    return len(zeilen)


def _kurshistorie(zeiger, quelle: Depotquelle, ergebnis: Laufergebnis) -> None:
    """Kursreihen zu jedem Papier, das je im Depot lag.

    Auch zu verkauften: ohne sie hat die Zeitachse Luecken genau dort, wo
    frueher etwas im Depot lag, und der Depotwert von damals waere zu klein.
    """
    zeiger.execute(
        "select distinct isin from transaktion where isin is not null "
        "union select distinct isin from bestand"
    )
    isins = [z["isin"] for z in zeiger.fetchall()]
    if not isins:
        return

    begonnen = time.monotonic()
    try:
        punkte = quelle.kurshistorie(isins)
    except Exception as fehler:  # noqa: BLE001
        _protokolliere(zeiger, "kurshistorie", quelle.schluessel, "fehler", str(fehler))
        ergebnis.warnungen.append(f"Kurshistorie nicht abrufbar: {fehler}")
        return

    for punkt in punkte:
        zeiger.execute(
            """
            insert into kurshistorie (isin, datum, schluss, bereinigt, waehrung, quelle)
            values (%s, %s, %s, %s, %s, %s)
            on conflict (isin, datum) do update set
                schluss = excluded.schluss,
                bereinigt = coalesce(excluded.bereinigt, kurshistorie.bereinigt),
                abgerufen_am = now()
            """,
            (punkt.isin, punkt.datum, punkt.schluss, punkt.bereinigt,
             punkt.waehrung, quelle.schluessel),
        )
        ergebnis.kurspunkte += 1

    _protokolliere(zeiger, "kurshistorie", quelle.schluessel, "ok",
                   f"{ergebnis.kurspunkte} Punkte zu {len(isins)} Papieren",
                   ergebnis.kurspunkte, int((time.monotonic() - begonnen) * 1000))


def _nachrichten_und_termine(zeiger, quelle: Depotquelle, ergebnis: Laufergebnis) -> None:
    """Meldungen und Unternehmenstermine zu den gehaltenen Papieren.

    Nur fuer Einzelwerte: zu einem Fonds gibt es keine Quartalszahlen und keine
    Hauptversammlung. Was in einem Fonds steckt, steht in seinem Bestand - das
    ist eine andere Frage und wird anders beantwortet.
    """
    zeiger.execute(
        """
        select b.isin, w.firmen_id
        from bestand b
        left join wertpapier w on w.isin = b.isin
        where b.schnappschuss_id = %(id)s
          and coalesce(w.art, 'aktie') <> 'fonds'
        """,
        {"id": ergebnis.schnappschuss_id},
    )
    zeilen = zeiger.fetchall()
    isins = [z["isin"] for z in zeilen]
    firmen = {z["isin"]: z["firmen_id"] for z in zeilen}
    if not isins:
        return

    begonnen = time.monotonic()
    try:
        meldungen = quelle.nachrichten(isins)
    except Exception as fehler:  # noqa: BLE001
        _protokolliere(zeiger, "nachrichten", quelle.schluessel, "fehler", str(fehler))
        ergebnis.warnungen.append(f"Nachrichten nicht abrufbar: {fehler}")
        meldungen = []

    for meldung in meldungen:
        zeiger.execute(
            """
            insert into nachricht (nachricht_id, isin, firmen_id, veroeffentlicht_am,
                                   schlagzeile, zusammenfassung, anbieter, url)
            values (%s, %s, %s, %s, %s, %s, %s, %s)
            on conflict (nachricht_id) do update set
                schlagzeile = excluded.schlagzeile,
                zusammenfassung = excluded.zusammenfassung,
                abgerufen_am = now()
            """,
            (meldung.nachricht_id, meldung.isin, firmen.get(meldung.isin),
             meldung.veroeffentlicht_am, meldung.schlagzeile,
             meldung.zusammenfassung, meldung.anbieter, meldung.url),
        )
        ergebnis.nachrichten += 1
    _protokolliere(zeiger, "nachrichten", quelle.schluessel, "ok",
                   f"{ergebnis.nachrichten} Meldungen", ergebnis.nachrichten,
                   int((time.monotonic() - begonnen) * 1000))

    begonnen = time.monotonic()
    try:
        termine = quelle.ereignisse(isins)
    except Exception as fehler:  # noqa: BLE001
        _protokolliere(zeiger, "termine", quelle.schluessel, "fehler", str(fehler))
        ergebnis.warnungen.append(f"Unternehmenstermine nicht abrufbar: {fehler}")
        return

    for termin in termine:
        zeiger.execute(
            """
            insert into unternehmensereignis (ereignis_id, isin, firmen_id, art,
                                              zeitpunkt, titel, beschreibung,
                                              webcast_url)
            values (%s, %s, %s, %s, %s, %s, %s, %s)
            on conflict (ereignis_id) do update set
                zeitpunkt = excluded.zeitpunkt,
                beschreibung = excluded.beschreibung,
                abgerufen_am = now()
            """,
            (termin.ereignis_id, termin.isin, firmen.get(termin.isin), termin.art,
             termin.zeitpunkt, termin.titel, termin.beschreibung, termin.webcast_url),
        )
        ergebnis.ereignisse += 1
    _protokolliere(zeiger, "termine", quelle.schluessel, "ok",
                   f"{ergebnis.ereignisse} Termine", ergebnis.ereignisse,
                   int((time.monotonic() - begonnen) * 1000))


def _einzelwerte(zeiger, schnappschuss_id: int | None = None) -> list[dict]:
    """isin, firmen_id, name der gehaltenen Einzelwerte - Fonds bleiben draussen."""
    zeiger.execute(
        """
        select b.isin, w.firmen_id,
               coalesce(f.name, w.name, b.rohtext_name) as name, b.wert_eur
        from bestand b
        left join wertpapier w on w.isin = b.isin
        left join firma f on f.firmen_id = w.firmen_id
        where b.schnappschuss_id = coalesce(%(id)s, (select schnappschuss_id from schnappschuss
                                                     order by stichtag desc, schnappschuss_id desc
                                                     limit 1))
          and coalesce(w.art, 'aktie') <> 'fonds'
        order by b.wert_eur desc
        """,
        {"id": schnappschuss_id},
    )
    return zeiger.fetchall()


def _kennzahlen(zeiger, quelle, ergebnis: Laufergebnis) -> None:
    """Kennzahlen und Dividenden je Einzelwert, Stand heute.

    Eine Quelle ohne Kennzahlen (CSV) wird uebergangen, nicht bestraft.
    """
    if not hasattr(quelle, "kennzahlen"):
        return
    zeilen = _einzelwerte(zeiger, ergebnis.schnappschuss_id)
    if not zeilen:
        return
    firmen = {z["isin"]: z["firmen_id"] for z in zeilen}
    begonnen = time.monotonic()
    try:
        kennzahlen = quelle.kennzahlen(list(firmen))
    except Exception as fehler:  # noqa: BLE001
        _protokolliere(zeiger, "kennzahlen", quelle.schluessel, "fehler", str(fehler))
        ergebnis.warnungen.append(f"Kennzahlen nicht abrufbar: {fehler}")
        return

    for k in kennzahlen:
        zeiger.execute(
            """
            insert into kennzahl (isin, stand, firmen_id, rechtsname, kgv, kbv,
                                  dividendenrendite, marktkapitalisierung, waehrung, beta,
                                  gewinn_je_aktie, gewinn_je_aktie_waehrung, mitarbeiter,
                                  gruendungsjahr, quelle)
            values (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
            on conflict (isin, stand) do update set
                rechtsname = excluded.rechtsname, kgv = excluded.kgv, kbv = excluded.kbv,
                dividendenrendite = excluded.dividendenrendite,
                marktkapitalisierung = excluded.marktkapitalisierung,
                waehrung = excluded.waehrung, beta = excluded.beta,
                gewinn_je_aktie = excluded.gewinn_je_aktie,
                gewinn_je_aktie_waehrung = excluded.gewinn_je_aktie_waehrung,
                mitarbeiter = excluded.mitarbeiter, gruendungsjahr = excluded.gruendungsjahr,
                abgerufen_am = now()
            """,
            (k.isin, k.stand, firmen.get(k.isin), k.rechtsname, k.kgv, k.kbv,
             k.dividendenrendite, k.marktkapitalisierung, k.waehrung, k.beta,
             k.gewinn_je_aktie, k.gewinn_je_aktie_waehrung, k.mitarbeiter,
             k.gruendungsjahr, quelle.schluessel),
        )
        for d in k.dividenden:
            zeiger.execute(
                """
                insert into dividende (isin, ex_datum, zahltag, betrag, waehrung, quelle)
                values (%s, %s, %s, %s, %s, %s)
                on conflict (isin, ex_datum) do update set
                    zahltag = excluded.zahltag, betrag = excluded.betrag,
                    waehrung = excluded.waehrung
                """,
                (d.isin, d.ex_datum, d.zahltag, d.betrag, d.waehrung, quelle.schluessel),
            )
        ergebnis.kennzahlen += 1
    _protokolliere(zeiger, "kennzahlen", quelle.schluessel, "ok",
                   f"{ergebnis.kennzahlen} Einzelwerte", ergebnis.kennzahlen,
                   int((time.monotonic() - begonnen) * 1000))


def hole_kennzahlen(quelle, ergebnis: Laufergebnis | None = None) -> int:
    """Der Kennzahlenschritt allein, mit eigener Verbindung."""
    ergebnis = ergebnis or Laufergebnis(stichtag=date.today())
    with verbindung() as verb, verb.cursor() as zeiger:
        _kennzahlen(zeiger, quelle, ergebnis)
        verb.commit()
    return ergebnis.kennzahlen


def hole_abschluesse(edgar, ergebnis: Laufergebnis | None = None,
                     cik_erneut: bool = False) -> int:
    """Abschlusswerte von der SEC zu den gehaltenen Einzelwerten.

    Zwei Schritte. Erst die CIK - die Nummer, unter der eine Firma bei der
    SEC einreicht - einmal je Firma aus dem Firmenverzeichnis, ueber den
    eingetragenen Namen laut Broker. Dann je Firma mit CIK die Werte, aber
    nur, wenn seit dem letzten Mal ein neuer Bericht eingereicht wurde: die
    Einreichungsliste ist klein, die Wertedatei ist es nicht.

    Die Quelle klopft nur mit Kontakt an (siehe edgar.py); ob es einen gibt,
    entscheidet, wer diese Funktion aufruft.
    """
    ergebnis = ergebnis or Laufergebnis(stichtag=date.today())
    neu = 0
    with verbindung() as verb, verb.cursor() as zeiger:
        einzelwerte = _einzelwerte(zeiger)
        if not einzelwerte:
            return 0
        firmen_ids = [z["firmen_id"] for z in einzelwerte if z["firmen_id"]]
        zeiger.execute(
            """
            select distinct on (firmen_id) firmen_id, rechtsname
            from kennzahl where firmen_id = any(%(ids)s) and rechtsname is not null
            order by firmen_id, stand desc
            """, {"ids": firmen_ids})
        rechtsnamen = {z["firmen_id"]: z["rechtsname"] for z in zeiger.fetchall()}
        if cik_erneut:
            zeiger.execute("delete from firma_cik where firmen_id = any(%(ids)s) and cik is null",
                           {"ids": firmen_ids})
        zeiger.execute("select firmen_id, cik from firma_cik where firmen_id = any(%(ids)s)",
                       {"ids": firmen_ids})
        bekannt = {z["firmen_id"]: z["cik"] for z in zeiger.fetchall()}

        # Schritt 1: CIKs suchen, wo noch keine Antwort steht.
        offen = [Firmensuche(z["firmen_id"], z["name"], rechtsnamen.get(z["firmen_id"]))
                 for z in einzelwerte if z["firmen_id"] and z["firmen_id"] not in bekannt]
        if offen:
            begonnen = time.monotonic()
            verzeichnis = edgar.firmenverzeichnis()
            if verzeichnis is None:
                _protokolliere(zeiger, "sec_cik", edgar.schluessel, "fehler",
                               "Firmenverzeichnis nicht abrufbar")
                ergebnis.warnungen.append("SEC-Firmenverzeichnis nicht abrufbar")
            else:
                for suche in offen:
                    treffer = cik_treffer(verzeichnis, suche)
                    zeiger.execute(
                        """
                        insert into firma_cik (firmen_id, cik, sec_name, begruendung, kandidaten)
                        values (%s, %s, %s, %s, %s)
                        on conflict (firmen_id) do update set
                            cik = excluded.cik, sec_name = excluded.sec_name,
                            begruendung = excluded.begruendung,
                            kandidaten = excluded.kandidaten, versucht_am = current_date
                        """,
                        (treffer.firmen_id, treffer.cik, treffer.sec_name,
                         treffer.begruendung, list(treffer.kandidaten) or None),
                    )
                    bekannt[suche.firmen_id] = treffer.cik
                    if treffer.gefunden:
                        ergebnis.ciks_gefunden += 1
                _protokolliere(zeiger, "sec_cik", edgar.schluessel, "ok",
                               f"{len(offen)} gesucht, {ergebnis.ciks_gefunden} gefunden",
                               len(offen), int((time.monotonic() - begonnen) * 1000))
            verb.commit()

        # Schritt 2: Werte holen, wo ein neuer Bericht vorliegt.
        begonnen = time.monotonic()
        geholt = 0
        for firmen_id, cik in bekannt.items():
            if not cik:
                continue
            zeiger.execute("select max(eingereicht_am) as stand from abschlusswert where cik = %s",
                           (cik,))
            stand = zeiger.fetchone()["stand"]
            juengste = edgar.letzte_einreichung(cik)
            if juengste is None or (stand is not None and juengste[1] <= stand):
                continue
            werte = edgar.abschluss(cik)
            for w in werte:
                zeiger.execute(
                    """
                    insert into abschlusswert (cik, kennzahl, periode_art, periode_ende,
                                               periode_start, wert, konzept, taxonomie,
                                               einheit, rahmen, formular, eingereicht_am)
                    values (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                    on conflict (cik, kennzahl, periode_art, periode_ende) do update set
                        wert = excluded.wert, konzept = excluded.konzept,
                        taxonomie = excluded.taxonomie, einheit = excluded.einheit,
                        rahmen = excluded.rahmen, formular = excluded.formular,
                        eingereicht_am = excluded.eingereicht_am, abgerufen_am = now()
                    returning (xmax = 0) as neu
                    """,
                    (w.cik, w.kennzahl, w.periode_art, w.periode_ende, w.periode_start,
                     w.wert, w.konzept, w.taxonomie, w.einheit, w.rahmen, w.formular,
                     w.eingereicht_am),
                )
                if zeiger.fetchone()["neu"]:
                    neu += 1
            ergebnis.abschluesse += len(werte)
            geholt += 1
            verb.commit()
        ergebnis.warnungen.extend(f"SEC EDGAR: {p}" for p in edgar.probleme)
        _protokolliere(zeiger, "abschluesse", edgar.schluessel, "ok",
                       f"{geholt} Firmen geholt, {ergebnis.abschluesse} Werte, {neu} neu"
                       + (f", {len(edgar.probleme)} Anfragen fehlgeschlagen" if edgar.probleme else ""),
                       ergebnis.abschluesse, int((time.monotonic() - begonnen) * 1000))
        verb.commit()
    return neu


def hole_nachrichten(quellen: list[Nachrichtenquelle],
                     ergebnis: Laufergebnis | None = None) -> int:
    """Meldungen zu den gehaltenen Einzelwerten aus weiteren Quellen.

    Getrennt vom Brokerabruf, weil die Quellen getrennt sind: der Broker
    liefert je Papier die letzten zehn Meldungen eines Anbieters, Google News
    die Presse zweier Sprachen. Beides landet in derselben Tabelle, mit
    ``quelle`` als Unterscheidung.

    Gesucht wird unter dem Namen der Firma, nicht unter der Bezeichnung des
    Papiers - die Presse schreibt "Rocket Lab", nicht "ROCKET LAB CORP".
    Nur Einzelwerte: zu einem Fonds gibt es keine Nachrichten, nur zu dem,
    was drinsteckt, und das ist eine andere, groessere Frage.

    Aufgerufen vom taeglichen Lauf nach dem Broker und vom Dashboard auf
    Knopfdruck. Gibt die Zahl der neuen Meldungen zurueck.
    """
    neu = 0
    with verbindung() as verb, verb.cursor() as zeiger:
        zeiger.execute(
            """
            select b.isin, w.firmen_id,
                   coalesce(f.name, w.name, b.rohtext_name) as name
            from bestand b
            left join wertpapier w on w.isin = b.isin
            left join firma f on f.firmen_id = w.firmen_id
            where b.schnappschuss_id = (select schnappschuss_id from schnappschuss
                                        order by stichtag desc, schnappschuss_id desc
                                        limit 1)
              and coalesce(w.art, 'aktie') <> 'fonds'
            order by b.wert_eur desc
            """
        )
        auftraege = [
            Nachrichtenauftrag(isin=z["isin"], name=z["name"], firmen_id=z["firmen_id"])
            for z in zeiger.fetchall()
        ]
        if not auftraege:
            return 0
        firmen = {a.isin: a.firmen_id for a in auftraege}

        for quelle in quellen:
            begonnen = time.monotonic()
            try:
                meldungen = quelle.nachrichten_zu(auftraege)
            except Exception as fehler:  # noqa: BLE001
                _protokolliere(zeiger, "nachrichten", quelle.schluessel, "fehler",
                               str(fehler))
                if ergebnis:
                    ergebnis.warnungen.append(
                        f"Nachrichten ({quelle.schluessel}) nicht abrufbar: {fehler}")
                continue

            gezaehlt = 0
            for meldung in meldungen:
                zeiger.execute(
                    """
                    insert into nachricht (nachricht_id, isin, firmen_id,
                                           veroeffentlicht_am, schlagzeile,
                                           zusammenfassung, anbieter, url,
                                           quelle, sprache, volltext)
                    values (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                    on conflict (nachricht_id) do update set
                        schlagzeile = excluded.schlagzeile,
                        zusammenfassung = excluded.zusammenfassung,
                        -- Ein spaeterer Lauf ohne Volltext darf einen
                        -- vorhandenen nicht loeschen: gelesen ist gelesen.
                        volltext = coalesce(excluded.volltext, nachricht.volltext),
                        abgerufen_am = now()
                    returning (xmax = 0) as neu
                    """,
                    (meldung.nachricht_id, meldung.isin,
                     firmen.get(meldung.isin), meldung.veroeffentlicht_am,
                     meldung.schlagzeile, meldung.zusammenfassung,
                     meldung.anbieter, meldung.url, meldung.quelle,
                     meldung.sprache, meldung.volltext),
                )
                if zeiger.fetchone()["neu"]:
                    gezaehlt += 1

            probleme = list(getattr(quelle, "probleme", []))
            if ergebnis:
                ergebnis.nachrichten += len(meldungen)
                ergebnis.warnungen.extend(
                    f"Nachrichten ({quelle.schluessel}): {p}" for p in probleme)
            # Einzelne Fehlschlaege machen den Schritt nicht zum Fehler - was
            # ankam, ist gespeichert. Aber sie stehen im Protokoll.
            _protokolliere(
                zeiger, "nachrichten", quelle.schluessel, "ok",
                f"{len(meldungen)} Meldungen, {gezaehlt} neu"
                + (f", {len(probleme)} Anfragen fehlgeschlagen" if probleme else ""),
                len(meldungen), int((time.monotonic() - begonnen) * 1000),
            )
            neu += gezaehlt
        verb.commit()
    return neu


def hole_fondsbestaende(tag: date, ergebnis: Laufergebnis | None = None) -> dict[str, int]:
    """Laedt die taeglichen Bestandsdateien der Emittenten und ordnet sie zu.

    Die Dateien kommen von den Emittenten selbst: strukturiert und offiziell,
    kein Scraping. Faellt eine aus, betrifft das genau einen Fonds - der
    erscheint dann in der Durchschau als nicht aufgeloest, und das steht im
    Abrufprotokoll.
    """
    from ..speicher import firmenindex

    gezaehlt: dict[str, int] = {}
    with verbindung() as verb, verb.cursor() as zeiger:
        zeiger.execute(
            "select isin, name, emittent, bestandsquelle from wertpapier "
            "where art = 'fonds' and bestandsquelle is not null "
            "and emittent is not null"
        )
        fonds = zeiger.fetchall()
        index = firmenindex()

        for eintrag in fonds:
            begonnen = time.monotonic()
            try:
                antwort = httpx.get(eintrag["bestandsquelle"], timeout=60.0,
                                    follow_redirects=True)
                antwort.raise_for_status()
                zeilen = lies(antwort.content, eintrag["emittent"])
            except (httpx.HTTPError, Leseproblem) as fehler:
                _protokolliere(zeiger, "fondsbestand", eintrag["isin"], "fehler",
                               str(fehler))
                if ergebnis is not None:
                    ergebnis.warnungen.append(
                        f"{eintrag['isin']} ({eintrag['name']}): Bestandsdatei "
                        f"nicht lesbar - {fehler}"
                    )
                continue

            _schreibe_zeilen(zeiger, eintrag["isin"], tag, zeilen, index)
            gezaehlt[eintrag["isin"]] = len(zeilen)
            _protokolliere(zeiger, "fondsbestand", eintrag["isin"], "ok",
                           f"{len(zeilen)} Zeilen", len(zeilen),
                           int((time.monotonic() - begonnen) * 1000))
            verb.commit()

    if ergebnis is not None:
        ergebnis.fondsbestaende = gezaehlt
    return gezaehlt


def ordne_namen_zu(quelle, ergebnis: Laufergebnis | None = None,
                   erneut: bool = False) -> int:
    """Sucht Firmen aus Fondsbestaenden ueber ihren Namen eine ISIN.

    Eine Firma, die nur ueber einen Fonds im Depot liegt, hat keine ISIN: die
    Bestandsdatei nennt einen Namen, einen Sektor und ein Land, sonst nichts.
    Ohne ISIN gibt es keine Stammdaten, ohne Stammdaten keine
    Marktkapitalisierung - und ohne die keine Groessenklasse. Im echten Depot
    waren das 166 von 181 Firmen.

    Der Weg fuehrt ueber die Namenssuche des Brokers, aber die Suche
    **entscheidet nicht**. Sie liefert Vorschlaege; welcher gilt, prueft
    ``namenssuche.waehle`` an Name, Land und Gattung. Was sich nicht belegen
    laesst, bekommt keine ISIN und landet in ``namenssuche_offen`` - mit dem
    Grund, damit der Unterschied zwischen "noch nicht versucht" und "versucht
    und nicht belegbar" sichtbar bleibt.

    Gesucht wird nur einmal je Firma. Eine ISIN aendert sich nicht, und eine
    taegliche Suche ueber 166 Namen waere Verkehr ohne Gegenwert. ``erneut``
    hebt das auf: wenn die Pruefregeln besser werden, muss sich das an den
    bereits abgelehnten Faellen zeigen duerfen - sonst waere die erste
    Ablehnung endgueltig, und eine Verbesserung bliebe folgenlos.
    """
    if not isinstance(quelle, Namensquelle):
        return 0

    with verbindung() as verb, verb.cursor() as zeiger:
        if erneut:
            zeiger.execute("delete from namenssuche_offen")
            verb.commit()
        # Der schwerste Rohtext je Firma gewinnt: steckt dieselbe Firma in zwei
        # Fonds, ist die Schreibweise des groesseren Postens die belastbarere.
        zeiger.execute(
            """
            select distinct on (f.firmen_id)
                   f.firmen_id, f.rohtext_name, f.land_roh
            from fondsbestand f
            where f.firmen_id is not null
              and not exists (select 1 from firma_isin i
                              where i.firmen_id = f.firmen_id)
              and not exists (select 1 from namenssuche_offen o
                              where o.firmen_id = f.firmen_id)
            order by f.firmen_id, f.gewicht desc nulls last
            """
        )
        offene = zeiger.fetchall()

    if not offene:
        return 0

    begonnen = time.monotonic()
    treffer, unbelegt = _belege_namen(quelle, offene)

    with verbindung() as verb, verb.cursor() as zeiger:
        for firmen_id, fund in treffer.items():
            _sichere_namenstreffer(zeiger, firmen_id, fund)
        for firmen_id, fund in unbelegt.items():
            zeiger.execute(
                """
                insert into namenssuche_offen
                    (firmen_id, rohtext, stammform, frage, grund, vorschlaege)
                values (%s, %s, %s, %s, %s, %s)
                on conflict (firmen_id) do update set
                    grund = excluded.grund, frage = excluded.frage,
                    vorschlaege = excluded.vorschlaege,
                    versucht_am = current_date
                """,
                (firmen_id, fund.rohtext, fund.stammform, fund.frage,
                 fund.begruendung, list(fund.unentschieden) or None),
            )
        _protokolliere(
            zeiger, "namenszuordnung", getattr(quelle, "schluessel", "unbekannt"),
            "ok", f"{len(treffer)} von {len(offene)} Firmen belegt",
            len(treffer), int((time.monotonic() - begonnen) * 1000),
        )
        verb.commit()

    if ergebnis is not None:
        ergebnis.namen_zugeordnet = len(treffer)
        ergebnis.namen_offen = len(unbelegt)
        if unbelegt:
            ergebnis.warnungen.append(
                f"Zu {len(unbelegt)} von {len(offene)} Firmen aus Fondsbestaenden "
                "liess sich keine ISIN belegen; sie bleiben ohne Groessenklasse. "
                "Die Gruende stehen in namenssuche_offen."
            )
    return len(treffer)


def _belege_namen(quelle, offene: list[dict]) -> tuple[dict, dict]:
    """Fuehrt Suche und Pruefung zusammen - in Runden statt Zeile fuer Zeile.

    Erst wird fuer alle Firmen die volle Stammform gefragt, dann fuer die
    uebrig gebliebenen die naechstkuerzere. Andersherum - jede Firma einzeln
    bis zum Treffer - waeren es dieselben Anfragen in schlechterer
    Reihenfolge: gebuendelt geht eine Runde ueber eine Verbindung, einzeln
    ueber hundertsechsundsechzig.
    """
    offen = {z["firmen_id"]: z for z in offene}
    treffer: dict[str, Namenstreffer] = {}
    letzte: dict[str, Namenstreffer] = {}

    for runde in range(HOECHSTZAHL_ANFRAGEN):
        fragen = {
            fid: anfragen(z["rohtext_name"])[runde]
            for fid, z in offen.items()
            if len(anfragen(z["rohtext_name"])) > runde
        }
        if not fragen:
            break
        antworten = quelle.suche(sorted(set(fragen.values())))

        for fid, frage in fragen.items():
            zeile = offen[fid]
            kandidaten = [
                Kandidat(name=t.name, isin=t.isin, laender=t.laender)
                for t in antworten.get(frage, [])
            ]
            fund = waehle(zeile["rohtext_name"], zeile["land_roh"], kandidaten, frage)
            letzte[fid] = fund
            if fund.gefunden:
                treffer[fid] = fund
                offen.pop(fid, None)
            elif fund.unentschieden:
                # Gleichnamige Papiere: Aktie oder Hinterlegungsschein. Das
                # entscheidet nur das Sitzland, und das steht in den Stammdaten.
                stamm = quelle.stammdaten(list(fund.unentschieden))
                fund = waehle(
                    zeile["rohtext_name"], zeile["land_roh"],
                    [Kandidat(name=stamm[i].name or i, isin=i,
                              laender=frozenset(), sitzland=stamm[i].sitzland)
                     for i in fund.unentschieden if i in stamm],
                    frage,
                )
                letzte[fid] = fund
                if fund.gefunden:
                    treffer[fid] = fund
                    offen.pop(fid, None)

        # Wer einen Treffer hat, wird nicht kuerzer gefragt.
        offen = {fid: z for fid, z in offen.items() if fid not in treffer}

    return treffer, {fid: letzte[fid] for fid in offen if fid in letzte}


def _sichere_namenstreffer(zeiger, firmen_id: str, fund: Namenstreffer) -> None:
    """Schreibt eine belegte Zuordnung weg - ohne eine vorhandene zu stoeren.

    ``do nothing`` statt ``do update``: liegt die ISIN schon auf einer anderen
    Firma, ist das ein Widerspruch, den eine Zuordnung ueber Namen nicht
    aufloesen darf. Sie ueberschriebe dann eine Angabe des Brokers - also die
    belastbarere - mit einer abgeleiteten.
    """
    zeiger.execute(
        """
        insert into firma_isin
            (isin, firmen_id, quelle, begruendung, genau, gefunden_am)
        values (%s, %s, 'Namenssuche', %s, %s, current_date)
        on conflict (isin) do nothing
        """,
        (fund.isin, firmen_id, fund.begruendung, fund.genau),
    )
    # Der Name des Brokers ist eine belegte Schreibweise: ab jetzt trifft die
    # Zuordnung ihn direkt, ohne den Umweg ueber die Suche. ``sicher`` traegt
    # dabei dieselbe Unterscheidung wie die Zuordnung selbst - ein
    # Praefixtreffer ist belegt, aber nicht bewiesen.
    if fund.name:
        zeiger.execute(
            "insert into firma_alias (alias, firmen_id, stammform, sicher, quelle) "
            "values (%s, %s, %s, %s, 'Namenssuche') on conflict do nothing",
            (fund.name, firmen_id, stammform(fund.name), fund.genau),
        )


def hole_stammdaten_nach(quelle, ergebnis: Laufergebnis | None = None) -> int:
    """Holt Stammdaten zu allen Firmen, deren ISIN erst gesucht werden musste.

    Getrennt von der Zuordnung, weil es zwei verschiedene Dinge sind: die
    Zuordnung wird einmal gemacht und gilt, die Stammdaten veralten. Die
    Marktkapitalisierung von gestern ist die von gestern.
    """
    if not isinstance(quelle, Namensquelle):
        return 0

    with verbindung() as verb, verb.cursor() as zeiger:
        zeiger.execute(
            "select i.isin, i.firmen_id from firma_isin i "
            "where i.quelle = 'Namenssuche' order by i.isin"
        )
        zeilen = zeiger.fetchall()
    if not zeilen:
        return 0

    begonnen = time.monotonic()
    stamm = quelle.stammdaten([z["isin"] for z in zeilen])

    with verbindung() as verb, verb.cursor() as zeiger:
        gezaehlt = 0
        for zeile in zeilen:
            daten = stamm.get(zeile["isin"])
            if daten is None:
                continue
            _klassifikation_sichern(zeiger, zeile["firmen_id"], daten)
            gezaehlt += 1
        _protokolliere(
            zeiger, "stammdaten", getattr(quelle, "schluessel", "unbekannt"), "ok",
            f"{gezaehlt} von {len(zeilen)} Firmen", gezaehlt,
            int((time.monotonic() - begonnen) * 1000),
        )
        verb.commit()
    return gezaehlt


def alter_des_bestands(stichtag: date) -> timedelta:
    """Wie alt der juengste Schnappschuss ist - fuer die Ueberwachung."""
    return date.today() - stichtag
