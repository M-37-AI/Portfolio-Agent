"""Von einem Namen aus der Bestandsdatei zu einer ISIN - oder zu nichts.

Bestandsdateien von Fonds nennen keine ISIN. iShares liefert in der deutschen
Fassung Emittententicker, Name, Sektor, Land und Waehrung - und sonst nichts.
Damit ist jede Firma, die nur ueber einen Fonds im Depot steckt, dem Broker
gegenueber namenlos: seine Stammdaten haengen an der ISIN. Marktkapitalisierung,
Indexzugehoerigkeit, Beschreibung - alles bleibt leer.

Dieses Modul schliesst die Luecke ueber die Suche des Brokers, die auf Namen
geht. Es entscheidet, welcher Suchtreffer zu einem Namen aus der Bestandsdatei
gehoert - **und wann keiner gehoert.**

**Warum das nicht der Suche allein ueberlassen wird.** Die Suche des Brokers
ist eine Teilzeichenkettensuche mit eigener Rangfolge. Auf "KLA" antwortet sie
mit KLA, Klarna, Klaveness, Klassik Radio; auf "TAKE" mit Take-Two und Takeda.
Den ersten Treffer zu nehmen hiesse, die Rangfolge einer fremden Suche fuer
eine Aussage ueber das eigene Depot zu halten. Deshalb schlaegt die Suche nur
vor, und hier wird geprueft.

**Woran geprueft wird.** An drei Dingen, die unabhaengig voneinander in den
Daten stehen:

1. *Der Name.* Verglichen werden Stammformen, nicht Zeichenketten - dieselbe
   Normalisierung, die auch die Durchschau traegt. Die Bestandsdatei kuerzt bei
   34 Zeichen ("ARM HOLDINGS AMERICAN DEPOSITARY S"), deshalb gilt auch ein
   Praefix in beide Richtungen.
2. *Das Land.* Die Bestandsdatei nennt es, der Broker auch. Widersprechen sie
   sich, ist es eine andere Firma - das wirft die halbe Trefferliste raus.
3. *Die Gattung.* "CLASS A" gehoert zu "(A)", nicht zu "(C)". Ohne diese Regel
   wuerde Alphabet C auf Alphabet A gebucht.

**Hinterlegungsscheine.** Bleiben danach mehrere Treffer, ist es fast immer ein
Papier und sein Hinterlegungsschein: Broadcom als Aktie (US11135F1012) und als
kanadisches CDR (CA11134P1009), ASML in Amsterdam und als ADR in New York. Sie
unterscheiden sich nicht im Namen, wohl aber darin, dass ein Hinterlegungs-
schein in einem anderen Land begeben wird als dem Sitzland der Firma. Genau
das entscheidet: Land der ISIN gleich Sitzland heisst Aktie, ungleich heisst
Hinterlegungsschein.

**Was uebrig bleibt, bleibt uebrig.** Was sich nicht belegen laesst, bekommt
keine ISIN. Der Broker fuehrt AMD als "AMD" und nicht als "Advanced Micro
Devices", und viele chinesische, indische und japanische Nebenwerte fuehrt er
gar nicht - dort endet nicht die Sorgfalt, sondern das Anlageuniversum des
Brokers. Eine erfundene Zuordnung waere schlimmer als eine leere Zelle: die
leere Zelle sieht man.

Das Modul kennt weder Netz noch Datenbank. Die Suche wird hereingereicht, und
damit ist die Entscheidung gegen erfundene Faelle pruefbar.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from .normalisierung import praefixe, stammform

#: Kuerzeste Anfrage, die noch gestellt wird, wenn die volle Stammform nichts
#: findet. Unterhalb davon liefert eine Teilzeichenkettensuche Rauschen: "COR"
#: trifft jede Corporation. Die volle Stammform wird immer gefragt, auch wenn
#: sie kuerzer ist - "KLA" und "PDD" sind Namen, keine Fragmente.
MINDESTLAENGE = 4

#: So viele Anfragen je Firma hoechstens. Aus "SPACE EXPLORATION TECHNOLOGIES
#: COR" waeren es sonst vier, und die vierte ("SPACE") faengt nur noch Rauschen.
HOECHSTZAHL_ANFRAGEN = 3

#: Dieselbe Sache, anders geschrieben. Nur belegte Paare stehen hier: die
#: Bestandsdateien sagen "Vereinigte Staaten", der Broker "USA". Alles andere
#: schreiben beide gleich, und was hier fehlt, gilt als Widerspruch.
_LANDPAARE: frozenset[tuple[str, str]] = frozenset(
    {
        ("VEREINIGTE STAATEN", "USA"),
        ("VEREINIGTES KOENIGREICH", "UK"),
        ("VEREINIGTES KOENIGREICH", "GROSSBRITANNIEN"),
        ("KOREA", "SUEDKOREA"),
        ("KOREA", "KOREA SUED"),
        ("HONGKONG", "HONG KONG"),
        ("TSCHECHIEN", "TSCHECHISCHE REPUBLIK"),
    }
)

#: Land ohne Aussagekraft. iShares schreibt "-", wo nichts bekannt ist, und
#: "Europäische Union" bei ueberstaatlichen Emittenten. Beides widerspricht
#: keinem Sitzland - es sagt nur nichts.
_LAND_OHNE_AUSSAGE = frozenset({"", "-", "--", "EUROPAEISCHE UNION", "N/A"})

#: Gattungszusaetze, wie die Bestandsdateien und der Broker sie schreiben.
_GATTUNG_KLAMMER = re.compile(r"\((A|B|C|ADR|CDR|GDR)\)")
_GATTUNG_KLASSE = re.compile(r"\bCLASS\s+([A-C])\b")
_HINTERLEGT = re.compile(
    r"\b(ADR|ADS|GDR|CDR|AMERICAN DEPOSITARY|DEPOSITARY (SHARE|RECEIPT)|"
    r"REPRESENTING|SPONS)\b"
)


def _vergleichbar(land: str | None) -> str:
    """Land auf eine vergleichbare Form bringen (Umlaute, Grossschreibung)."""
    if not land:
        return ""
    text = land.strip().upper()
    for um, ersatz in (("Ä", "AE"), ("Ö", "OE"), ("Ü", "UE")):
        text = text.replace(um, ersatz)
    return re.sub(r"[^A-Z ]+", " ", text).strip()


def laender_passen(aus_datei: str | None, des_brokers: frozenset[str] | set[str]) -> bool:
    """Ob sich Bestandsdatei und Broker im Land nicht widersprechen.

    Fehlt eine der beiden Angaben, gibt es keinen Widerspruch - und damit auch
    kein Argument. Geprueft wird gegen *alle* Landesmarken des Treffers: der
    Broker markiert ein ADR mit Sitzland *und* Handelsland.
    """
    datei = _vergleichbar(aus_datei)
    if datei in _LAND_OHNE_AUSSAGE:
        return True
    marken = {_vergleichbar(m) for m in des_brokers} - _LAND_OHNE_AUSSAGE
    if not marken:
        return True
    return any(
        marke == datei or (datei, marke) in _LANDPAARE or (marke, datei) in _LANDPAARE
        for marke in marken
    )


def gattung(bezeichnung: str) -> str | None:
    """Der Gattungszusatz einer Bezeichnung, so weit einer erkennbar ist.

    "ALPHABET CLASS C" und "Alphabet (C)" ergeben beide "C", "PDD HOLDINGS ADS"
    und "Pinduoduo (ADR)" beide "ADR". Ohne Zusatz: None - und None passt nur
    zu None, sonst waere die Stammaktie mit jedem Hinterlegungsschein
    verwechselbar.
    """
    text = bezeichnung.upper()
    if treffer := _GATTUNG_KLAMMER.search(text):
        wert = treffer.group(1)
        return "ADR" if wert in {"ADR", "CDR", "GDR"} else wert
    if _HINTERLEGT.search(text):
        return "ADR"
    if treffer := _GATTUNG_KLASSE.search(text):
        return treffer.group(1)
    return None


@dataclass(frozen=True)
class Kandidat:
    """Ein Suchtreffer des Brokers, so weit er hier gebraucht wird."""

    name: str
    isin: str
    #: Landesmarken aus dem Suchtreffer.
    laender: frozenset[str] = frozenset()
    #: Sitzland aus den Stammdaten, zweistellig ("US"). Erst nach einer
    #: zweiten Abfrage bekannt und nur noetig, wenn der Name nicht entscheidet.
    sitzland: str | None = None


@dataclass(frozen=True)
class Namenstreffer:
    """Das Ergebnis: eine ISIN mit Begruendung, oder keine mit Grund."""

    rohtext: str
    stammform: str
    isin: str | None = None
    name: str | None = None
    #: Die Anfrage, die den Treffer brachte. Kuerzer als die Stammform heisst:
    #: die volle Bezeichnung fand nichts, gekuerzt wurde von hinten.
    frage: str | None = None
    begruendung: str = ""
    #: Wahr, wenn die volle Stammform beidseitig gleich war. Bei einem
    #: Praefixtreffer ist die Zuordnung belegt, aber nicht bewiesen.
    genau: bool = False
    #: Gefuellt, wenn ohne Sitzland nicht zu entscheiden war. Der Aufrufer holt
    #: die Stammdaten dieser ISINs nach und fragt noch einmal.
    unentschieden: tuple[str, ...] = field(default_factory=tuple)

    @property
    def gefunden(self) -> bool:
        return self.isin is not None


def anfragen(rohtext: str) -> list[str]:
    """Die Anfragen zu einem Namen, von der vollen Stammform abwaerts.

    Die Suche des Brokers findet Teilzeichenketten, keine Aehnlichkeiten:
    "COSTCO WHOLESALE" liefert nichts, "COSTCO" liefert Costco. Deshalb wird
    von hinten gekuerzt - Firmennamen wachsen nach rechts.

    Die volle Stammform steht immer an erster Stelle, auch wenn sie kuerzer als
    ``MINDESTLAENGE`` ist. Die Schranke gilt nur fuer Kuerzungen: "KLA" ist ein
    Name, das "KLA" aus "KLASSIK RADIO" waere ein Fragment.
    """
    stamm = stammform(rohtext)
    if not stamm:
        return []
    weitere = [
        p for p in praefixe(stamm)[1:] if len(p) >= MINDESTLAENGE
    ]
    return [stamm, *weitere][:HOECHSTZAHL_ANFRAGEN]


def namen_passen(stamm_kandidat: str, stamm_gesucht: str) -> bool:
    """Ob zwei Stammformen dieselbe Firma bezeichnen koennen.

    Verglichen wird immer gegen die *volle* Stammform, nie gegen die gekuerzte
    Anfrage. Sonst liesse die Anfrage "TAKE" auch Takeda durch, weil beide mit
    denselben vier Buchstaben beginnen.

    Ein Praefix gilt in beide Richtungen: die Bestandsdatei kuerzt bei 34
    Zeichen ("ARM HOLDINGS AMERICAN DEPOSITARY S"), der Broker kuerzt
    seinerseits ("Automatic Data Process" fuer Automatic Data Processing).

    Ein *einzelnes* Wort muss dabei ganz sein, mehrere Woerter nicht. Der
    Grund ist die Fehlerwahrscheinlichkeit: "KLA" steckt in Klarna, Klaveness
    und Klassik Radio, "CORE" in CoreWeave und CoreCivic - ein Wort allein
    belegt nichts. Wer dagegen "AUTOMATIC DATA PROCESS" trifft, hat zwei
    weitere Woerter am Stueck getroffen; dass dahinter eine andere Firma
    steht, ist keine ernsthafte Moeglichkeit mehr.
    """
    if not stamm_kandidat or not stamm_gesucht:
        return False
    if stamm_kandidat == stamm_gesucht:
        return True
    kurz, lang = sorted((stamm_kandidat, stamm_gesucht), key=len)
    if not lang.startswith(kurz):
        return False
    return lang[len(kurz)] == " " or " " in kurz


def _ist_hinterlegungsschein(kandidat: Kandidat) -> bool | None:
    """Ob die ISIN in einem anderen Land begeben wurde als dem Sitzland.

    Ein Hinterlegungsschein ist ein Papier auf ein Papier: eine US-ISIN auf
    eine niederlaendische Firma (ASML), eine kanadische auf eine
    amerikanische (Broadcom CDR). Das Sitzland kommt aus den Stammdaten; ohne
    Stammdaten gibt es keine Antwort, und None heisst hier "unbekannt", nicht
    "nein".
    """
    if not kandidat.sitzland or len(kandidat.isin) < 2:
        return None
    return kandidat.isin[:2].upper() != kandidat.sitzland.strip().upper()


def waehle(
    rohtext: str, land_aus_datei: str | None, kandidaten: list[Kandidat],
    frage: str | None = None,
) -> Namenstreffer:
    """Entscheidet, welcher Kandidat zu ``rohtext`` gehoert - oder keiner.

    Die Stufen bauen aufeinander auf: erst der Name, dann das Land, dann die
    Gattung, zuletzt der Hinterlegungsschein. Jede Stufe darf nur ausschliessen,
    keine hinzufuegen. Bleibt am Ende genau einer, ist er es; bleiben mehrere,
    gibt es keine Antwort.
    """
    stamm = stammform(rohtext)
    if not stamm:
        return Namenstreffer(rohtext=rohtext, stammform=stamm, frage=frage,
                             begruendung="Keine Stammform zu bilden.")

    # Stufe 1: der Name. Gegen die volle Stammform, nicht gegen die Anfrage.
    nach_namen = [k for k in kandidaten if namen_passen(stammform(k.name), stamm)]
    if not nach_namen:
        return Namenstreffer(
            rohtext=rohtext, stammform=stamm, frage=frage,
            begruendung=(
                f"{len(kandidaten)} Treffer, keiner mit passendem Namen "
                f"(gesucht: {stamm!r})."
                if kandidaten else "Die Suche fand nichts."
            ),
        )

    # Stufe 2: das Land. Ein Widerspruch schliesst aus - mit einer Ausnahme.
    #
    # Die beiden Quellen meinen nicht dasselbe: die Bestandsdatei nennt das
    # Land der Notierung, der Broker den Sitz der Firma. Seagate notiert in
    # New York und sitzt in Irland, Ferrovial notiert in Madrid und sitzt seit
    # 2023 in Amsterdam, NXP notiert in New York und sitzt in Eindhoven. Bei
    # einem Widerspruch ist das die haeufigere Erklaerung als "zwei Firmen".
    #
    # Deshalb hebt ein exakt gleicher Name den Widerspruch auf - aber nur er,
    # und nur wenn er einzeln dasteht. Ein blosser Praefixtreffer wird
    # weiterhin am Land geprueft: "Coca-Cola" ist nicht "Coca Cola
    # Europacific", und dort ist das Land das einzige, was beide trennt.
    nach_land = [k for k in nach_namen if laender_passen(land_aus_datei, k.laender)]
    land_weicht_ab = False
    if not nach_land:
        namensgleich = [k for k in nach_namen if stammform(k.name) == stamm]
        if len(namensgleich) != 1:
            return Namenstreffer(
                rohtext=rohtext, stammform=stamm, frage=frage,
                begruendung=(
                    f"{len(nach_namen)} Namenstreffer, aber keiner aus "
                    f"{land_aus_datei!r}"
                    + ("." if not namensgleich else
                       f"; {len(namensgleich)} davon namensgleich, also nicht "
                       "zu unterscheiden.")
                ),
            )
        nach_land = namensgleich
        land_weicht_ab = True

    # Stufe 3: die genaue Stammform schlaegt den blossen Praefix. So gewinnt
    # Intel gegen Intellia und KLA gegen Klarna, ohne dass eine Rangfolge
    # geraten werden muesste.
    genau = [k for k in nach_land if stammform(k.name) == stamm]
    engere = genau or nach_land

    # Stufe 4: die Gattung. "CLASS A" gehoert zu "(A)"; ohne Zusatz gehoert es
    # zum Papier ohne Zusatz.
    gesucht = gattung(rohtext)
    passend = [k for k in engere if gattung(k.name) == gesucht]
    ueber_gattung = bool(passend) and len(passend) < len(engere)
    if passend:
        engere = passend

    if len(engere) == 1:
        gewaehlt = engere[0]
        return Namenstreffer(
            rohtext=rohtext, stammform=stamm, isin=gewaehlt.isin,
            name=gewaehlt.name, frage=frage, genau=bool(genau),
            begruendung=_begruendung(stamm, gewaehlt, bool(genau),
                                     gesucht if ueber_gattung else None,
                                     land_weicht_ab, land_aus_datei),
        )

    # Stufe 5: Papier oder Hinterlegungsschein. Nur hier werden Stammdaten
    # gebraucht; fehlen sie, sagt der Aufrufer sie zu und fragt noch einmal.
    if any(k.sitzland for k in engere):
        will_schein = gesucht == "ADR"
        uebrig = [
            k for k in engere
            if (schein := _ist_hinterlegungsschein(k)) is not None
            and schein == will_schein
        ]
        if len(uebrig) == 1:
            gewaehlt = uebrig[0]
            art = "Hinterlegungsschein" if will_schein else "Aktie"
            return Namenstreffer(
                rohtext=rohtext, stammform=stamm, isin=gewaehlt.isin,
                name=gewaehlt.name, frage=frage, genau=bool(genau),
                begruendung=(
                    f"{gewaehlt.name!r} als {art}: ISIN-Land "
                    f"{gewaehlt.isin[:2]} zu Sitzland {gewaehlt.sitzland}."
                ),
            )
        return Namenstreffer(
            rohtext=rohtext, stammform=stamm, frage=frage,
            begruendung=(
                f"{len(engere)} gleichwertige Treffer, auch das Sitzland "
                f"entscheidet nicht: {', '.join(k.name for k in engere)}."
            ),
        )

    # Ohne Stammdaten ist hier Schluss - der Aufrufer kann sie nachholen.
    return Namenstreffer(
        rohtext=rohtext, stammform=stamm, frage=frage,
        unentschieden=tuple(k.isin for k in engere),
        begruendung=(
            f"{len(engere)} gleichnamige Treffer; ohne Sitzland ist Aktie von "
            f"Hinterlegungsschein nicht zu trennen: "
            f"{', '.join(k.name for k in engere)}."
        ),
    )


def _begruendung(
    stamm: str, gewaehlt: Kandidat, genau: bool, ueber_gattung: str | None,
    land_weicht_ab: bool = False, land_aus_datei: str | None = None,
) -> str:
    """Nennt nur, was tatsaechlich geprueft wurde.

    Die Gattung steht nur dann dabei, wenn sie einen Mitbewerber ausgeschlossen
    hat. Sie zu nennen, wo ohnehin nur ein Treffer uebrig war, waere eine
    Begruendung fuer einen Schritt, den es nicht gab - und eine Begruendung,
    die mehr behauptet als sie traegt, ist schlimmer als keine.
    """
    teile = [
        f"{gewaehlt.name!r} ({gewaehlt.isin})",
        "Stammform gleich" if genau else f"Stammform als Praefix zu {stamm!r}",
    ]
    if gewaehlt.laender:
        teile.append(f"Land {'/'.join(sorted(gewaehlt.laender))}")
    if ueber_gattung:
        teile.append(f"Gattung {ueber_gattung} schliesst die anderen aus")
    if land_weicht_ab:
        teile.append(
            f"Land weicht ab (Datei: {land_aus_datei}, Broker: "
            f"{'/'.join(sorted(gewaehlt.laender)) or 'ohne Angabe'}) - "
            "uebernommen, weil der Name genau uebereinstimmt; ueblicherweise "
            "nennt die Datei die Notierung und der Broker den Sitz"
        )
    return ", ".join(teile)
