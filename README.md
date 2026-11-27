# Portfolio Agent

Ein MCP-Server, der ein einzelnes Depot bei Trade Republic so aufbereitet, dass
ein Sprachmodell sinnvoll darüber reden kann — und der genau da aufhört, wo er
anfangen würde zu raten.

Er läuft auf einem Mac mini und wird nicht über eine eigene Oberfläche bedient,
sondern über Claude Code.

---

## Die Leitentscheidung: rechnen und lesen sind zwei Berufe

**Gerechnet wird deterministisch.** Gewichte, Überschneidungen, Abweichung von
der Sollstruktur, Steuerlage, Kosten. Das sind Zahlen mit genau einem richtigen
Ergebnis; ein Modell, das sie schätzt, ist ein Fehler, kein Feature. Diese
Zahlen kommen aus dem Server, und jedes Werkzeug führt seinen Rechenweg mit,
damit das Modell ihn wiedergeben kann, statt ihn zu erfinden.

**Gelesen wird vom Modell.** Geschäftsberichte, Ad-hoc-Meldungen, Factsheets,
Basisinformationsblätter. Unstrukturierter Text, aus dem strukturierte Fakten
werden, mit denen die Rechenschicht weiterarbeitet.

Kein Werkzeug gibt eine Empfehlung zurück. Werkzeuge geben Zahlen und Texte
zurück; die Bewertung ist Sache des Modells — und wird protokolliert.

---

## Warum die kanonische Firma zuerst kommt

Die Emittenten schreiben dasselbe Unternehmen unterschiedlich: `NVIDIA CORP`,
`Nvidia Corporation`, `NVIDIA`. Solange das drei Zeichenketten sind, ist die
Durchschau unmöglich. Deshalb steht die Zuordnung vor jedem Werkzeug.

**Die kanonische Einheit ist die Firma, nicht das Wertpapier.** Alphabet A und
Alphabet C sind zwei ISINs und ein Klumpenrisiko. Wer auf ISIN-Ebene aggregiert,
misst genau das falsch, worum es geht. Das Schema kennt deshalb drei Ebenen:
Wertpapier, Unternehmen, Klassifikation.

Zugeordnet wird über die ISIN, wo der Emittent sie mitliefert. Sonst über den
Namen, in dieser Reihenfolge: Rechtsformen und Gattungszusätze fallen weg, dann
exakte Stammform, dann Kürzen von hinten — Firmennamen wachsen nach rechts,
anders als deutsche Substantive — zuletzt unscharf für Tippfehler. **Unscharfe
Treffer werden als unsicher markiert, nicht stillschweigend übernommen**, und
die Durchschau reicht diese Markierung bis zur Antwort durch.

Kasse, Derivate und Sicherheiten sind keine Firmen. Die Abgrenzung läuft über
die *Stellung* des Wortes, nicht sein bloßes Vorkommen: `USD CASH` ist Kasse,
`Cash America International` ist eine Firma. Ein Filter, der nur nach dem Wort
`CASH` sucht, wirft die Firma weg.

**Die Zuordnung kennt keine Datenbank.** Sie arbeitet auf Text und einem
übergebenen Index und ist deshalb ohne Postgres prüfbar. Der Rohtext jeder
Bestandszeile bleibt erhalten, damit eine bessere Zuordnung später ohne erneuten
Abruf nachgerechnet werden kann.

Der Prüflauf steht nicht auf erfundenen Beispielen: er läuft gegen echte
Schreibweisen aus einer iShares-Bestandsdatei mit 1272 Zeilen. Das hat drei
Fehler zutage gefördert, die ohne echte Daten nicht aufgefallen wären — siehe
[Was die echten Daten gelehrt haben](#was-die-echten-daten-gelehrt-haben).

---

## Warum die Durchschau nicht aufgeht

```
Effektives Gewicht(Firma) = ( Σ Wert(Fonds) × Gewicht(Firma im Fonds)
                              + Direktbestand(Firma) ) / Gesamtwert
```

Die Formel ist trivial. Die Ehrlichkeit ist die Arbeit.

**Swapbasierte Fonds werden nicht durchgerechnet.** In ihrer Bestandsdatei steht
der Trägerkorb — beliebige Aktien, die die Bank als Sicherheit hält —, nicht das
Indexexposure. Wer den durchrechnet, bekommt eine Zahl heraus, die aussieht wie
ein Ergebnis und keines ist. Solche Positionen werden über eine hinterlegte
Indexzusammensetzung aufgelöst oder mit Begründung als nicht durchschaubar
ausgewiesen.

**Fondsreste bleiben Rest.** Bestandsdateien summieren sich fast nie auf 100 %.
Der Rest ist Kasse im Fonds, Derivate, Wertpapierleihe, Kleinstpositionen. Er
wird gezeigt und nicht auf die Firmen verteilt. Eine Durchschau, die immer
aufgeht, lügt.

Was dagegen stimmen muss: Aufgelöstes plus Nicht-Aufgelöstes ergibt exakt den
Gesamtwert. Der Fondsrest wird als Differenz gebildet, nicht aus Gewichten
hochgerechnet; jede Antwort trägt das Feld `probe_geht_auf`. Deshalb wird
durchgehend mit `Decimal` gerechnet — in einer Rechenschicht, die deterministisch
sein soll, würden Gleitkommareste als Fondsrest erscheinen.

Wo eine Klassifikation fehlt, sagt die Verdichtung das, statt eine Null
auszugeben. Eine Firma ohne Sektor unter „Sonstige" zu buchen erzeugt einen
Sektor, den es nicht gibt; sie wegzulassen verschiebt alle übrigen Quoten nach
oben.

Die Zielallokation kommt von Hand. Sie ist die eine Eingabe, die kein Modell
treffen darf — deshalb wird sie nur gelesen und nirgends hergeleitet. Ist keine
hinterlegt, sagt das Werkzeug das und erfindet keine.

---

## Warum der Abruf ein Schnappschuss ist

Es gibt keine offizielle Schnittstelle bei Trade Republic. Nutzbar ist die
interne über `pytr`: nur lesend, mit Telefonnummer, PIN, 2FA und Gerätekopplung.

Der Zustand ist ein **Schnappschuss pro Tag**, kein Live-Durchgriff. Ein Modell,
das in einer Analyse zwanzig Werkzeugaufrufe macht, darf nicht zwanzigmal beim
Broker anklopfen. Nebeneffekt: der Server bleibt benutzbar, wenn die
Schnittstelle sich dreht — dann sind die Zahlen eben von gestern, was bei einem
Depot vollkommen reicht.

**Der Abruf ist austauschbar.** Alles Weitere hängt an den Tabellen, nicht an
`pytr`. Fällt der Zugang weg, werden Positionen als CSV eingepflegt und Kurse von
einem regulären Anbieter geholt, und die Durchschau funktioniert unverändert.
Das ist nicht behauptet, sondern belegt: die CSV-Quelle bedient dieselbe
Schnittstelle und wird im Betrieb genauso verwendet.

Die Fondsbestände kommen von den Emittenten selbst, die sie täglich als CSV
veröffentlichen: strukturiert und offiziell, kein Scraping. Gebaut sind die
Parser für iShares, Xtrackers, Amundi und SPDR — die Häuser eines üblichen
deutschen Retail-Depots. Nicht für alle: jeder Parser ist Pflege, und ein Parser
für ein Haus, das man nicht hält, ist Pflege ohne Gegenwert. Ein weiteres Haus
aufzunehmen heißt, in `abruf/emittenten/__init__.py` einen Eintrag zu ergänzen.

Gelesen wird über die **Kopfzeile, nicht über Spaltenpositionen**. Emittenten
schieben Spalten, benennen sie um und hängen neue an; ein Parser, der die fünfte
Spalte liest, fällt beim nächsten Umbau lautlos auf falsche Zahlen. Ein Parser,
der seine Spalten sucht, bricht stattdessen laut ab — und das ist das gewünschte
Verhalten.

### Was die echten Daten gelehrt haben

Der Parser wurde gegen eine echte iShares-Bestandsdatei geprüft. Drei Fehler,
die ohne sie im Code geblieben wären:

1. **Die Spalten-Aliasse lagen in einer Menge.** Ihre Rangfolge ging verloren, und
   der Parser las je nach Programmlauf die Ticker- statt der Namensspalte —
   `NVDA` statt `NVIDIA CORP`. Der Prüflauf bestand trotzdem, weil er zufällig
   die richtige Reihenfolge erwischte.
2. **Die deutsche Fassung kommt mit Komma als Trennzeichen *und* Dezimalkomma.**
   Ohne Gegenprobe wären alle Gewichte um den Faktor 100 daneben gewesen, und
   zwar lautlos, weil jede einzelne Zeile plausibel aussah. Der Parser prüft
   deshalb sein eigenes Ergebnis: summieren die Gewichte nicht auf ungefähr
   100 %, bricht er ab.
3. **`F5` ist eine Firma, kein Restposten** — sie sieht nur aus wie eine
   Verfallangabe. Umgekehrt schreibt iShares Terminkontrakte ohne das Wort
   „Future": `S&P500 EMINI SEP 26`. Wer auf das Wort filtert, übersieht sie.

Alle drei Fälle stehen jetzt im Prüflauf.

---

## Warum die Steuersätze in der Datenbank stehen

Der Teil, in dem deutsche Anleger real Geld liegenlassen. Der Broker führt die
Steuer automatisch ab; der Wert liegt in der Planung davor: Ausschöpfung des
Sparerpauschbetrags über das Jahr, Stand der beiden Verlustverrechnungstöpfe,
Teilfreistellung bei Aktienfonds, Vorabpauschale zum Jahreswechsel, und die
FIFO-Lage je Position.

Sätze und Freibeträge stehen als Parameter **mit Gültigkeitszeitraum** in der
Datenbank, nicht als Konstante im Code. Ein Satz im Code hält bis zum nächsten
Jahressteuergesetz und rechnet danach still falsch weiter — an den Zahlen sieht
das niemand.

Drei Stellen, an denen die naive Rechnung falsch ist und dieser Server es nicht:

- **FIFO statt Durchschnittskurs.** Was ein Teilverkauf kostet, hängt daran,
  welche Tranche zuerst dran ist (§ 20 Abs. 4 Satz 7 EStG). Ein Prüflauf stellt
  beide Rechenwege ausdrücklich gegenüber, weil genau das der Unterschied ist.
- **Die Verlusttöpfe sind asymmetrisch.** Verluste aus Aktienverkäufen dürfen nur
  mit Gewinnen aus Aktienverkäufen verrechnet werden (§ 20 Abs. 6 Satz 4 EStG);
  sonstige Verluste mit allem. Ein Aktienverlusttopf hilft einem Fondsgewinn
  nicht.
- **Kirchensteuer mindert ihre eigene Bemessungsgrundlage.** Der Nenner lautet
  (4 + k), nicht 4 — 27,996 % Gesamtbelastung statt der naiven 28,375 %.

Fehlt ein Basiszins, wird keine Vorabpauschale gerechnet. Eine geratene wäre
schlimmer als keine. Dasselbe gilt für eine fehlende TER und für fehlende
Meldungen des Brokers: sie werden ausgewiesen, nicht angenommen.

Es ist eine Analyse, keine Steuerberatung. Maßgeblich ist die Abrechnung des
Brokers.

---

## Warum das Logbuch Aussagen ablehnt

Jede Einschätzung des Modells wird mit Zeitstempel, Begründung, Kursstand und
Prüfdatum weggeschrieben; nach Ablauf wird ausgewertet, was daraus geworden ist.
Ein Werkzeug, das über die eigene Trefferquote Buch führt, ist der Punkt der
Übung, nicht eine Nebenfunktion.

Angenommen werden nur falsifizierbare Aussagen: **eine Richtung, ein Bezug, ein
Datum.**

- „Tech ist ambitioniert bewertet" wird abgelehnt — nicht weil es falsch wäre,
  sondern weil es weder falsch noch richtig werden kann.
- „Position X liegt am 31.12. unter Y EUR" wird angenommen.

Die Ablehnung nennt, was fehlt, und benennt Wörter, die bewerten, ohne zu messen.
Sie ist kein Fehler, sondern die Aufforderung, die Aussage prüfbar zu machen.

Der Kursstand bei Eintragung ist Pflicht, weil eine Richtungsaussage („fällt bis
Jahresende") ohne Bezugspunkt später nicht auswertbar wäre. Ist kein Kurs
erfasst, wird die Prognose abgelehnt, statt sie hinterher unentscheidbar zu
finden.

Abgelehnte Aussagen werden mitgeschrieben. Wer nur die angenommenen zählt, führt
eine geschönte Statistik: die interessante Zahl ist, wieviel von dem, was ein
Modell sagen will, überhaupt prüfbar ist. Nicht prüfbare Prognosen zählen nicht
in die Quote und werden gesondert ausgewiesen — als verfehlt zu buchen wäre
ebenso falsch wie als eingetroffen.

---

## Warum kein Docker

Was erst nach der Anmeldung startet, steht nach einem Systemupdate still. Alles
läuft direkt auf dem Mac mini; die Dienste liegen als **LaunchDaemon** in
`/Library/LaunchDaemons`, nicht als LaunchAgent im Benutzerverzeichnis — nur von
dort starten sie beim Booten, ohne dass sich jemand anmeldet.

Migrationen laufen beim Start: ein Programmstand, der eine neue Spalte braucht,
holt sie sich selbst. Eine nachträglich geänderte Migration wird als Prüfsummen-
fehler abgelehnt, weil sie ein stiller Schemaunterschied zwischen Entwicklung
und Betrieb wäre.

Der nächtliche Abzug ist **plain SQL mit `--column-inserts`**, gzip-komprimiert.
Ein Eigenformat braucht in zehn Jahren ein passendes `pg_restore`; eine
Textdatei braucht einen Editor. Bei der Größenordnung eines einzelnen Depots
kostet die Lesbarkeit nichts.

Entwicklung und Betrieb liegen in getrennten Datenbanken. Demo-Seed und
Zurücksetzen verweigern in `betrieb` den Dienst, solange man sie nicht
ausdrücklich zwingt.

**Zugangsdaten gehören nicht ins Verzeichnis des Projekts.** Gelesen wird aus
`~/.config/portfolio-agent/.env`. Eine `.env` im Projekt wird bewusst nicht
gesucht: was nicht gefunden wird, kann auch nicht versehentlich eingecheckt
werden.

---

## Was bewusst fehlt

Keine Ordererteilung. Der Server handelt nicht — nicht weil es technisch
unmöglich wäre, sondern weil eine undokumentierte Schnittstelle ohne
Testumgebung kein Ort für automatische Ordererteilung ist. Der Agent
analysiert; auf „Kaufen" drückt ein Mensch.

Keine Kursprognose, kein Backtest, keine Signale. Das ist ein anderes Produkt.

Keine Mehrbenutzerfähigkeit: ein Depot, eine Person. Keine Weitergabe als
laufender Dienst; Anlageberatung ist erlaubnispflichtig. Weitergegeben wird
höchstens der Code, und im Sprachgebrauch heißt es Analyse.

---

# Betriebsanleitung

## Einrichten

Voraussetzungen: macOS, Python ≥ 3.12 über `uv`, PostgreSQL.

```bash
# 1. Zugangsdaten anlegen - außerhalb des Projekts
mkdir -p ~/.config/portfolio-agent
cp .env.example ~/.config/portfolio-agent/.env
chmod 600 ~/.config/portfolio-agent/.env
$EDITOR ~/.config/portfolio-agent/.env

# 2. Datenbanken anlegen
createdb portfolio_agent_entwicklung
createdb portfolio_agent_betrieb

# 3. Abhängigkeiten und Schema
uv sync --all-extras
uv run skripte/migrieren.py

# 4. Prüflauf - läuft ohne Datenbank
uv run pytest -q

# 5. Demo-Seed: zeigt den Punkt des Projekts in einer Zahl
uv run skripte/seeden.py
```

Der Demo-Seed arbeitet mit absichtlich unvollständigen Fondsbeständen. Er ist
erst dann ein guter Seed, wenn er zeigt, was die Durchschau *nicht* auflösen
konnte:

```
  NVIDIA steht im Depotauszug mit 3.000,00 EUR = 8,57 %.
  Effektiv, durch alle Fonds hindurch, sind es 4.496,00 EUR = 12,85 %
  aus 4 Quellen.

  Alphabet A und C sind zwei ISINs und ein Klumpen: 8,06 % statt
  sichtbarer 5,71 %.

  aufgeloest       41,37 % (14.478,00 EUR)
  nicht aufgeloest 58,63 % (20.522,00 EUR)
      fondsrest                15.458,80 EUR   44,17 %
      swapbasiert               5.000,00 EUR   14,29 %
      ...
  Probe (Teile = Ganzes):                        True
```

## Das Dashboard

Sieben Reiter, und der erste ist die Hauptansicht:

| Reiter | beantwortet |
|---|---|
| **Portfolio** | Was halte ich wirklich? — Kennzahlen, Verlauf, Ergebnisbeitrag und die Durchschau nach Firma, Sektor und Land |
| **Finanzdaten** | Wie steht es um die Firmen? — Kennzahlen vom Broker, Abschlüsse von der SEC, Kurs und Dividenden |
| **Nachrichten** | Was wird berichtet? — Meldungen zu den Einzelwerten aus Broker und Google News |
| **Analyse** | Was fällt auf? — Struktur in Kennzahlen, Befunde mit Schwelle, das Regelwerk samt dem, was nichts ergab, und die Zielallokation |
| **Steuer** | Was kostet mich das? |
| **Einschätzungen** | Was habe ich gesagt, und stimmte es? |
| **Betrieb** | Läuft der Abruf? Welche Belege liegen vor? |

Die Durchschau nach Firma steht vorn, weil sie die einzige Ansicht ist, die
sagt, was man tatsächlich hält. Der Depotauszug sagt es nicht: dieselbe Firma
über mehrere Fonds verteilt sieht dort aus wie mehrere kleine Positionen.

**Eine Seite „Positionen" gab es, und sie ist weg.** Sie zeigte den
Depotauszug als Ring, eine Positionsliste mit Nachrichten und Terminen je
Papier und die Zuordnungsleiter. Der Ring zeigte Positionen, nicht Firmen —
genau die Sicht, die dieses Projekt für unzureichend hält —, die Nachrichten
haben inzwischen eine eigene Seite, die Termine stehen bei den Finanzdaten.
Was die Seite berechnete, gibt es weiter: `/api/positionen`, `/api/zuordnung`
und `/api/position/{isin}` antworten wie zuvor, und das MCP-Werkzeug
`position_detail` liefert Nachrichten, Termine und Fondsbestandteile an Claude
Code. Die Zuordnungsleiter hat im Moment keine Anzeige mehr; wer sie braucht,
findet sie im Werkzeug `durchschau` und in der API.

### Was auf der ersten Seite steht — und was nicht

Der Reiter beantwortet vier Fragen in dieser Reihenfolge: *was ist es wert*
(Kopfzeile), *wie ist es gelaufen* (Verlauf), *woran lag das* (Ergebnisbeitrag,
zugeklappt), *woraus besteht es* (Durchschau).

Weggefallen sind drei Zahlen, die dastanden, weil sie sich rechnen ließen:

- **Effektive Anzahl** (Kehrwert des Herfindahl-Index). Sie ist die
  interessantere Konzentrationszahl, aber sie erklärt sich nicht selbst — „12
  von 181" liest sich wie ein Fehler, bis jemand den Index erklärt hat. Größte
  Firma und Top 5 sagen dasselbe in einer Sprache, die keine Fußnote braucht.
  Gerechnet wird sie weiter; das MCP-Werkzeug gibt sie aus.
- **Aktives Gewicht.** Ohne hinterlegte Zielallokation ist es leer, und mit
  einer gehört es neben die Zielallokation, nicht auf die Übersicht.
- **Die Box „Nicht aufgelöst".** Sie erklärte auf einem Dutzend Zeilen, was in
  der Kopfzeile in einer Zahl steht: 99,89 % zurückgeführt, der Rest ist Kasse
  und Fondsrest. Die Zahl bleibt, samt Probe; die Predigt geht.

**„Durchgeschaut" heißt jetzt „Auf Firmen zurückgeführt".** Das alte Wort
sagte, dass etwas passiert ist, nicht was — und die Zahl daneben war dadurch
nicht zu lesen.

### Die Spalten der Firmentabelle

**Firma · Sektor · Herkunft · Gewicht (mit Balken) · Wert · Wertentwicklung.**

Sektor und Herkunft stehen direkt neben dem Namen, weil sie ihn beschreiben;
die drei Zahlenspalten folgen als Block. Der Sektor steht so da, wie die
Quelle ihn nennt — Broker und Emittent haben je ihr eigenes Vokabular, und ob
„IT" und „Informationstechnologie" dasselbe meinen, ist eine Wertung, die dem
Leser zusteht und nicht der Tabelle (dazu unten mehr). Wo kein Sektor bekannt
ist, bleibt die Zelle leer: ein Strich sähe aus wie eine Angabe. Der Balken steht in der Gewichtsspalte,
unmittelbar neben seiner Zahl. Hinter dem Firmennamen stand er zwei Spalten
von ihr entfernt und legte sich außerdem als getönte Fläche unter die Schrift.

**Die Herkunft ist ein Wort.** „Aktie", „ETF" oder beides — Rocket Lab steht
als „Aktie · ETF". Der Fondsname stand dort schon und kostete 24 Zeichen je
Zeile für eine Auskunft, die in 181 Zeilen nur zweimal verschieden ausfällt.
Er steht jetzt im Tooltip der Zelle, mit ISIN und bei geteilter Herkunft mit
den Anteilen (Rocket Lab: 99,5 % Aktie, 0,5 % NASDAQ-ETF) — und nach einem
Klick auf die Zeile im Block unter der Tabelle. Bloßer Text, keine Rahmen,
keine Punkte: Marken setzen jede Zeile unter Spannung, und über 181 Zeilen
ergibt das eine Perlenkette, in der nichts mehr hervorsticht. „Aktie", nicht
„Direktbestand": es sagt dasselbe, benennt die Sache statt der Verwahrform
und ist kürzer.

**Der Leerraum liegt in einer Spalte, nicht in jeder.** Die Tabelle reicht
bis zum rechten Rand wie jede Karte der Seite. Was das Fenster breiter ist
als der Inhalt, verteilte der Browser bisher anteilig auf alle Spalten; auf
1.900 Pixeln stand die Herkunft dann eine Handbreit vom Namen entfernt, den
sie beschreibt. Jetzt dehnt sich allein die Herkunftsspalte: ihr Wort steht
links, direkt hinter dem Namen, und Gewicht, Wert und Wertentwicklung bleiben
rechts als Block beieinander. Ein Zwischenweg — die Tabelle nur so breit wie
ihr Inhalt — war kurz drin und flog wieder raus: eine Karte, die als einzige
nicht bis zum Rand reicht, sieht aus wie ein Versehen.

### Warum die Herkunftsfarben eigene Töne sind

Unterschieden werden die Arten über die Schriftfarbe — Aktie grün, ETF blau.
Drei Dinge waren dabei zu prüfen und nicht zu schätzen:

1. **Eine Farbe, die als Fläche reicht, reicht als Schrift nicht.** Die
   Datenmarke `--serie` liegt bei 2,74:1 gegen die Kartenfläche, `--kat-1` bei
   4,30:1 — für 11px-Schrift ist beides zu wenig. Die Herkunftstöne liegen über
   4,5:1 in beiden Modi und stehen mit ihrem Kontrastwert im Stylesheet.
2. **Zwei Blautöne gehen nicht.** „Hellblau und Dunkelblau" war die
   naheliegende Wahl und fiel durch: ΔE 14,2 gegen eine Schwelle von 15, also
   selbst mit vollem Farbsehen kaum zu trennen. Ein Türkis daneben ging aus
   demselben Grund nicht. Grün/Blau/Orange besteht alle Prüfungen, auch bei
   Farbsehschwäche und über alle Paare hinweg.
3. **Mehr als zwei Töne gibt es nicht — und braucht es nicht.** Eine Weile
   hatte jeder Fonds seine eigene Farbe (grün, blau, orange, dann Schluss).
   Ein vierter Ton, der sich von den vorhandenen unterscheiden ließe *und* als
   11px-Schrift lesbar bliebe, existiert nicht. Seit die Spalte nur noch die
   Art nennt, ist das kein Verlust: welcher Fonds es ist, steht im Tooltip und
   im Block unter der Tabelle.

Die Farbe trägt die Auskunft nie allein — das Wort steht daneben.

**Und eine Falle, die zweimal zugeschnappt ist:** `display: flex` auf einem
`td` nimmt die Zelle aus dem Tabellenmodell heraus. Eine feste Höhe wirkt dann
nicht mehr als Mindesthöhe der Zeile, sondern als Höhe eines Kastens, zu der
der Innenabstand noch addiert wird — aus 40 Pixeln werden 56, und der
Zeilenrhythmus über 181 Zeilen ist hin. Ausgerichtet wird deshalb in einem
Wrapper (`.zellinhalt`), nicht in der Zelle selbst.

### Die Achsen: drei statt fünf

**Größe** ist keine eigene Ansicht mehr, sondern ein Band über der
Firmentabelle. Fünf Gruppen in fester Reihenfolge, ein Farbton von dunkel nach
hell — die Größe ist eine Ordnung, keine Auswahl. Als eigener Reiter war sie
fünf Zeilen, für die man die Seite wechseln musste.

**Währung** ist ganz entfallen. Sie sagte fast nichts, was das Sitzland nicht
schon sagt, und wo sie abweicht, ist die Währung des Handelsplatzes nicht das
Risiko, das man meint.

**Land** ist ein Ring. Anteile eines Ganzen, wenige Gruppen — genau der Fall,
den ein Ring trägt. Sechs Länder einzeln, der Rest gebündelt.

**Sektor** klappt alles unter 2 % weg. Ohne das stehen 33 Zeilen unter einem
Prozent unter den großen sechs und lassen sie aussehen wie einen unter vielen.

### Der Ergebnisbeitrag — zugeklappt, aber mit Schild

Er steht direkt unter dem Verlauf, weil er dieselbe Frage weiterführt: der
Verlauf sagt, wie das Depot gelaufen ist, der Beitrag sagt, woran das lag.
Zugeklappt, weil das die zweite Frage ist. Im Klappkopf steht trotzdem die
Kurzfassung — „ViaSat trägt +20,15 % von +29,52 %" —, denn ein zugeklappter
Block ohne Inhaltsangabe ist eine Tür ohne Schild.

Aufgeklappt trennt er **Getragen von** und **Gebremst von** statt Vorzeichen
zum Suchen, und die Positionen dazwischen stehen als eine Zeile mit ihrer
Summe. Vorher standen dort Gedankenstriche in Spalten, die für diese Zeilen
nichts hatten; jetzt trägt jede Spalte in jeder Zeile etwas.

### Die Zeitachse — zwei Renditen, und beide stimmen

Ohne Zeit gibt es keine Rendite, nur eine Momentaufnahme. Die Kurshistorie holt
der tägliche Abruf über das Abo `aggregateHistoryLight`; der Name, den `pytr`
anbietet (`aggregateHistory`), ist abgeschaltet.

Die Historie steht in einer **eigenen Tabelle**, getrennt von den
Tagesschlusskursen. Dort stehen bereinigte Kurse — um Splits und Ausschüttungen
korrigiert —, mit denen Renditen gerechnet werden; in `kurs` steht der
unbereinigte Kurs, mit dem der Depotwert bewertet wird. Beides in eine Tabelle
zu legen wäre der naheliegende und falsche Weg: ein bereinigter Kurs von
vorgestern neben einem unbereinigten von heute erzeugt an der Nahtstelle einen
Sprung, den es nie gegeben hat.

**Zeitgewichtet** misst die Entwicklung unabhängig davon, wann Geld hinein- oder
herausging: wie gut war die Auswahl. **Geldgewichtet** gewichtet jede Periode
mit dem Kapital, das darin steckte: was ist angekommen. Wer per Sparplan
einzahlt, bekommt regelmäßig zwei verschiedene Zahlen; keine ist richtiger.

Gemessen wird das Wertpapierdepot ohne Verrechnungskonto — ein Kauf gilt als
Zufluss, ein Verkauf als Abfluss. Wer die Überweisung aufs Konto als Zufluss
zählt, bekommt Renditesprünge an den Tagen, an denen Geld eingezahlt und noch
nicht angelegt wurde.

Der größte Rückgang wird auf dem **Renditeindex** gemessen, nicht auf dem Wert.
Sonst sähe eine Einzahlung nach dem Kurssturz wie eine Erholung aus.

**Eine Datengrenze, die zählt:** der Broker reicht genau fünf Jahre zurück. Wer
länger im Depot hat, dessen Papiere tauchen mit dem Beginn ihrer Kursreihe im
Wert auf — ohne Zufluss, also als Scheingewinn. Deshalb trägt jeder Stichtag
ein Kennzeichen, ob zu allen gehaltenen Papieren ein Kurs vorlag, und über
unvollständige Stichtage hinweg wird keine Rendite gerechnet. Die Messung
beginnt dort, wo die Reihe vollständig wird, und die Anzeige sagt ab wann.

Zwei getrennte Diagramme statt zweier Skalen auf einer Achse: Euro und ein auf
100 normierter Index haben keine gemeinsame Größenordnung, und eine zweite
Achse würde eine Beziehung behaupten, die es nicht gibt.

### Konzentration und Ergebnisbeitrag

Zwei Fragen, die vor der Rendite kommen und die ein Depotauszug nicht
beantwortet.

**Wie konzentriert ist es wirklich?** Die Zahl der Namen sagt nichts. Die
effektive Anzahl — der Kehrwert des Herfindahl-Index — sagt, wieviele gleich
große Positionen dieselbe Streuung ergäben. Sie wird zweimal gerechnet, auf
Positionsebene und nach der Durchschau, und der Unterschied ist die eigentliche
Auskunft: ein Depot aus vier ETFs sieht auf Positionsebene konzentriert aus und
ist es nicht, eines aus vier Einzelaktien sieht genauso aus und ist es sehr wohl.

**Woher kam das Ergebnis?** Nicht die Rendite je Position, sondern ihr Anteil
daran. Eine 5-Prozent-Position mit +100 % bewegt weniger als eine
25-Prozent-Position mit +30 %. Die Beiträge addieren sich zur Gesamtrendite —
das ist ihre Probe, und sie wird angezeigt. Beiträge stehen nur für Positionen
mit belastbarem Einstand; was fehlt, wird als Deckungsgrad ausgewiesen und
nicht als Beitrag null verbucht.

Dazu das **aktive Gewicht**: die halbe Summe der absoluten Abweichungen von der
Zielallokation. Null heißt deckungsgleich, eins heißt kein gemeinsamer Titel.
Ohne Sollvorgabe steht dort keine Null, sondern keine Aussage.

### Wertentwicklung — auch für das, was im ETF steckt

Der Einstand kommt aus derselben FIFO-Lage, die auch ein Teilverkauf ansetzen
würde. Der Buchgewinn sagt damit dasselbe wie die Steuerrechnung und nicht
ungefähr dasselbe.

Für den Teil einer Firma, der über einen Fonds hereinkommt, gibt es keinen
Einstand auf Firmenebene — gekauft wurde der Fonds. Angesetzt wird deshalb der
**anteilige Einstand des Fonds**: Gewicht der Firma im Fonds mal dessen
Anschaffungskosten. Daraus folgt zwingend, dass dieser Teil die **Rendite des
Fonds** trägt und nicht die des Unternehmens. NVIDIA kann 60 % gestiegen sein,
während der Fonds 20 % gemacht hat — hier stehen die 20 %, weil das der Ertrag
auf das eingesetzte Geld ist. Solche Zeilen tragen die Marke „Fondsrendite".

Es ist eine Näherung, und zwar an einer benennbaren Stelle: das Gewicht der
Firma im Fonds ist das von heute, früher war es ein anderes.

Zwei Schranken:

- Quellen ohne belastbaren Einstand werden übersprungen. Deckt der Rest weniger
  als die Hälfte des Firmengewichts ab, wird **keine** Rendite ausgewiesen —
  Rocket Lab stand mit +50 % da, weil der Direktbestand keinen Einstand hatte
  und nur ein Fondssplitter von 0,5 % übrig blieb. Diese Zahl sah aus wie eine
  Aussage über die Position und war keine.
- Der Buchgewinn im Kopf summiert nur über Positionen mit belastbarem Einstand
  und nennt daneben, wieviel des Depots das abdeckt.

### Mehr Klassifikation — aus dem, was ohnehin durch die Leitung kommt

Der Broker liefert in den Stammdaten mehr, als lange genutzt wurde:
Marktkapitalisierung, Indexzugehörigkeit, WKN und Ticker. Daraus kommt die
Achse **Größe** (Mega/Large/Mid/Small/Micro Cap). Ihre Grenzen sind eine
Konvention und stehen deshalb im Namen der Klasse; die Marktkapitalisierung
selbst wird mitgeführt, damit sich die Einteilung anders ziehen lässt.

### Von einem Namen zu einer ISIN — und wo der Weg endet

Firmen, die nur über einen Fonds im Depot stecken, hatten lange keine
Marktkapitalisierung: die deutschen iShares-Dateien führen **keine
ISIN-Spalte**. Sie nennen Emittententicker, Name, Sektor, Anlageklasse,
Marktwert, Gewichtung, Standort und Marktwährung — und sonst nichts. Damit war
jede solche Firma dem Broker gegenüber namenlos, denn seine Stammdaten hängen
an der ISIN. Im echten Depot betraf das **166 von 181 Firmen und 20,84 % des
Depotwerts**, die auf der Achse „Größe" unter „(nicht klassifiziert)" standen.

Der Weg dorthin führt über die **Namenssuche** des Brokers. Sie schlägt vor;
entschieden wird in `zuordnung/namenssuche.py`.

**Warum das nicht der Suche allein überlassen wird.** Sie ist eine
Teilzeichenkettensuche mit eigener Rangfolge. Auf „KLA" antwortet sie mit KLA,
Klarna, Klaveness und Klassik Radio; auf „TAKE" mit Take-Two und Takeda. Den
ersten Treffer zu nehmen hieße, die Rangfolge einer fremden Suche für eine
Aussage über das eigene Depot zu halten.

Geprüft wird an drei Dingen, die unabhängig voneinander in den Daten stehen:

1. **Der Name.** Verglichen werden Stammformen, dieselbe Normalisierung, die
   auch die Durchschau trägt. Ein *einzelnes* Wort muss dabei ganz sein,
   mehrere Wörter nicht: „KLA" steckt in Klarna, „CORE" in CoreWeave — ein Wort
   allein belegt nichts. Wer dagegen „AUTOMATIC DATA PROCESS" trifft, hat zwei
   weitere Wörter am Stück getroffen.
2. **Das Land.** Widersprechen sich Datei und Broker, ist es eine andere Firma
   — das wirft die halbe Trefferliste weg. Mit einer Ausnahme, siehe unten.
3. **Die Gattung.** „CLASS A" gehört zu „(A)", nicht zu „(C)". Ohne diese Regel
   liefe Alphabet C auf Alphabet A.

**Suchen wird gekürzt, geprüft wird ungekürzt.** „COSTCO WHOLESALE" liefert
nichts, „COSTCO" liefert Costco — also wird von hinten gekürzt, weil
Firmennamen nach rechts wachsen. Geprüft wird trotzdem immer gegen die *volle*
Stammform: sonst ließe die Anfrage „TAKE" auch Takeda durch.

**Hinterlegungsscheine.** Bleiben mehrere Treffer, ist es fast immer ein Papier
und sein Hinterlegungsschein — Broadcom als Aktie (US11135F1012) und als
kanadisches CDR (CA11134P1009), ASML in Amsterdam und als ADR in New York. Im
Namen unterscheiden sie sich nicht, wohl aber darin, dass ein
Hinterlegungsschein in einem anderen Land begeben wird als dem Sitzland der
Firma. Erst dafür werden Stammdaten nachgeholt, und nur dafür.

**Sitzland ist nicht Notierungsland.** Die Bestandsdatei nennt das Land der
Notierung, der Broker den Sitz. Seagate notiert in New York und sitzt in
Irland, Ferrovial notiert in Madrid und sitzt seit 2023 in Amsterdam, NXP
notiert in New York und sitzt in Eindhoven. Bei **exakt** gleichem Namen ist
das die naheliegendere Erklärung als „zwei Firmen", und das Land verliert sein
Vetorecht — der Hinweis steht dann in der Begründung. Bei einem bloßen
Präfixtreffer bleibt das Veto: „Coca-Cola" ist nicht „Coca-Cola Europacific
Partners", und dort ist das Land das einzige, was beide trennt.

**Das Ergebnis am echten Depot:** 125 von 166 Firmen belegt. „(nicht
klassifiziert)" fiel von **20,84 % auf 2,28 %** des Depotwerts. Nebenbei
räumte das die Achsen auf: die Sektorgruppe „IT" mit 43 Firmen verschwand,
weil diese Firmen jetzt die Benennung des Brokers tragen wie alle anderen.

**Was übrig bleibt, bleibt übrig.** 41 Firmen ließen sich nicht belegen. Der
Broker führt AMD als „AMD" und nicht als „Advanced Micro Devices"; chinesische,
indische und japanische Nebenwerte führt er gar nicht. Dort endet nicht die
Sorgfalt, sondern das Anlageuniversum des Brokers. Diese Firmen stehen mit
Grund in `namenssuche_offen` und im Dashboard unter „Betrieb“ — der Unterschied
zwischen „noch nicht versucht" und „versucht und nicht belegbar" ist der
zwischen einer offenen Aufgabe und einer Grenze, und er muss sichtbar sein.

Gesucht wird **einmal je Firma**; eine ISIN ändert sich nicht. Die Stammdaten
dagegen werden bei jedem Lauf geholt, denn eine Marktkapitalisierung ändert
sich täglich. Werden die Prüfregeln besser, holt `--namen-erneut` die
abgelehnten Fälle zurück — sonst wäre die erste Ablehnung endgültig und jede
Verbesserung folgenlos.

**Weitere Quellen, die möglich wären:** SEC EDGAR ist inzwischen angebunden
(siehe „Finanzdaten"). GLEIF (LEI, Konzernmutter) und OpenFIGI
(Wertpapierstammdaten) sind ebenfalls frei zugänglich — OpenFIGI könnte über
Ticker und Börse genau die Namen auflösen, an denen die Namenssuche scheitert.

### Wertentwicklung — die drei Fälle

Der Einstand kommt aus derselben FIFO-Lage, die auch ein Teilverkauf ansetzen
würde. Der Buchgewinn sagt damit dasselbe wie die Steuerrechnung und nicht
ungefähr dasselbe.

Drei Fälle, und alle drei stehen ausdrücklich da:

- **Direkt gehalten, Historie vollständig** → Einstand, Buchgewinn absolut und
  relativ. Dividenden stehen daneben, nicht darin: geflossen und nicht
  realisiert sind verschiedene Fragen.
- **Historie unvollständig** → „kein Einstand", mit dem Grund im Tooltip. Wenn
  die erfassten Buchungen 5 Stück ergeben und im Depot 14 liegen, wäre jeder
  Einstand geraten. Übliche Ursachen: Käufe vor dem Anfang der Zeitleiste des
  Brokers, ein Aktiensplit, ein Depotübertrag.
- **Nur über Fonds gehalten** → „–". Eine Firma, die über einen ETF ins Depot
  kommt, hat keinen Einstand auf Firmenebene; gekauft wurde der Fonds, nicht
  die Firma. Steckt sie in beidem, deckt die Wertentwicklung nur den direkten
  Teil und ist als „nur direkt" markiert.

Der Buchgewinn im Kopf summiert nur über Positionen mit belastbarem Einstand —
und nennt daneben, wieviel des Depots das abdeckt. Eine Summe ohne diese Angabe
wäre eine Aussage über ein Depot, das es so nicht gibt.

Gewinn und Verlust tragen ihr Vorzeichen immer im Text; die Farbe ist die
zweite, redundante Auskunft und trägt die Aussage nie allein.

```bash
uv run skripte/oberflaeche.py       # http://127.0.0.1:8811/
```

Ursprünglich war kein eigenes Bedienbild vorgesehen — der Server sollte nur über
Claude Code laufen. Für Nachschlagen und für die Eingaben, die von Hand kommen
müssen (Zielallokation), ist eine Oberfläche das bessere Werkzeug; für Fragen,
die vorher niemand vorgesehen hat, bleibt es Claude Code.

**Sie rechnet nichts selbst.** Jeder Endpunkt ruft dieselben Funktionen auf wie
die MCP-Werkzeuge; wo hier eine Zahl steht, steht sie auch dort. Eine zweite
Rechenschicht wäre eine zweite Wahrheit. Starlette und uvicorn bringt das
MCP-SDK ohnehin mit — die Oberfläche kostet keine zusätzliche Abhängigkeit.

Die Farbe der Datenbalken ist gerechnet, nicht ausgesucht: geprüft auf
Helligkeitsband, Buntheit, Unterscheidbarkeit bei Farbfehlsichtigkeit und
Kontrast gegen beide Flächen. Meine ersten, nach Augenmaß gewählten Grüntöne
sind daran gescheitert — zu grau und untereinander nicht zu unterscheiden.
Getrennt bleiben drei Rollen: Schrift trägt Schriftfarben, Datenmarken die
Serienfarbe, Zustände die Statusfarben. Eine Statusfarbe als Serie wäre die
Behauptung, dass eine Zahl gut oder schlecht ist.

Sie hört ausschließlich auf `127.0.0.1` und kennt keine Anmeldung: wer die
Adresse erreicht, sieht das Depot. Ein Depot hinter einem Login ins Netz zu
hängen wäre ein zweites Projekt — und ein weitergegebener Dienst ist genau das,
was hier nicht entstehen soll.

### Die Herkunft steht neben dem Namen

Neben jeder Firma steht, woher ihr Gewicht kommt: aus der eigenen Aktie, aus
einem ETF, oder aus beidem. Das ist der Punkt des Projekts und gehört deshalb
in die Zeile, nicht hinter einen Klick — im echten Depot steckt Rocket Lab zu
99,5 % in der eigenen Aktie und zu 0,5 % im NASDAQ-ETF, und das war vorher
unsichtbar. Welcher Fonds und zu welchem Anteil, steht im Tooltip der Zelle
und, nach einem Klick auf die Zeile, im Block unter der Tabelle.

Ein Anteil, der nicht null ist, wird nie als „0 %" angezeigt: bei zu kleinen
Werten steht „<0,1 %". Auf null gerundet behauptete die Anzeige, eine Quelle
trage nichts bei, obwohl sie beiträgt — dasselbe Gebot wie bei der Durchschau
selbst, nur eine Stelle später.

Auf den Achsen Sektor, Land und Währung fehlt die Angabe: dort bündelt eine
Zeile viele Firmen, und eine Quellenliste sähe für jede gleich aus.

**Warum das keine eigene Spalte mehr ist.** Als Reihe von Marken in einer
eigenen Spalte stand „Direktbestand" zehnmal untereinander und trug dadurch
keine Information mehr — hervorgehoben wurde die Regel statt der Ausnahme.
Zwei Marken übereinander machten die Zeile außerdem doppelt so hoch wie ihre
Nachbarn. Jetzt ist es eine ruhige Zeile unter dem Namen; einen farbigen Punkt
bekommt nur der eigene Bestand, und ab der dritten Quelle steht „+n weitere",
mit der vollständigen Liste im Tooltip. Abgeschnitten wird die Anzeige, nicht
die Auskunft.

### Warum die Tabelle so aussieht, wie sie aussieht

Drei Entscheidungen, die man einer Tabelle nicht ansieht, wenn sie richtig
sind, und sofort, wenn sie fehlen:

- **Der Balken liegt hinter der Zeile, nicht daneben.** Als eigene Spalte
  zwischen Name und Gewicht stand er unter einer leeren Kopfzeile, zerlegte die
  Tabelle in drei Teile, die nichts miteinander zu tun hatten, und ließ den
  Namen vor einer halben Spalte Leere stehen. Als getönte Fläche hinter der
  Namensspalte kostet er weder Breite noch Höhe und beantwortet dieselbe Frage:
  wie groß ist diese Position im Vergleich zur größten?
- **Jede Zeile ist gleich hoch.** Eine Zeile, die wegen einer zweiten Marke
  doppelt so hoch wird, zerreißt den Rhythmus beim Überfliegen von 181 Zeilen.
  Was vorher eine zusätzliche Zeile kostete — die Fondsrendite, die Lücke im
  Einstand —, ist jetzt an der Zahl selbst markiert: gepunktet unterstrichen,
  wo die Rendite die des Fonds ist und nicht die des Unternehmens, mit einem
  Stern, wo nur ein Teil des Gewichts einen Einstand hat. Die Begründung steht
  im Tooltip, nicht in der Zeile.
- **Zahl und Einheit gehören zusammen.** Die deutsche Rechtschreibung verlangt
  ein geschütztes Leerzeichen vor „%" und „€". In einer dicktengleichen Schrift
  ist das eine volle Zeichenbreite und reißt „22,88" und „%" auseinander.
  Enger gesetzt bleibt die Regel gewahrt, und die Zahl liest sich als eine.

### Termine ja, Zahlen nein — wo die Grenze des Brokers liegt

Das MCP-Werkzeug `position_detail` liefert zu einem Einzelwert die jüngsten
Meldungen und den Unternehmenskalender — wann die letzten Quartalszahlen
kamen, wann die nächsten kommen, dazu Earnings Calls, Dividendentermine und
Hauptversammlungen; zu einem Fonds stattdessen die enthaltenen Unternehmen mit
Gewichten, denn zu einem Fonds gibt es keine Quartalszahlen.

**Die Grenze steht ausdrücklich dabei:** der Broker liefert die *Termine* der
Quartalsveröffentlichungen, nicht die *Zahlen*. Die Zahlen kommen seit den
Finanzdaten von der SEC, für Firmen, die dort einreichen; für die übrigen
stehen sie im Text der Meldungen und im Geschäftsbericht und werden gelesen.
Eine geratene Quartalszahl als Datenbankspalte gibt es nicht.

Der Broker hält nur die letzten zehn Meldungen je Papier — der tägliche Abruf
speichert sie kumulativ, das Archiv wächst also mit der Laufzeit.

### Der Newsfeed — drei Wege, eine Prüfung, keine Bewertung

Der Reiter „Nachrichten" zeigt die Meldungen zu den gehaltenen Einzelwerten,
jüngste zuerst, ein Kasten je Tag. Oben eine Auswahl der Firmen mit der Zahl
ihrer Meldungen im Fenster — so sagt die Auswahl, was sie bringt, bevor man
klickt. Ein Klick auf den Firmennamen in einer Zeile tut dasselbe.

**Drei Wege zu den Meldungen.** Der Broker führt je Papier die letzten zehn
Schlagzeilen eines einzigen Anbieters; das ist eine Quelle, nicht die
Nachrichtenlage. Dazu kommt Google News per RSS, je Firma eine Suche auf
Deutsch und eine auf Englisch. Und seit dem Briefing die Pflichtmeldungen bei
der SEC — 8-K und 6-K, das Ereignis im Original statt eines Berichts darüber,
und die einzigen Meldungen im Bestand, die einen Volltext mitbringen. Alles
landet in derselben Tabelle, mit dem Weg (`quelle`) als Unterscheidung —
Reuters über den Broker und Reuters über Google News sind zwei Wege zu einem
Verlag, und gleichlautende Schlagzeilen je Papier werden zusammengelegt.

**Warum Google News und nicht eine Nachrichten-API.** NewsAPI, Marketaux,
Finnhub und ihresgleichen verlangen einen Schlüssel, deckeln die Abrufe je Tag
und liefern im kostenlosen Tarif Meldungen mit einem Tag Verzögerung oder nur
amerikanische Titel. Google News bündelt Hunderte Verlage in beiden Sprachen,
die hier zählen, nennt zu jeder Meldung den Verlag und ist ohne Anmeldung
lesbar. Der Preis: keine Zusammenfassung (die „description" ist nur der Verweis
noch einmal), Verweise, die über Google umgeleitet werden, und Uhrzeiten, die
nur am Erscheinungstag echt sind — ältere Einträge tragen einen Platzhalter,
deshalb steht die Uhrzeit nur bei den Meldungen von heute.

**Eine Meldung steht unter einer Firma, weil ihre Schlagzeile die Firma
nennt.** Googles Suche ist unscharf, und das ist dort richtig, hier nicht: die
Suche nach „Arqit Quantum" brachte auch „Quantum eMotion". Deshalb prüft der
Abruf jede Schlagzeile gegen das *Kennwort* der Firma — das erste Wort des
Namens („Keysight", „Coinbase", weil Schlagzeilen so schreiben), oder die
ersten beiden, wenn das erste nichts eingrenzt („Rocket Lab", „Drone Volt").
Als eigenes Wort, nicht als Wortteil: „Spire" steckt in „inspired". Die
Prüfung ist bewusst streng. Sie verwirft lieber eine echte Meldung, in der die
Firma nur mit ihrem Kürzel steht, als dass sie eine fremde durchlässt — eine
fehlende Meldung fällt nicht auf, eine falsche schon, und sie kostet das
Vertrauen in alle anderen. Im ersten Lauf: 1.028 Meldungen zu 15 Firmen; bei
„B. Riley Financial" kamen auf Deutsch acht Einträge, keiner nannte die Firma,
alle acht flogen raus.

**Was der Feed nicht tut.** Er liest keine Artikel, erkennt keine Stimmung,
gewichtet nichts nach Wichtigkeit und fasst nichts zusammen. Das ist
Lesearbeit, und lesen ist der andere Beruf: das MCP-Werkzeug `nachrichtenfeed`
liefert dieselbe Liste an Claude Code, mit demselben Hinweis.

**Nur Einzelwerte.** Zu einem Fonds gibt es keine Nachrichten, nur zu dem, was
drinsteckt — und das sind hier 166 Firmen. Die mit abzufragen hieße 332
Anfragen je Lauf für Meldungen zu Firmen, die je ein halbes Prozent des Depots
tragen. Wer NVIDIA lesen will, findet NVIDIA in der Firmentabelle; ein
Newsfeed über den ETF hinweg ist eine andere, größere Frage.

**Der Knopf „Google News jetzt holen"** ist der eine Abruf, den das Dashboard
selbst macht: er braucht keinen Schlüssel und keine Sitzung beim Broker. Der
Brokerabruf bleibt dem täglichen Lauf vorbehalten; der holt seit diesem Stand
auch Google News, direkt nach dem Broker.

### Finanzdaten — Kennzahlen vom Broker, Abschlüsse von der SEC

Der Reiter „Finanzdaten" zeigt je Einzelwert eine Zeile — Marktkapitalisierung,
KGV, KBV, Dividendenrendite, das letzte Geschäftsjahr, der Stand der
SEC-Berichte. Ein Klick auf die Zeile klappt darunter die Tiefe auf, bei der
Firma und nicht unter der Tabelle: Gewinn je Aktie, Beta, Mitarbeiter, die
52-Wochen-Spanne und der nächste Termin als Karten; der Kurs über fünf Jahre,
Umsatz und Nettoergebnis je Jahr als Balken; dann Umsatz, Bruttogewinn,
operatives Ergebnis, Nettoergebnis, Gewinn je Aktie, operativer Cashflow,
F&E, Kasse, Bilanzsumme, Verbindlichkeiten, Eigenkapital und Aktienzahl für
zwölf Quartale oder zehn Jahre nebeneinander, dazu Dividenden. Offen ist
höchstens eine Zeile — zwei aufgeklappte Firmen übereinander liest niemand
nebeneinander.

Die Abschlusstabelle ist in vier Gruppen geteilt — Gewinn und Verlust,
Cashflow, Bilanz, Aktien —, die erste Spalte bleibt beim Rollen stehen, die
jüngste Spalte ist hervorgehoben, negative Beträge stehen rot wie überall auf
der Seite.

Die Einheit einer Zeile (Mio oder Mrd) entscheidet der Median ihrer Werte,
nicht der größte: ViaSat hat ein Jahr mit 1,1 Mrd Nettoergebnis neben neun
Jahren in Millionen, und nach dem größten Wert bemessen stünden dort neun
Mal „0,0".

**Zwei Arten von Zahlen, zwei Tabellen.** Eine Kennzahl hängt am Kurs von
heute: das KGV von morgen ist ein anderes. Sie trägt deshalb ein Datum und
wird je Tag weggeschrieben (`kennzahl`), damit eine Reihe entsteht. Ein
Abschlusswert ist eine Tatsache aus einem eingereichten Bericht: der Umsatz
des zweiten Quartals 2026 ändert sich nicht, er kommt dazu (`abschlusswert`).
Beides in eine Tabelle zu legen hieße, eine Momentaufnahme wie eine Tatsache
zu behandeln.

**Die Kennzahlen kommen vom Broker**, aus demselben Aufruf, der auch den
Unternehmenskalender liefert — in Euro, weil der Broker in Euro rechnet.
Derselbe Aufruf bringt Kursziele und Analystenurteile mit. Die werden nicht
gelesen: das sind Prognosen, und Prognosen gehören ins Logbuch, nicht neben
Tatsachen in eine Tabelle. Das Gründungsjahr wird gespeichert, aber nicht
gezeigt — der Broker nennt für Rocket Lab und Coinbase 2025, das ist das Jahr
einer Umfirmierung, keine Gründung, und eine falsche Zahl ist schlechter als
keine.

**Die Abschlüsse kommen von der SEC.** Jede Firma, die dort einreicht,
liefert ihre Berichte in XBRL, und die SEC stellt daraus je Firma eine Datei
mit allen jemals berichteten Werten bereit — kostenlos, ohne Schlüssel,
maschinenlesbar. Für US-Firmen und für ausländische Einreicher (Formular 20-F,
etwa Arqit und SEALSQ nach IFRS); nicht für Firmen, die nur in Kanada oder
Frankreich berichten (Volatus, Drone Volt, MindBio). Dort steht „kein
SEC-Emittent", und das ist eine Auskunft, keine Lücke.

Drei Dinge waren dabei zu entscheiden:

1. **Der Weg zur Firma führt über den eingetragenen Namen.** Die SEC führt
   „International Business Machines Corp", nicht „IBM". Der eingetragene Name
   kommt vom Broker mit den Kennzahlen und wird gegen das Firmenverzeichnis der
   SEC geprüft — genau, dann als Namensanfang, und jede Stufe nur, wenn sie
   genau eine Firma ergibt. Zwei passende Firmen sind kein halber Treffer,
   sondern keiner: die Zahlen der falschen Firma unter dem richtigen Namen
   wären schlimmer als keine Zahlen. Das Ergebnis steht mit Begründung in
   `firma_cik`, auch das Scheitern.
2. **Gelesen wird nur, was ein „frame" trägt.** Derselbe Quartalsumsatz
   steht in drei Berichten — im Quartalsbericht, im nächsten als Vergleich,
   im Jahresbericht. Die SEC markiert je Konzept und Zeitraum genau einen Wert
   als maßgeblich; alles andere sind Wiederholungen. Welches XBRL-Konzept eine
   Kennzahl trägt (für den Umsatz allein gibt es drei gebräuchliche), steht in
   `finanzen/konzepte.py` und an jedem Wert.
3. **Das vierte Quartal berichtet niemand.** Berichtet wird das Jahr; Q4 ist
   Jahr minus drei Quartale, und es steht als abgeleitet dabei. Cashflows
   werden obendrein seit Jahresbeginn berichtet — sechs Monate, neun Monate,
   ohne „frame" —, deshalb werden diese Zeiträume eigens gelesen und Q2 und
   Q3 daraus gerechnet; sonst hätte der operative Cashflow je Jahr nur ein
   Quartal. Das gilt für
   Beträge, die sich addieren — nicht für den Gewinn je Aktie und nicht für
   gewichtete Aktienzahlen, dort bleibt Q4 leer, weil ein abgeleiteter Wert
   falsch wäre, nicht bloß ungenau. Margen, Eigenkapitalquote und Wachstum
   zum Vorjahr sind Division und stehen kursiv als gerechnet. Wachstum von
   einer negativen Basis ist keine Zahl, die etwas sagt, und wird nicht
   gezeigt; ebenso wenig eine Quote, deren Nenner kleiner ist als ein
   Hundertstel des Zählers — Arqit hat 0,3 Mio Umsatz und 54,6 Mio Verlust,
   und „-18.628 %" sagt nichts über die Firma, nur über den Nenner.

Quartale heißen nach dem Monat, in dem sie enden, nicht nach der Zählung der
Firma: ViaSats Geschäftsjahr endet im März, sein „Q1 FY2027" steht hier als
Q2 2026. So bleibt jede Spalte eindeutig, auch wo die SEC ein Quartal einem
anderen Kalenderquartal zuordnet; die genauen Daten stehen an der Spalte.

**Die SEC verlangt eine Kontaktangabe im User-Agent** („Name email@domain").
Sie steht als `SEC_KONTAKT` in der `.env` und wird nicht erfunden und nicht
ungefragt gesetzt: ohne den Eintrag klopft der Abruf bei der SEC nicht an, die
Seite zeigt die Kennzahlen des Brokers und sagt, warum die Abschlüsse fehlen.
Mit dem Eintrag holt der tägliche Lauf die Abschlüsse nach dem Broker — und
nur, wenn seit dem letzten Mal ein neuer Bericht eingereicht wurde: die
Einreichungsliste ist klein, die Wertedatei fünf Megabyte. Der Knopf
„SEC-Abschlüsse jetzt holen" erscheint nur mit Kontakt.

Das MCP-Werkzeug `finanzdaten` liefert dieselbe Übersicht und dieselben Reihen
an Claude Code, mit Konzept und Formular an jedem Wert.

### Die Zuordnungsleiter

Die Zuordnungsleiter (`/api/zuordnung`, ohne eigene Anzeige seit die Seite
„Positionen" weg ist) sagt für jeden Euro im Depot, **wie** seine Firma
gefunden wurde — von der verlässlichsten Stufe zur unsichersten:

| Stufe | woher |
|---|---|
| Direktbestand über ISIN | Der Broker nennt die ISIN; es ist nichts zu vergleichen |
| Fondszeile über ISIN | Der Emittent liefert sie in der Bestandsdatei mit |
| Exakter Name | Stammform stimmt nach Abzug von Rechtsform und Gattungszusatz |
| Von hinten gekürzt | Tokens fielen weg, bis der Rest eindeutig war |
| Unscharfer Namensvergleich | Geraten — als unsicher markiert |

Darunter, außerhalb der Leiter und deshalb neutral eingefärbt: „Keine Firma“
(Kasse, Derivate, Sicherheiten — richtig erkannt), „Nicht zugeordnet“ und
„Nicht durchschaubar“.

Die Zahlen kommen aus derselben Rechnung wie die Durchschau — die Zuordnungsart
wandert vom Zuordner über den `Beitrag` bis in die Anzeige durch. Deshalb
summieren sich die Stufen **zwingend** auf den Depotwert und nicht nur ungefähr;
eine getrennte Auszählung könnte auseinanderlaufen, und dann gäbe es zwei
Wahrheiten.

Zwei Kanäle, zwei Größen: die Balkenlänge misst den Anteil am Depot, die Farbe
die Verlässlichkeit. Weil die Stufen eine Rangfolge haben und keine bloßen
Kategorien sind, trägt die Farbe eine Ordinalrampe — ein Farbton, monoton in der
Helligkeit, geprüft auf Stufenabstände und Kontrast gegen beide Flächen. Ein
Prüflauf stellt sicher, dass jede Zuordnungsart und jeder Restgrund eine Sprosse
hat: eine später ergänzte Art fiele sonst stillschweigend in den nächstbesten
Topf, und die Grafik zeigte eine Verteilung, die es nicht gibt.

### Beträge verbergen

Ein Schalter im Kopf blendet alles aus, woraus sich der Depotwert
zurückrechnen ließe: Beträge und Stückzahlen. Quoten, Kurse, Daten und Namen
bleiben stehen — für den Bildschirm, auf den jemand mitschaut, und für den
Blick auf die Struktur ohne die Anker der Summen.

Kurse bleiben mit Absicht sichtbar: ein Börsenkurs ist öffentlich und verrät
für sich genommen keine Position. Erst Kurs mal Stückzahl tut das, deshalb geht
die Stückzahl mit.

Verborgen wird auch, was im Fließtext steht — die Befundtexte tragen ihre
Beträge im Satz („Effektives Gewicht 12,50 % (1.234,56 EUR)"). Der Filter
verlangt eine Wortgrenze vor der Zahl; ohne sie würde „NASDAQ100 EUR (Acc)"
mitmaskiert, weil dort zufällig Ziffern vor „EUR" stehen.

Die Einstellung bleibt im Browser gespeichert.

### Das Risikoprofil — fünf Felder statt einer Zahl

Ganz oben auf der Analyse-Seite steht eine Note von 0 bis 100 und daneben die
fünf Felder, aus denen sie entsteht:

| Feld | Frage | Woraus |
|---|---|---|
| Konzentration | Auf wie wenige Namen kommt es an? | Effektive Anzahl, grösste Position |
| Schwankung | Wie stark bewegt sich das Ganze? | Jahresschwankung, gewichtetes Beta |
| Gleichlauf | Fallen die Positionen gemeinsam? | Mittlere Korrelation, Diversifikationsquote |
| Substanz | Verdienen die Firmen Geld? | Anteil mit Jahresverlust, Firmen mit knapper Kasse |
| Einseitigkeit | Hängt vieles an derselben Sache? | Grösste Gruppe nach Land, Sektor oder Thema |

**Warum nicht eine Zahl allein.** Jede Zusammenfassung wirft weg, was sie
zusammenfasst. Wer „63 von 100" liest, weiss nicht, ob das an drei Positionen
liegt, an der Schwankung oder daran, dass vier Fünftel in einem Land sitzen.
Im echten Depot ist genau das der Fall: Gleichlauf steht bei 32, Einseitigkeit
bei 92 — und nur das zweite ist ein Problem.

**Jede Umrechnung steht dabei.** Aus „37,3 % Jahresschwankung" werden nur
deshalb 55 Punkte, weil die Skala bei 10 % beginnt und bei 60 % endet. Beide
Enden stehen im Tooltip jeder Messung. Wer sie für falsch hält, ändert eine
Zeile in `management/risiko.py` und sieht sofort, was sich verschiebt.

**Gleich gewichtet.** Zu sagen, Konzentration zähle doppelt so viel wie
Substanz, wäre eine Behauptung über Risiko, die niemand belegen kann. Der
gleiche Anteil je Feld ist auch eine Konvention, aber eine, die man sofort
durchschaut.

**Was fehlt, ist nicht ruhig, sondern unbekannt.** Ein Feld ohne Zahlen bekommt
keine null Punkte, sondern fällt aus der Note heraus; wie viele Felder gemessen
wurden, steht daneben.

### „Was auffällt" — Hinweise statt Regelzeilen

Das Regelwerk sagt: „Kein Land ab 60 %, Ist 84,56 %, gerissen." Richtig, und es
hilft niemandem weiter, der nicht ohnehin weiss, warum das eine Regel ist.

Unter dem Profil steht dieselbe Sache als Satz, mit drei Teilen:

> **Auf Vereinigte Staaten entfallen 84,7 % des Depots**
> 124 Firmen, direkt und über Fonds. Konvention: unter 60 %.
> Währung, Rechtsraum und Konjunktur wirken auf diesen Teil gleichzeitig.
> Verlöre die Währung 10 %, entspräche das rechnerisch 8,5 % des Depotwerts.
> *Ist dieses Land eine bewusste Wette, oder ist es über die Fonds
> hineingewachsen?*

Lage, Bedeutung, Frage. Die Bedeutung ist immer eine Rechnung, die man
nachprüfen kann — kein Urteil. Die Frage steht da, wo bei einer Anlageberatung
ein Rat stünde.

Vier Regeln kamen dafür neu dazu: kein Land ab 60 %, kein Sektor ab 40 %,
effektive Anzahl mindestens zehn, engstes Paar im Gleichlauf unter 0,70. Die
Landesschwelle sitzt höher als die des Sektors, weil ein Depot aus Weltfonds
fast immer mehrheitlich in den Vereinigten Staaten liegt und das allein noch
kein Befund ist.

### „Was wäre, wenn" — eine Position vorher durchrechnen

Ein Formular nimmt den Namen und einen Betrag entgegen und zeigt das Depot
davor und danach: Zahl der Firmen, effektive Anzahl, grösste Position, Top 5,
grösstes Land, grösster Sektor, grösstes Thema, gewichtetes Beta, Anteil mit
Jahresverlust — und beide Risikoprofile nebeneinander.

**Der Name genügt.** Eine ISIN nachzuschlagen, um eine Frage zu stellen, ist
eine Hürde vor der Frage. Getippt wird „Global Water", und die Suche findet
den Fonds über dieselbe Stammform, mit der die Zuordnung Bestandszeilen auf
Firmen abbildet — während des Tippens erscheinen Vorschläge aus dem, was das
Depot kennt. Erkannt bringt die Position Art, Sektor, Land und Beta mit; ein
Fonds zusätzlich seinen Bestand: 4.000 Euro in einen Wasserfonds sind 94
Posten, nicht einer, und die effektive Anzahl steigt dadurch von 12 auf 17,6.

**Was nicht gefunden wird, wird nicht geraten.** Ein unbekannter Name rechnet
mit Sektor und Land von Hand, und das steht dabei. Zwei gleich gute Treffer
ergeben keine Auswahl, sondern eine Rückfrage — eine davon zu nehmen wäre
geraten, und die Rechnung sähe danach genauso aus.

**Was sich nicht rechnen lässt, steht dabei.** Gewichte und Gruppen folgen aus
Beträgen. Jahresschwankung und Gleichlauf nicht — dafür bräuchte es die
Kursreihe der geplanten Position und ihre Korrelation zum Übrigen. Diese beiden
Felder sind als „übernommen" gekennzeichnet: eine Zahl, die sich nicht ändern
konnte, sieht sonst aus wie eine, bei der nichts geschah.

Es wird nichts gespeichert und nichts vorgemerkt. Das Formular rechnet, mehr
nicht.

### Warum dort keine Empfehlung steht

Das Dashboard zeigt **Befunde** und **Einschätzungen**, und der Unterschied ist
der Kern:

*Hinweise und Befunde* sind gerechnet. „ViaSat macht 23,05 % des Depots aus"
ist eine Tatsache. Die Schwelle, ab der sie auftaucht, ist eine Konvention — sie steht
deshalb bei jedem Befund ausdrücklich dabei. Wer sie anders setzt, bekommt
andere Befunde und dieselben Zahlen. Ein Prüflauf stellt sicher, dass in keinem
Befund- und keinem Hinweistext ein Rat steht: kein „kaufen", „verkaufen",
„umschichten", „empfehlen" — und dass jede Frage eine Frage bleibt. Eine
Empfehlung setzt Anlagehorizont, übriges Vermögen und Risikotragfähigkeit
voraus, und davon weiss dieses Programm nichts.

*Einschätzungen* kommen vom Modell, landen im Prognose-Logbuch und werden nach
Ablauf ausgewertet. Dort steht die Trefferquote daneben — samt der Zahl der
abgelehnten Aussagen, denn wer nur die angenommenen zählt, führt eine geschönte
Statistik.

Einen „Kaufen"-Knopf gibt es nicht. Nicht weil er schwer zu bauen wäre: eine
Zahl mit einer Schwelle lässt sich nachrechnen, ein Rat nicht.

Ein nächster Schritt steht nur bei Befunden über das Werkzeug selbst — fehlende
Bestandsquelle, alter Schnappschuss, unscharfe Zuordnung. Der betrifft die
Datenlage, nicht das Geld.

**Das Regelwerk steht unter den Befunden.** Ein Befund sagt, was auffällt; das
Regelwerk sagt, was geprüft wurde — jede Regel mit Ist und Schwelle, auch die,
die nichts anschlagen. Ohne das zweite ist das erste nicht zu deuten: „kein
Befund" kann heißen, dass alles in Ordnung ist, oder dass nichts geprüft wurde.
Eine Regel ohne Grundlage — kein Ziel gepflegt — steht als „nicht prüfbar",
nicht als erfüllt. Wo Wert und Grenze in einer Einheit vorliegen, zeigt ein
Pegel, wie nah der Wert an der Grenze liegt; die Skala reicht bis zum
Doppelten der Grenze.

### Portfoliomanagement — die Fragen des Managers als Rechnung

Zwischen den Kennzahlen und den Befunden steht auf der Analyse ein Block, der
die Fragen beantwortet, die ein Manager zuerst stellt — aus Zahlen, die schon
da sind: Wochenkurse des Brokers, seine Kennzahlen, die Abschlüsse der SEC,
die Durchschau.

- **Volatilität und Diversifikationsquote.** Jahresvolatilität aus stetigen
  Wochenrenditen über die gemeinsamen Wochen des letzten Jahres; daneben der
  gewichtete Schnitt der Einzelvolatilitäten. Das Verhältnis der beiden ist
  die Diversifikationsquote: 1,00 hieße, die Streuung bringt nichts. Positionen
  mit weniger als 26 Wochen Kursreihe fehlen in der Rechnung, und das steht
  dabei.
- **Gewichtetes Beta** der Einzelwerte, laut Broker. Ein Beta von −7,5 für
  SEALSQ ist die Zahl des Brokers, nicht unsere; sie steht so da.
- **Firmen mit Jahresverlust**, als Anteil des Depots, mit der Angabe, für
  wie viel des Depots ein Abschluss überhaupt bekannt ist.
- **Themen.** Eine Einteilung von Hand, quer zu den Sektoren: ViaSat
  (Telekommunikation) und Rocket Lab (Raumfahrt) sind zwei Sektoren und ein
  Thema. Wieviel im Thema steckt, ist eine Wertung, die niemand für einen
  trifft — deshalb `uv run skripte/themen.py --setzen viasat="Satelliten"`,
  wie die Zielallokation. Firmen, die nur über Fonds im Depot liegen, stehen
  als eigene Gruppe.
- **Was ein Absturz kostet.** Für die drei größten Positionen: was −30 % und
  −50 % dem Depot kosten, als Anteil und in Euro. Gewicht mal Schock, mehr
  nicht — aber in Euro liest es sich anders als in Prozent.
- **Einzelwerte im Risiko.** Je Firma Beta, Volatilität, größter Rückgang der
  Kursreihe, Nettoergebnis des letzten Geschäftsjahres und die
  Kassenreichweite: Kasse geteilt durch den monatlichen Mittelabfluss, nur bei
  negativem operativem Cashflow. Eine Firma, die Mittel erwirtschaftet, „deckt
  sich selbst" — das ist keine unendliche Reichweite, sondern kein Abfluss.
- **Engste und lockerste Paare** nach Korrelation der Wochenrenditen, mit der
  Zahl gemeinsamer Wochen, und die mittlere Korrelation über alle Paare.

Vier Regeln daraus stehen im Regelwerk als Risikobudget: kein Thema ab 30 %,
gewichtetes Beta höchstens 1,5, Firmen mit Jahresverlust unter 30 % des
Depots, Kassenreichweite mindestens zwölf Monate je Firma. Konventionen wie
die anderen Schwellen — sichtbar, änderbar, und jede Regel nennt sie.

### Der Managerkommentar — das Modell liest, gekennzeichnet

Unter dem Block Portfoliomanagement steht ein Kommentar in Prosa: Lage,
Risiken, Implikationen, Fragen an den Inhaber, prüfbare Aussagen. Er kommt
von einem Sprachmodell, und genau das steht dabei — Datum, Modellname, und
die Zahlen, die es gelesen hat, werden mit dem Text gespeichert
(`kommentar`). Ein Kommentar je Tag; ältere bleiben als Archiv.

**Der Prompt macht das Modell zum Leser, nicht zum Berater.** Keine Kauf-,
Verkaufs- oder Umschichtungsanweisungen; jede Aussage nennt die Zahl, auf der
sie steht; was nicht in den Eingaben steht, weiß das Modell nicht. Am Ende
stehen zwei bis vier prüfbare Aussagen — ein Bezug, eine Richtung, ein Datum
—, die später ins Prognose-Logbuch können. Eine Prüfung des Textes merkt an,
wenn eine Formulierung wie eine Anweisung klingt oder ein Abschnitt fehlt; der
Text bleibt, der Hinweis steht daneben.

**Was das Modell sieht:** Struktur, Risikokennzahlen, Themen, Regelwerk,
Befunde, die Einzelwerte mit ihren Risikozahlen — Gewichte in Prozent, keine
Beträge in Euro, solange `KOMMENTAR_MIT_BETRAEGEN` nicht auf ja steht. Die
Depotgröße geht ein Modell nichts an, die Gewichte tragen dieselbe Auskunft.

**Welches Modell, steht in der `.env`:** `KOMMENTAR_MODELL=anthropic:claude-sonnet-5`
mit `ANTHROPIC_API_KEY`, oder `ollama:<modell>` für ein Modell auf dem eigenen
Rechner — dann verlässt nichts den Rechner. Ohne Eintrag gibt es keinen Knopf
und die Seite sagt, warum. Ein Kommentar lässt sich auch von Hand ablegen:
`uv run skripte/kommentar.py --aus-datei text.md --modell "…"` — so ist der
erste entstanden, in einer Claude-Code-Sitzung, in der das Modell den Prompt
gelesen hat; der Modellname sagt es.

Das MCP-Werkzeug `kommentar` liefert den jüngsten Kommentar an Claude Code,
`risikoprofil` die fünf Felder samt Hinweisen, und `position_pruefen` rechnet
eine geplante Position durch, ohne etwas anzulegen.

### Das Morgen-Briefing — was vor dem Prompt gerechnet wird

Der Newsfeed liefert an zwei Tagen 316 Meldungen zu 15 Firmen. Davon sind
34 reine Kursmeldungen ("IonQ-Aktie unter 38-Tage-Linie"), 29 kommen von
Anbietern, die im Feed dieses Depots nur Erzeugtes liefern, und die
IBM-NASA-Mondmeldung steht fünfzehnmal da, in zwei Sprachen von fünfzehn
Verlagen. Ein Modell, das darauf ein Briefing schreiben soll, verbringt seine
Arbeit mit Aufräumen statt mit Lesen.

Also wird aufgeräumt, bevor es etwas sieht — und zwar rechnend, mit
Begründung, nachprüfbar:

| Schritt | Was er tut |
|---|---|
| `nachrichten/einordnung.py` | Trennt Ereignis, Einschätzung, Kurskommentar und unklar; und fragt, ob die Meldung überhaupt von der Firma handelt |
| `nachrichten/buendel.py` | Legt dieselbe Geschichte zusammen, auch über Sprachgrenzen, und zählt die Fassungen |
| `nachrichten/anbieter.py` | Schlägt nach, wer Redaktion und wer Automat ist — eine Tabelle von Hand, wie die Themen |
| `nachrichten/sec_meldungen.py` | Holt 8-K und 6-K bei der SEC: das Ereignis im Original, im Volltext |
| Tabelle `briefing_meldung` | Merkt, was gestern schon dranstand — heute ist es eine Fortsetzung, keine Neuigkeit |

Aus 316 Meldungen werden so 20 Geschichten. Was weggeräumt wurde, steht als
Zahl im Prompt: ein Filter, dessen Wirkung niemand sieht, ist einer, dem
niemand widersprechen kann.

**Warum die SEC-Meldungen den Unterschied machen.** Von hundert Meldungen
eines Tages ließ sich bei dreien der Inhalt lesen; alle anderen sind eine
Schlagzeile mit einem Verweis, der hinter einer Zustimmungsseite oder einer
Bezahlschranke endet. Eine Pflichtmeldung dagegen ist die Sache selbst,
kostenlos und vollständig, und ihr Feld `items` sagt, um welche Art Ereignis
es geht — eine Einordnung, die niemand raten muss. Zwölf der fünfzehn
Einzelwerte reichen bei der SEC ein; für die übrigen bleibt die Presse.

**Die Anbieterstufen sind eine Wertung und gehören dem Inhaber.** Dass
GuruFocus Automatentexte liefert und Reuters nicht, ist keine Zahl aus den
Daten. Deshalb eine Tabelle, mit Notiz, widersprechbar — wie die Themen und
die Zielallokation. Wer nicht eingetragen ist, gilt als Redaktion: ein
unbekannter Absender ist kein schlechter.

`uv run skripte/briefing.py --trocken` zeigt die Vorsortierung, ohne dass ein
Modell nötig ist oder irgendetwas den Rechner verlässt. Gegen den Text laufen
danach dieselben Prüfregeln wie beim Managerkommentar, erweitert um zwei: ein
Verweis, der in keiner Meldung steht, und ein Kürzel in Großbuchstaben, das
in keiner Meldung vorkam. Beides sind die einfachsten Arten, eine Quelle oder
eine Firma zu erfinden.

Der Prüfstein dafür ist echt: `tests/daten/briefing_pruefstein.json` hält 227
Meldungen aus drei Tagen fest, mit allem darin, was die Vorsortierung können
muss. An ihm misst sich jede Änderung an den Mustern.

Gelesen wird es auf der Seite **Nachrichten**, über dem Feed, den es
zusammenfasst: erst die zwanzig Geschichten, dann die dreihundert Meldungen,
aus denen sie kommen. Darüber eine Maßzeile, die genau das sagt — was im
Fenster lag, was übrig blieb, was im Volltext vorlag und was ausgelassen wurde,
mit Grund. Ohne diese Zahl hält man ein Dutzend Geschichten für alles, was
gestern passiert ist. Jede Aussage im Text zeigt auf die Meldung, aus der sie
stammt.

Geschrieben wird es auf Knopfdruck neben dem Feed — oder, wenn
`BRIEFING_IM_TAGESLAUF=ja` in der `.env` steht, vom nächtlichen Lauf gleich
mit. Wie der Schalter gerade steht, sagt die Seite **Betrieb** unter „Was
eingerichtet ist"; umgestellt wird er in der Datei, nicht auf der Seite. Der Schalter ist bewusst eigen und steht auf nein, auch bei
eingerichtetem Modell: wer den Knopf drückt, schickt die Schlagzeilen bewusst
weg; ein Dienst, der es jede Nacht unbeaufsichtigt tut, ist eine zweite
Entscheidung. Das Fenster ergibt sich dann aus der Lücke seit dem letzten
Briefing, höchstens vier Tage — fällt der Lauf übers Wochenende aus, greift der
Montag drei Tage zurück statt einen.

**Zum Weiterlesen:** [`architektur.md`](architektur.md) beschreibt das gesamte
Projekt technisch in einfacher Sprache — Bausteine, Datenweg, Tabellen,
Prüfung, Betrieb. [`newsfeed-agent-erklaert.md`](newsfeed-agent-erklaert.md)
erklärt in einfacher Sprache, wie der Agent arbeitet, wie die Qualität der
Nachrichten zustande kommt und wie die Architektur aufgebaut ist — ohne
Vorwissen lesbar. [`newsfeed-agent.md`](newsfeed-agent.md) begründet die
einzelnen Entscheidungen und enthält den System-Prompt im Wortlaut.

Über den Befunden stehen sechs Kennzahlen zur Struktur: größte Firma, Top 5
und Top 10, effektive Anzahl (nach Durchschau und auf Positionsebene — der
Unterschied ist die Auskunft), größter Sektor, größtes Land, und wie viel
direkt gehalten wird. Sie sind keine Befunde, sondern der Hintergrund, vor dem
man sie liest.

## An Claude Code anbinden

```bash
claude mcp add portfolio-agent -- \
  uv --directory "$PWD" run portfolio-agent
```

Der Server läuft auf Zuruf über stdio; er muss nicht dauerhaft laufen.
Migrationen führt er beim Start selbst aus.

Prüfen, ob er antwortet:

```bash
uv run skripte/rauchprobe.py            # alle Werkzeuge einmal aufrufen
uv run skripte/rauchprobe.py durchschau # nur eines
```

## Erstmalige Kopplung mit Trade Republic

Einmalig und interaktiv:

```bash
uv run skripte/abruf.py --koppeln
```

Genutzt wird der v2-Anmeldeweg von `pytr`. Er bestätigt die Anmeldung in der
Trade-Republic-App und braucht kein WAF-Token — der ältere Weg beschafft sich
das Token über Playwright, also über einen kompletten Chromium, nur um einen
Cookie zu holen. Auf einem Rechner, der einen Dienst trägt, ist das ein Browser
mehr, der gepflegt werden will und nach Systemupdates ausfällt.

Schaltet Trade Republic den v2-Weg ab, hilft `TR_LOGIN_V2=nein` in der `.env`;
dann ist zusätzlich `uv pip install 'pytr[playwright]'` und
`playwright install chromium` nötig.

Danach liegt der Sitzungsschlüssel in `TR_SITZUNGSDATEI`; der tägliche Lauf
braucht PIN und Telefonnummer nicht mehr. Läuft die Sitzung ab, bricht der
Abruf mit einer Meldung ab, statt auf eine Eingabe zu warten, die niemand sieht
— dann ist `--koppeln` erneut fällig.

## Den Firmenindex aufbauen

Nach dem ersten Abruf steht die Durchschau vor einem leeren Firmenindex: aus
Fondsbeständen werden **bewusst keine** Firmen automatisch angelegt. Ein
Weltfonds hält anderthalbtausend Namen; automatisch angelegt würden daraus
anderthalbtausend Beinahe-Dubletten, die jede künftige Zuordnung
verschlechtern. Direktbestände legen eine Firma an, Fondszeilen nicht.

Der Aufbau ist deshalb ein eigener, einmaliger Schritt:

```bash
uv run skripte/zuordnen.py --aufbauen --trocken   # erst ansehen
uv run skripte/zuordnen.py --aufbauen             # dann anwenden
```

Zwei Vorkehrungen gegen Dubletten: gebündelt wird nach Stammform, sodass
`NVIDIA` und `NVIDIA CORP` eine Firma ergeben; und was die bestehende Zuordnung
findet, wird als Alias auf die vorhandene Firma gelegt statt neu angelegt.
Unscharfe Treffer bleiben liegen, bis man sie mit `--auch-unscharf`
ausdrücklich übernimmt — sie raten.

Sektor, Land und Währung übernimmt der Aufbau aus den Bestandsdateien, der
tägliche Abruf zusätzlich aus den Stammdaten des Brokers.

### Warum Länder zusammengeführt werden und Sektoren nicht

Der Broker liefert das Kürzel nach ISO 3166 („US", „NL"), die Bestandsdateien
schreiben aus („Vereinigte Staaten", „Niederlande"). Nebeneinander in einer
Achse ergibt das zwei Zeilen für ein Land: im echten Depot standen **„US" mit
66,49 % und „Vereinigte Staaten" mit 18,50 %** untereinander, und die Antwort
auf „wie viel USA halte ich" war keine von beiden — sie lautet 84,56 %.

Zusammengeführt wird beim **Lesen**, nicht beim Schreiben: die Rohangabe der
Quelle bleibt in der Tabelle stehen, damit sich die Übersetzung nachvollziehen
und ändern lässt, ohne neu abzurufen.

**Warum das hier erlaubt ist und beim Sektor nicht.** Bei Sektoren wäre es eine
Wertung: dass „IT" und „Computer & Netzwerk" dasselbe meinen, ist eine
Behauptung über zwei Einteilungen, die niemand aufeinander geeicht hat. Ein
Land ist keine Einteilung, sondern ein Gegenstand — „US" und „Vereinigte
Staaten" sind nicht zwei Auffassungen, sondern zwei Schreibweisen für denselben
Staat. Das lässt sich nachschlagen statt entscheiden, und deshalb steht in
`zuordnung/laender.py` eine Tabelle und kein Verfahren.

Was nicht in der Tabelle steht, bleibt stehen, wie es kam. Eine Zeile „XY" in
der Länderachse ist eine Aufforderung, die Tabelle zu ergänzen — ein
stillschweigend nach „Sonstige" geräumtes Land wäre keine.

### Warum Sektorquoten aus zwei Quellen nicht addierbar sind

Der Broker nennt einen Sektor „Computer & Netzwerk", der Emittent nennt
denselben „IT". Beides zu summieren ergäbe eine Aufteilung, die keine der
beiden Einteilungen wiedergibt. Der Server rechnet sie deshalb **nicht**
ineinander um — das wäre eine Wertung, keine Rechnung — sondern weist unter
`klassifikationsquellen` aus, dass mehrere Benennungen im Spiel sind, und sagt
im Hinweis, dass die Gruppen nicht ohne Weiteres addierbar sind.

**Die Namenssuche hat das Problem klein gemacht, nicht gelöst.** Wo eine Firma
über ihren Namen eine ISIN bekommt, kommt ihre Klassifikation aus den
Stammdaten des Brokers und ersetzt die aus der Bestandsdatei — nicht weil der
Broker genauer wäre, sondern weil von zwei Benennungen die durchgängige die
richtige ist, und durchgängig ist seine, weil sie für jede Firma zu haben ist.
Eine von Hand gepflegte Klassifikation bleibt davon unberührt; nur der Eintrag
mit Quelle `Bestandsdatei` weicht. Im echten Depot fiel die Gruppe „IT" damit
von 43 Firmen auf null. Übrig bleiben die 41 Firmen ohne belegbare ISIN — sie
tragen weiter die Benennung des Emittenten.

Wer eine einheitliche Sektoreinteilung über alle will, pflegt sie von Hand in
`klassifikation` — wie die Zielallokation eine Eingabe, die kein Modell treffen
darf.

## Täglicher Betrieb

```bash
sudo betrieb/installieren.sh        # Dienste einrichten
sudo betrieb/installieren.sh --entfernen
```

Damit laufen drei LaunchDaemons: der Abruf um 22:30 (`RunAtLoad` fängt den Fall,
dass der Rechner zur eingestellten Zeit aus war), der Datenbankabzug um 03:15 und
das Dashboard dauerhaft auf Port 8811.

```bash
launchctl print system/de.portfolio-agent.abruf | head -20
sudo launchctl kickstart -p system/de.portfolio-agent.abruf   # sofort ausführen
tail -f ~/Library/Logs/portfolio-agent-abruf.log
```

Der Abruf wiederholt sich bei Fehlschlag dreimal mit wachsendem Abstand. Das ist
bewusst nicht über `KeepAlive` gelöst: ein Dienst, den launchd bei jedem
Fehlschlag sofort neu startet, klopft im Störungsfall im Sekundentakt beim
Broker an.

## Handgriffe

```bash
# Abruf von Hand
uv run skripte/abruf.py
uv run skripte/abruf.py --tage 0            # volle Buchungshistorie (Erstlauf)
uv run skripte/abruf.py --nur-fondsbestaende
uv run skripte/abruf.py --namen-erneut     # abgelehnte Namen noch einmal suchen
uv run skripte/abruf.py --nur-nachrichten  # nur Google News, kein Broker
uv run skripte/abruf.py --nur-finanzen     # Kennzahlen (Broker) und Abschluesse (SEC)
uv run skripte/abruf.py --nur-finanzen --cik-erneut   # SEC-Nummern noch einmal suchen

# Managerkommentar schreiben lassen (Modell laut .env) oder von Hand ablegen
uv run skripte/kommentar.py
uv run skripte/kommentar.py --trocken                  # nur den Prompt zeigen
uv run skripte/kommentar.py --aus-datei text.md --modell "Name"

# Morgen-Briefing: erst ansehen, dann schreiben lassen
uv run skripte/briefing.py --trocken       # Vorsortierung zeigen, ohne Modell
uv run skripte/briefing.py --prompt        # den vollstaendigen Prompt ausgeben
uv run skripte/briefing.py --tage 2        # festes Fenster statt der Luecke
uv run skripte/briefing.py --aus-datei text.md --modell "Name"

# Anbieterstufen pflegen (welcher Verlag Automat ist, welcher Redaktion)
uv run skripte/anbieter.py                 # gepflegte Eintraege und Arbeitsliste
uv run skripte/anbieter.py --uebernehmen   # Vorschlag zum Anfangen einspielen
uv run skripte/anbieter.py --setzen "GuruFocus=automat"

# Themen fuer die Analyse pflegen (Einteilung von Hand)
uv run skripte/themen.py
uv run skripte/themen.py --setzen viasat="Satelliten, Raumfahrt & Drohnen"

# Ohne Broker: Positionen aus CSV
uv run skripte/abruf.py --csv bestand.csv --csv-transaktionen buchungen.csv

# Eine von Hand geladene Bestandsdatei aufnehmen
uv run skripte/abruf.py --bestandsdatei iwda.csv \
    --fonds-isin IE00B4L5Y983 --emittent ishares

# Zuordnung neu rechnen, ohne etwas herunterzuladen
uv run skripte/zuordnen.py

# Dashboard von Hand starten
uv run skripte/oberflaeche.py --port 8811

# Vorabpauschale (einmal im Januar)
uv run skripte/vorabpauschale.py --jahr 2025 --trocken
uv run skripte/vorabpauschale.py --jahr 2025

# Sicherung von Hand
uv run skripte/sicherung.py --behalten 30

# Schema neu aufbauen (Entwicklung)
uv run skripte/zuruecksetzen.py --ja
```

## Fehlersuche

**Der Abruf hat nichts geholt.** Das Abrufprotokoll sagt, warum:

```sql
select lauf_am, schritt, quelle, status, meldung
from abruf_protokoll order by lauf_am desc limit 20;
```

**Eine Position erscheint als nicht aufgelöst.** Drei mögliche Gründe, und die
Durchschau nennt jeweils welchen: `swapbasiert` (Indexzusammensetzung
hinterlegen), `bestand_fehlt` (`emittent` und `bestandsquelle` in `wertpapier`
nachtragen), `unbekannte_firma` (Firma anlegen und ISIN zuordnen).

**Eine Firma taucht doppelt auf.** Dann sind zwei Firmen angelegt, wo eine
gehört. Die überzählige löschen, ihre ISINs auf die bleibende umhängen und die
belegte Schreibweise als Alias eintragen:

```sql
insert into firma_alias (alias, firmen_id, stammform, quelle)
values ('LVMH Moet Hennessy Louis Vuitton SE', 'lvmh', 'LVMH', 'manuell');
```

Danach `uv run skripte/zuordnen.py` — die Zuordnung wird auf dem gespeicherten
Rohtext neu gerechnet, ohne dass eine einzige Datei erneut geholt wird. Genau
dafür bleibt der Rohtext erhalten.

**Ein Emittent hat sein Dateiformat geändert.** Der Parser bricht laut ab und
sagt, welche Spalten er gesucht hat. Die Spaltennamen stehen in
`abruf/emittenten/__init__.py`.

**Der Server startet nicht unter Claude Code.** Auf `stdout` läuft das
MCP-Protokoll; jede Logzeile dort würde es zerstören. Alle Meldungen gehen nach
`stderr`. Beim Start scheitert am ehesten die Datenbankverbindung — dann steht
die Ursache in der Fehlermeldung.

## Lizenz

Der Code steht unter der MIT-Lizenz (siehe `LICENSE`).

Fremdes im Repo: D3 7.9.0 (ISC) liegt unverändert unter
`src/portfolio_agent/oberflaeche/static/vendor/`, mit eigener Lizenzdatei.
Installierte Abhängigkeiten behalten ihre eigenen Lizenzen; `psycopg` steht
unter LGPL-3.0 und wird nur als Paket genutzt, nicht verändert oder
mitgeliefert. `pytr` (MIT) ist optional und nur für die Kopplung mit Trade
Republic nötig.

Keine Anlageberatung: Der Agent beschreibt ein Depot, er empfiehlt nichts.
Nachrichten, Kurse und Finanzdaten gehören ihren jeweiligen Anbietern.
