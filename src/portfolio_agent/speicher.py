"""Bruecke zwischen Postgres und der Rechenschicht.

Die Rechenschicht kennt keine Datenbank. Dieses Modul laedt aus den Tabellen
genau die Datentypen, mit denen sie arbeitet - und ist damit die einzige Stelle,
die beim Wechsel der Datenquelle angefasst werden muss.
"""

from __future__ import annotations

from datetime import date
from decimal import Decimal

from .datenbank import abfrage, eine_zeile
from .durchschau.modelle import Depotposition, Fondsbestand, Fondszeile
from .zuordnung import Firma, FirmenIndex
from .zuordnung.laender import deutscher_name


def firmenindex() -> FirmenIndex:
    """Baut den Index aus Firmen, ISINs und belegten Schreibweisen."""
    firmen = abfrage("select firmen_id, name from firma order by firmen_id")
    isins: dict[str, set[str]] = {}
    for zeile in abfrage("select isin, firmen_id from firma_isin"):
        isins.setdefault(zeile["firmen_id"], set()).add(zeile["isin"])
    aliasse: dict[str, set[str]] = {}
    for zeile in abfrage("select alias, firmen_id from firma_alias"):
        aliasse.setdefault(zeile["firmen_id"], set()).add(zeile["alias"])

    return FirmenIndex(
        [
            Firma(
                firmen_id=f["firmen_id"],
                name=f["name"],
                isins=frozenset(isins.get(f["firmen_id"], ())),
                aliasse=frozenset(aliasse.get(f["firmen_id"], ())),
            )
            for f in firmen
        ]
    )


def firmennamen() -> dict[str, str]:
    return {z["firmen_id"]: z["name"] for z in abfrage("select firmen_id, name from firma")}


# Grenzen der Groessenklassen in Euro. Eine Konvention, keine Tatsache -
# deshalb wird die Marktkapitalisierung selbst mitgefuehrt, damit sich die
# Einteilung nachrechnen und anders ziehen laesst.
GROESSENKLASSEN = (
    (Decimal("200e9"), "Mega Cap (über 200 Mrd)"),
    (Decimal("10e9"), "Large Cap (10–200 Mrd)"),
    (Decimal("2e9"), "Mid Cap (2–10 Mrd)"),
    (Decimal("300e6"), "Small Cap (0,3–2 Mrd)"),
    (Decimal(0), "Micro Cap (unter 0,3 Mrd)"),
)


def groessenklasse(marktkapitalisierung: Decimal | None) -> str | None:
    """Ordnet eine Marktkapitalisierung einer Groessenklasse zu."""
    if marktkapitalisierung is None or marktkapitalisierung <= 0:
        return None
    for grenze, name in GROESSENKLASSEN:
        if marktkapitalisierung >= grenze:
            return name
    return None


def namenskandidaten() -> list[dict]:
    """Alles, was einen Namen hat, unter dem man eine Position suchen koennte.

    Drei Quellen: die Wertpapiere (samt Fonds, mit ISIN und Art), die Firmen
    der Durchschau (auch die, die nur in einem Fonds stecken), und ihre
    Aliasnamen aus der Zuordnung. Zusammen sind das im echten Bestand gut
    dreihundert Zeilen - klein genug, um sie ganz zu lesen und die Auswahl
    einer reinen Funktion zu ueberlassen.
    """
    kandidaten: list[dict] = []
    for z in abfrage("select isin, name, art, firmen_id from wertpapier"):
        kandidaten.append({"name": z["name"], "herkunft": "wertpapier",
                           "isin": z["isin"], "art": z["art"],
                           "firmen_id": z["firmen_id"]})
    for z in abfrage(
            "select f.firmen_id, f.name, i.isin from firma f "
            "left join firma_isin i on i.firmen_id = f.firmen_id"):
        kandidaten.append({"name": z["name"], "herkunft": "firma",
                           "firmen_id": z["firmen_id"], "isin": z["isin"],
                           "art": "aktie"})
    for z in abfrage("select firmen_id, alias from firma_alias"):
        kandidaten.append({"name": z["alias"], "herkunft": "firma",
                           "firmen_id": z["firmen_id"], "art": "aktie"})
    return kandidaten


def klassifikationen() -> dict[str, dict[str, str | None]]:
    return {
        z["firmen_id"]: {
            "sektor": z["sektor"],
            "branche": z["branche"],
            # Beim Lesen vereinheitlicht, nicht beim Schreiben: die Rohangabe
            # der Quelle bleibt in der Tabelle stehen, damit sich die
            # Uebersetzung nachvollziehen und aendern laesst, ohne neu
            # abzurufen. Anders als beim Sektor ist das keine Wertung - "US"
            # und "Vereinigte Staaten" sind derselbe Staat, nicht zwei
            # Auffassungen davon.
            "land": deutscher_name(z["land"]),
            "land_roh": z["land"],
            "region": z["region"],
            "waehrung": z["waehrung"],
            "quelle": z["quelle"],
            "groessenklasse": groessenklasse(
                Decimal(z["marktkapitalisierung_eur"])
                if z["marktkapitalisierung_eur"] is not None else None
            ),
            "marktkapitalisierung_eur": z["marktkapitalisierung_eur"],
            "ticker": z["ticker"],
            "wkn": z["wkn"],
        }
        for z in abfrage(
            "select firmen_id, sektor, branche, land, region, waehrung, quelle, "
            "marktkapitalisierung_eur, ticker, wkn from klassifikation"
        )
    }


def neuester_schnappschuss(stichtag: date | None = None) -> dict | None:
    """Der juengste Schnappschuss, wahlweise bis zu einem Stichtag.

    Der Zustand ist ein Schnappschuss pro Tag, kein Live-Durchgriff. Ein Modell,
    das in einer Analyse zwanzig Werkzeugaufrufe macht, klopft nicht zwanzigmal
    beim Broker an.
    """
    if stichtag:
        return eine_zeile(
            "select * from schnappschuss where stichtag <= %(stichtag)s "
            "order by stichtag desc, schnappschuss_id desc limit 1",
            {"stichtag": stichtag},
        )
    return eine_zeile(
        "select * from schnappschuss order by stichtag desc, schnappschuss_id desc limit 1"
    )


def depotpositionen(schnappschuss_id: int) -> list[Depotposition]:
    """Positionen samt der Merkmale, die ueber die Durchschau entscheiden."""
    zeilen = abfrage(
        """
        select b.isin, b.rohtext_name, b.wert_eur,
               coalesce(w.art, 'sonstiges')      as art,
               w.replikationsart, w.index_name, w.firmen_id
        from bestand b
        left join wertpapier w on w.isin = b.isin
        where b.schnappschuss_id = %(id)s
        order by b.wert_eur desc
        """,
        {"id": schnappschuss_id},
    )
    return [
        Depotposition(
            isin=z["isin"],
            rohtext_name=z["rohtext_name"],
            wert_eur=Decimal(z["wert_eur"]),
            art=z["art"],
            firmen_id=z["firmen_id"],
            replikationsart=z["replikationsart"],
            index_name=z["index_name"],
        )
        for z in zeilen
    ]


def fondsbestaende(fonds_isins: list[str], bis: date) -> dict[str, Fondsbestand]:
    """Je Fonds die juengste Bestandsdatei bis zum Stichtag.

    Ein aelterer Bestand ist kein Fehler: Emittenten veroeffentlichen mit
    Verzoegerung. Der Stichtag der Datei wird mitgefuehrt, damit sichtbar ist,
    wie alt die Durchschau tatsaechlich ist.
    """
    if not fonds_isins:
        return {}

    zeilen = abfrage(
        """
        with juengste as (
            select fonds_isin, max(stichtag) as stichtag
            from fondsbestand
            where fonds_isin = any(%(isins)s) and stichtag <= %(bis)s
            group by fonds_isin
        )
        select f.*
        from fondsbestand f
        join juengste j
          on j.fonds_isin = f.fonds_isin and j.stichtag = f.stichtag
        order by f.fonds_isin, f.laufende_nr
        """,
        {"isins": fonds_isins, "bis": bis},
    )

    gesammelt: dict[str, list[Fondszeile]] = {}
    stichtage: dict[str, date] = {}
    for z in zeilen:
        gesammelt.setdefault(z["fonds_isin"], []).append(
            Fondszeile(
                rohtext_name=z["rohtext_name"],
                gewicht=Decimal(z["gewicht"]),
                firmen_id=z["firmen_id"],
                topf=z["topf"],
                sicher=bool(z["zuordnung_sicher"]),
                zuordnungsart=z["zuordnungsart"] or "unbekannt",
            )
        )
        stichtage[z["fonds_isin"]] = z["stichtag"]

    return {
        isin: Fondsbestand(isin, stichtage[isin], tuple(zeilen_))
        for isin, zeilen_ in gesammelt.items()
    }


def indexzusammensetzungen(namen: list[str], bis: date) -> dict[str, Fondsbestand]:
    """Indexzusammensetzungen fuer swapbasierte Fonds."""
    if not namen:
        return {}

    zeilen = abfrage(
        """
        with juengste as (
            select index_name, max(stichtag) as stichtag
            from indexzusammensetzung
            where index_name = any(%(namen)s) and stichtag <= %(bis)s
            group by index_name
        )
        select i.*
        from indexzusammensetzung i
        join juengste j on j.index_name = i.index_name and j.stichtag = i.stichtag
        order by i.index_name, i.laufende_nr
        """,
        {"namen": namen, "bis": bis},
    )

    gesammelt: dict[str, list[Fondszeile]] = {}
    stichtage: dict[str, date] = {}
    for z in zeilen:
        gesammelt.setdefault(z["index_name"], []).append(
            Fondszeile(
                rohtext_name=z["rohtext_name"],
                gewicht=Decimal(z["gewicht"]),
                firmen_id=z["firmen_id"],
                sicher=bool(z["zuordnung_sicher"]),
                zuordnungsart=z["zuordnungsart"] or "unbekannt",
            )
        )
        stichtage[z["index_name"]] = z["stichtag"]

    return {
        name: Fondsbestand(name, stichtage[name], tuple(zeilen_), quelle="index")
        for name, zeilen_ in gesammelt.items()
    }


def zielallokation(achse: str, stand: date | None = None) -> dict[str, Decimal]:
    """Die von Hand gepflegte Sollstruktur einer Achse."""
    zeilen = abfrage(
        """
        select schluessel, sollgewicht
        from zielallokation
        where achse = %(achse)s
          and gueltig_ab <= %(stand)s
          and (gueltig_bis is null or gueltig_bis >= %(stand)s)
        """,
        {"achse": achse, "stand": stand or date.today()},
    )
    return {z["schluessel"]: Decimal(z["sollgewicht"]) for z in zeilen}


def dividenden_je_isin() -> dict[str, Decimal]:
    """Alle jemals geflossenen Dividenden und Zinsen, nach Papier."""
    return {
        z["isin"]: Decimal(z["summe"])
        for z in abfrage(
            "select isin, sum(betrag_eur) as summe from transaktion "
            "where isin is not null and art in ('dividende','zins') "
            "group by isin"
        )
    }


def wertentwicklungen(schnappschuss_id: int) -> dict:
    """Wertentwicklung je Position des Schnappschusses.

    Der Einstand kommt aus derselben FIFO-Lage, die auch ein Teilverkauf
    ansetzen wuerde - damit sagt der Buchgewinn dasselbe wie die
    Steuerrechnung und nicht ungefaehr dasselbe.
    """
    from .steuer.lage import fifolage_zu
    from .wertentwicklung import rechne_wertentwicklung

    dividenden = dividenden_je_isin()
    ergebnis = {}
    for zeile in abfrage(
        "select isin, stueck, wert_eur from bestand where schnappschuss_id = %(id)s",
        {"id": schnappschuss_id},
    ):
        isin = zeile["isin"]
        ergebnis[isin] = rechne_wertentwicklung(
            isin=isin,
            lage=fifolage_zu(isin),
            stueck_im_bestand=Decimal(zeile["stueck"]),
            wert_eur=Decimal(zeile["wert_eur"]),
            dividenden_eur=dividenden.get(isin, Decimal(0)),
        )
    return ergebnis


def kurshistorie_je_isin() -> dict:
    """Bereinigte Kursreihen je Papier, aufsteigend nach Datum.

    Genommen wird der bereinigte Wert; nur er taugt fuer Renditen. Fehlt er,
    tritt der Schlusskurs ein - besser eine Reihe mit einem Sprung an einem
    Splittag als gar keine, und der Sprung faellt in der Anzeige auf.
    """
    reihen: dict[str, list] = {}
    for zeile in abfrage(
        "select isin, datum, coalesce(bereinigt, schluss) as kurs "
        "from kurshistorie order by isin, datum"
    ):
        reihen.setdefault(zeile["isin"], []).append(
            (zeile["datum"], Decimal(zeile["kurs"]))
        )
    return reihen


def alle_buchungen() -> list:
    """Alle Kauf- und Verkaufsbuchungen des Depots, ueber alle Papiere."""
    from .steuer.fifo import Buchung

    buchungen = []
    for z in abfrage(
        "select transaktion_id, isin, datum, art, stueck, kurs, gebuehren_eur, "
        "betrag_eur from transaktion "
        "where art in ('kauf','verkauf') and isin is not null order by datum"
    ):
        stueck = Decimal(z["stueck"] or 0)
        if not stueck:
            continue
        kurs = z["kurs"]
        if kurs is None:
            kurs = abs(Decimal(z["betrag_eur"])) / stueck
        buchungen.append(
            Buchung(
                transaktion_id=z["transaktion_id"],
                datum=z["datum"],
                art=z["art"],
                stueck=stueck,
                kurs=Decimal(kurs),
                gebuehren=Decimal(z["gebuehren_eur"] or 0),
                isin=z["isin"],
            )
        )
    return buchungen


def nachrichtenfeed(schnappschuss_id: int, tage: int, firmen_id: str | None = None,
                    anzahl: int = 400) -> list[dict]:
    """Meldungen zu den Einzelwerten eines Schnappschusses, juengste zuerst.

    Dieselbe Meldung ueber zwei Wege - Reuters ueber den Broker und Reuters
    ueber Google News - steht einmal: gleichlautende Schlagzeilen je Papier
    werden zusammengelegt, und der zuerst erschienene Eintrag bleibt.

    Wird vom Dashboard und vom MCP-Werkzeug aufgerufen. Eine zweite Fassung
    koennte anders antworten, und dann gaebe es zwei Wahrheiten.
    """
    zeilen = abfrage(
        """
        select * from (
            select distinct on (n.isin, lower(n.schlagzeile))
                   n.nachricht_id, n.isin, n.veroeffentlicht_am, n.schlagzeile,
                   n.zusammenfassung, n.anbieter, n.url, n.quelle, n.sprache,
                   n.volltext,
                   coalesce(n.firmen_id, w.firmen_id)      as firmen_id,
                   coalesce(f.name, w.name, b.rohtext_name) as firma
            from nachricht n
            join bestand b on b.isin = n.isin and b.schnappschuss_id = %(id)s
            left join wertpapier w on w.isin = n.isin
            left join firma f on f.firmen_id = coalesce(n.firmen_id, w.firmen_id)
            where n.veroeffentlicht_am >= now() - make_interval(days => %(tage)s)
              and (%(firma)s::text is null
                   or coalesce(n.firmen_id, w.firmen_id) = %(firma)s)
            order by n.isin, lower(n.schlagzeile), n.veroeffentlicht_am asc
        ) m
        order by veroeffentlicht_am desc
        limit %(anzahl)s
        """,
        {"id": schnappschuss_id, "tage": tage, "firma": firmen_id, "anzahl": anzahl},
    )
    return [
        {
            "nachricht_id": z["nachricht_id"], "isin": z["isin"],
            "firmen_id": z["firmen_id"], "firma": z["firma"],
            "veroeffentlicht_am": z["veroeffentlicht_am"].isoformat(),
            "schlagzeile": z["schlagzeile"], "zusammenfassung": z["zusammenfassung"],
            "anbieter": z["anbieter"], "url": z["url"],
            "quelle": z["quelle"], "sprache": z["sprache"],
            # Leer, wo die Quelle nur eine Schlagzeile liefert - also bei der
            # Presse. Gefuellt bei den Pflichtmeldungen der SEC.
            "volltext": z["volltext"],
        }
        for z in zeilen
    ]


def nachrichtenzahl_je_firma(schnappschuss_id: int, tage: int) -> dict[str, int]:
    """Wie viele Meldungen jede Firma im Fenster hat - ungedeckelt.

    Der Feed selbst ist gedeckelt; die Auswahl auf der Seite soll trotzdem
    die ganze Zahl nennen, sonst zaehlte sie nur, was oben ankam.
    """
    zeilen = abfrage(
        """
        select firmen_id, count(*) as anzahl from (
            select distinct on (n.isin, lower(n.schlagzeile))
                   coalesce(n.firmen_id, w.firmen_id) as firmen_id
            from nachricht n
            join bestand b on b.isin = n.isin and b.schnappschuss_id = %(id)s
            left join wertpapier w on w.isin = n.isin
            where n.veroeffentlicht_am >= now() - make_interval(days => %(tage)s)
        ) m group by firmen_id
        """,
        {"id": schnappschuss_id, "tage": tage},
    )
    return {z["firmen_id"]: z["anzahl"] for z in zeilen}


def nachrichtenstand() -> list[dict]:
    """Je Weg: wann zuletzt abgerufen wurde und wie viele Meldungen es gibt."""
    return [
        {"quelle": z["quelle"], "stand": z["stand"].isoformat(), "anzahl": z["anzahl"]}
        for z in abfrage(
            "select quelle, max(abgerufen_am) as stand, count(*) as anzahl "
            "from nachricht group by quelle order by quelle"
        )
    ]

