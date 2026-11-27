"""Die Durchschau: effektives Gewicht je Firma ueber alle Quellen hinweg.

    Effektives Gewicht(Firma) = ( Summe Wert(Fonds) x Gewicht(Firma im Fonds)
                                  + Direktbestand(Firma) ) / Gesamtwert

Die Formel ist trivial. Die Ehrlichkeit ist die Arbeit:

* Bei swapbasierten Fonds steht in der Bestandsdatei der Traegerkorb, nicht das
  Indexexposure. Wer den durchrechnet, bekommt eine Zahl heraus, die aussieht
  wie ein Ergebnis und keines ist. Solche Positionen werden ueber die
  Indexzusammensetzung aufgeloest oder als nicht durchschaubar ausgewiesen.
* Bestandsdateien summieren sich fast nie auf 100 %. Der Rest ist Kasse im
  Fonds, Derivate, Wertpapierleihe, Kleinstpositionen. Er wird gezeigt und
  nicht auf die Firmen verteilt.
"""

from __future__ import annotations

from collections.abc import Mapping
from datetime import date
from decimal import Decimal

from ..darstellung import prozent
from .modelle import (
    Beitrag,
    Depotposition,
    Durchschauergebnis,
    Fondsbestand,
    Klumpen,
    Restgrund,
    Restposten,
)

# Toepfe aus der Zuordnung auf Restgruende abgebildet.
_TOPF_GRUND = {
    "kasse": Restgrund.KASSE,
    "derivat": Restgrund.DERIVAT,
    "sicherheit": Restgrund.SICHERHEIT,
    "sonstiges": Restgrund.SONSTIGES,
}


def _grund_fuer_topf(topf: str | None) -> Restgrund:
    return _TOPF_GRUND.get(topf or "", Restgrund.SONSTIGES)


def rechne_durchschau(
    positionen: list[Depotposition],
    fondsbestaende: Mapping[str, Fondsbestand],
    indexzusammensetzungen: Mapping[str, Fondsbestand] | None = None,
    namen: Mapping[str, str] | None = None,
    stichtag: date | None = None,
) -> Durchschauergebnis:
    """Loest das Depot auf Firmenebene auf.

    ``fondsbestaende`` ist nach Fonds-ISIN geschluesselt, ``indexzusammen-
    setzungen`` nach Indexnamen. Beides wird uebergeben, nicht geladen: die
    Rechnung soll ohne Postgres pruefbar bleiben.
    """
    indizes = indexzusammensetzungen or {}
    bezeichnungen = dict(namen or {})

    gesamtwert = sum((p.wert_eur for p in positionen), Decimal(0))
    klumpen: dict[str, Klumpen] = {}
    rest: list[Restposten] = []

    def buche(firmen_id: str, beitrag: Beitrag) -> None:
        eintrag = klumpen.get(firmen_id)
        if eintrag is None:
            eintrag = Klumpen(
                schluessel=firmen_id,
                bezeichnung=bezeichnungen.get(firmen_id, firmen_id),
            )
            klumpen[firmen_id] = eintrag
        eintrag.wert_eur += beitrag.wert_eur
        eintrag.beitraege.append(beitrag)

    for position in positionen:
        if position.art != "fonds":
            _direktbestand(position, buche, rest)
            continue

        zusammensetzung, ueber_index, hinweis = _zusammensetzung_fuer(
            position, fondsbestaende, indizes
        )
        if zusammensetzung is None:
            rest.append(hinweis)
            continue

        verteilt = Decimal(0)
        for zeile in zusammensetzung.zeilen:
            anteil = position.wert_eur * zeile.gewicht
            verteilt += anteil
            if zeile.firmen_id:
                buche(
                    zeile.firmen_id,
                    Beitrag(
                        quelle_isin=position.isin,
                        quelle_name=position.rohtext_name,
                        wert_eur=anteil,
                        gewicht_in_quelle=zeile.gewicht,
                        ueber_index=ueber_index,
                        sicher=zeile.sicher,
                        zuordnungsart=zeile.zuordnungsart,
                    ),
                )
            elif zeile.topf:
                rest.append(
                    Restposten(
                        grund=_grund_fuer_topf(zeile.topf),
                        bezeichnung=zeile.rohtext_name,
                        wert_eur=anteil,
                        isin=position.isin,
                        erlaeuterung=(
                            f"in {position.rohtext_name} als {zeile.topf} "
                            "erkannt; keine Firma"
                        ),
                    )
                )
            else:
                rest.append(
                    Restposten(
                        grund=Restgrund.UNBEKANNTE_FIRMA,
                        bezeichnung=zeile.rohtext_name,
                        wert_eur=anteil,
                        isin=position.isin,
                        erlaeuterung=(
                            f"Bestandszeile in {position.rohtext_name} keiner "
                            "Firma zuzuordnen"
                        ),
                    )
                )

        _verbuche_fondsrest(position, zusammensetzung, verteilt, rest)

    ergebnis = Durchschauergebnis(
        stichtag=stichtag or date.today(),
        gesamtwert_eur=gesamtwert,
        klumpen=sorted(klumpen.values(), key=lambda k: k.wert_eur, reverse=True),
        rest=rest,
    )
    return ergebnis


def _direktbestand(position: Depotposition, buche, rest: list[Restposten]) -> None:
    if position.firmen_id:
        buche(
            position.firmen_id,
            Beitrag(
                quelle_isin=position.isin,
                quelle_name=position.rohtext_name,
                wert_eur=position.wert_eur,
                gewicht_in_quelle=Decimal(1),
                # Ein Direktbestand traegt die ISIN des Brokers; da ist nichts
                # zu vergleichen und nichts zu raten.
                zuordnungsart="direktbestand",
            ),
        )
        return

    if position.topf:
        rest.append(
            Restposten(
                grund=_grund_fuer_topf(position.topf),
                bezeichnung=position.rohtext_name,
                wert_eur=position.wert_eur,
                isin=position.isin,
                erlaeuterung=f"Direktbestand als {position.topf} eingestuft",
            )
        )
        return

    rest.append(
        Restposten(
            grund=Restgrund.UNBEKANNTE_FIRMA,
            bezeichnung=position.rohtext_name,
            wert_eur=position.wert_eur,
            isin=position.isin,
            erlaeuterung="Direktbestand keiner Firma zugeordnet",
        )
    )


def _zusammensetzung_fuer(
    position: Depotposition,
    fondsbestaende: Mapping[str, Fondsbestand],
    indizes: Mapping[str, Fondsbestand],
) -> tuple[Fondsbestand | None, bool, Restposten | None]:
    """Waehlt die Quelle, mit der ein Fonds aufgeloest wird.

    Bei swapbasierten Fonds ist die Bestandsdatei die falsche Quelle. Sie
    enthaelt den Traegerkorb - beliebige Aktien, die die Bank als Sicherheit
    haelt und die mit dem abgebildeten Index nichts zu tun haben.
    """
    if position.replikationsart == "swap":
        index = indizes.get(position.index_name or "")
        if index is not None:
            return index, True, None
        return (
            None,
            False,
            Restposten(
                grund=Restgrund.SWAPBASIERT,
                bezeichnung=position.rohtext_name,
                wert_eur=position.wert_eur,
                isin=position.isin,
                erlaeuterung=(
                    "swapbasiert: die Bestandsdatei zeigt den Trägerkorb, "
                    "nicht das Indexexposure. Ohne hinterlegte "
                    f"Indexzusammensetzung für {position.index_name or 'den Index'} "
                    "ist die Position nicht durchschaubar."
                ),
            ),
        )

    bestand = fondsbestaende.get(position.isin)
    if bestand is None:
        return (
            None,
            False,
            Restposten(
                grund=Restgrund.BESTAND_FEHLT,
                bezeichnung=position.rohtext_name,
                wert_eur=position.wert_eur,
                isin=position.isin,
                erlaeuterung="kein Fondsbestand zu diesem Fonds hinterlegt",
            ),
        )
    return bestand, False, None


def _verbuche_fondsrest(
    position: Depotposition,
    zusammensetzung: Fondsbestand,
    verteilt: Decimal,
    rest: list[Restposten],
) -> None:
    """Traegt die Differenz zwischen Positionswert und Verteiltem nach.

    Der Rest wird exakt als Differenz gebildet, nicht aus den Gewichten
    hochgerechnet. Nur so addieren sich Aufgeloestes und Nicht-Aufgeloestes
    wieder genau zum Gesamtwert.
    """
    differenz = position.wert_eur - verteilt
    if differenz == 0:
        return

    if differenz > 0:
        fehlend = Decimal(1) - zusammensetzung.summe_gewichte
        rest.append(
            Restposten(
                grund=Restgrund.FONDSREST,
                bezeichnung=f"nicht ausgewiesener Teil von {position.rohtext_name}",
                wert_eur=differenz,
                isin=position.isin,
                erlaeuterung=(
                    f"Bestandsdatei deckt {prozent(zusammensetzung.summe_gewichte, 4)} "
                    f"ab; die fehlenden {prozent(fehlend, 4)} sind Fondskasse, Derivate, "
                    "Wertpapierleihe oder Kleinstpositionen und werden nicht "
                    "auf Firmen verteilt"
                ),
            )
        )
        return

    # Ueberdeckung: die Gewichte summieren ueber 100 %. Das ist ein Datenfehler
    # und wird als negativer Restposten sichtbar gemacht, statt ihn wegzurunden.
    rest.append(
        Restposten(
            grund=Restgrund.UEBERDECKUNG,
            bezeichnung=f"Überdeckung in {position.rohtext_name}",
            wert_eur=differenz,
            isin=position.isin,
            erlaeuterung=(
                f"Gewichte der Bestandsdatei summieren auf "
                f"{prozent(zusammensetzung.summe_gewichte, 4)} - größer als 100 %. "
                "Datenfehler beim Emittenten oder doppelte Zeilen."
            ),
        )
    )
