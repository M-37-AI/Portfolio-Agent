# Die Architektur, in einfacher Sprache

Diese Datei beschreibt das gesamte Projekt technisch, aber ohne Fachjargon.
Sie richtet sich an jemanden, der wissen will, wie das Ding gebaut ist — nicht
an jemanden, der es bedienen will. Fürs Bedienen ist die `README.md` da, für
den Newsfeed im Besonderen `newsfeed-agent-erklaert.md`.

Stand: 16.000 Zeilen Quelltext, 4.500 Zeilen Tests, 34 Datenbanktabellen,
17 Werkzeuge für Claude Code, 28 Schnittstellen fürs Dashboard.

---

## 1. Was das Projekt ist

Ein Programm, das ein einzelnes Wertpapierdepot bei Trade Republic auswertet.
Es läuft auf einem Mac mini, der ohnehin durchgehend an ist. Es hat zwei
Ausgänge: einen für Claude Code (den MCP-Server) und einen für den Browser
(ein lokales Dashboard).

Was es **nicht** tut: keine Aufträge an die Börse, keine Kursprognosen, keine
Anlageberatung, keine Mehrbenutzerverwaltung. Es rechnet und zeigt.

### Der Satz, aus dem alles folgt

**Rechnen und lesen sind zwei Berufe.**

Gewichte, Überschneidungen, Steuerlagen, Abweichungen von der Sollstruktur —
das sind Zahlen mit genau einer richtigen Antwort. Die rechnet das Programm,
nachvollziehbar und immer gleich.

Geschäftsberichte, Pressemitteilungen, Meldungen — das ist unstrukturierter
Text, aus dem jemand Bedeutung machen muss. Das macht ein Sprachmodell.

Die Trennlinie zieht sich durch das ganze Projekt. Ein Modell, das ein Gewicht
schätzt, wäre ein Fehler. Eine Regel, die einen Geschäftsbericht deutet, wäre
Anmaßung.

---

## 2. Das Grundmuster

Fünf Sorten Bausteine, mehr gibt es nicht.

| Sorte | Was sie tut | Redet mit dem Netz? | Kennt die Datenbank? |
|---|---|---|---|
| **Holer** | Daten von außen besorgen | ja | ja |
| **Speicher** | Daten halten | nein | ist sie |
| **Rechner** | Daten hinein, Daten heraus | nein | nein |
| **Leser** | Ein Sprachmodell fragen | ja | nein |
| **Ausgeber** | Ergebnisse zeigen | nein | ja |

Der Kniff liegt bei den Rechnern. Sie bekommen alles, was sie brauchen, als
Argument übergeben und geben ein Ergebnis zurück. Sie öffnen keine
Verbindung, sie lesen keine Datei, sie kennen keine Uhrzeit.

Das hat drei Folgen:

- **Sie sind prüfbar.** 495 Tests laufen in einer halben Sekunde, ohne dass
  eine Datenbank läuft oder irgendwo angeklopft wird.
- **Sie sind nachrechenbar.** Dieselbe Eingabe ergibt dasselbe Ergebnis, heute
  und in einem Jahr.
- **Sie sind austauschbar.** Ein besseres Verfahren lässt sich einsetzen, ohne
  dass etwas anderes davon weiß.

---

## 3. Die drei Ebenen im Kern

Das ist die Entscheidung, auf der alles ruht.

Ein Depotauszug führt **Wertpapiere**. Aber die Frage „wieviel Alphabet halte
ich" lässt sich damit nicht beantworten: Alphabet A und Alphabet C sind zwei
Wertpapiere und ein Klumpenrisiko. Und wer einen ETF hält, hält Firmen, die im
Auszug gar nicht vorkommen.

Deshalb drei Ebenen:

```
   Wertpapier          was im Depot liegt (eine ISIN)
       │
       ▼
   Firma               die kanonische Einheit ("NVIDIA CORP",
       │               "Nvidia Corporation" und "NVIDIA" sind eine)
       ▼
   Klassifikation      Sektor, Land, Währung
```

Die **Firma** ist die Einheit der Analyse, nicht das Wertpapier. Wer auf
Wertpapierebene zusammenzählt, misst genau das falsch, worum es geht.

Das musste vor allem anderen gebaut werden, denn ohne kanonische Firma ist die
Durchschau durch Fonds unmöglich.

---

## 4. Der Weg der Daten

```
  Trade Republic ─┐
  CSV-Datei ──────┤
  Emittenten ─────┼──►  ABRUF  ──►  DATENBANK  ──►  RECHNER  ──┬──►  MCP-Server ──► Claude Code
  Google News ────┤     täglich     34 Tabellen     ohne DB    │
  SEC EDGAR ──────┘                      ▲                     └──►  Dashboard ──► Browser
                                         │                            (127.0.0.1)
                                  Von Hand gepflegt:
                                  Zielallokation, Klassifikation,
                                  Themen, Anbieterstufen, Steuersätze
```

Ein Sprachmodell hängt an genau zwei Stellen: es schreibt den Managerkommentar
und das Morgen-Briefing. Sonst nirgends.

---

## 5. Der Abruf

Einmal am Tag, abends um halb elf, gesteuert vom Betriebssystem
(LaunchAgent). Ein Lauf erzeugt einen **Schnappschuss**: den Stand des Depots
zu einem Stichtag.

### Warum Schnappschuss und nicht laufende Fortschreibung

Ein Depot ändert sich täglich. Wer nur den aktuellen Stand hält, kann nicht
mehr sagen, wie es letzte Woche aussah — und kann eine Rechnung von damals
nicht nachvollziehen. Jeder Lauf legt deshalb eine neue vollständige Zeile
Bestand an, nichts wird überschrieben.

### Was ein Lauf der Reihe nach tut

1. **Positionen** holen und als Schnappschuss ablegen
2. **Wertpapiere** anlegen oder ergänzen, jede Zeile einer **Firma** zuordnen
3. **Transaktionen** nachholen (nur die neuen seit dem letzten Mal)
4. **Kurse** und **Kurshistorie** speichern
5. **Dokumente** verzeichnen (Abrechnungen, Berichte)
6. **Nachrichten und Termine** vom Broker
7. **Fondsbestände** von den Emittenten, für die Durchschau
8. **Namen zu ISINs** auflösen, für Firmen, die nur im Fonds stecken
9. **Kennzahlen** je Einzelwert vom Broker
10. **Nachrichten** aus den weiteren Quellen (Google News, SEC)
11. **Abschlüsse** von der SEC

### Wenn etwas schiefgeht

Ein Fehlschlag in einem Schritt bricht den Lauf nicht ab. Was ankam, ist
gespeichert; was fehlte, steht als Warnung im **Abrufprotokoll**. Das
Dashboard hat dafür einen eigenen Reiter.

Der Grund: Die Börsendaten sind da, nur die Presse fehlt — das ist ein halber
Lauf, kein gescheiterter. Ein Programm, das dann gar nichts speichert,
bestraft den Nutzer für den Ausfall eines Dritten.

### Die Quellen sind austauschbar

Der Abruf spricht mit dem Depot über eine schmale Stelle: eine Schnittstelle
mit drei Methoden. Dahinter steckt Trade Republic — oder eine CSV-Datei, wenn
der Broker nicht mitspielt oder man das Ding ohne Zugangsdaten ausprobieren
will.

---

## 6. Die Zuordnung: von der Bestandszeile zur Firma

Der schwierigste Teil des Projekts, und der, der ohne Datenbank arbeitet.

Emittenten schreiben dieselbe Firma verschieden: „NVIDIA CORP", „Nvidia
Corporation", „NVIDIA". Solange das drei Zeichenketten sind, ist alles
Weitere falsch.

Der Weg, in dieser Reihenfolge:

1. **Über die ISIN**, wo der Emittent sie mitliefert. Eindeutig, fertig.
2. **Über den Namen**, sonst:
   - Rechtsformen und Gattungszusätze streichen („Inc.", „AG", „(A)")
   - exakte Stammform suchen
   - von hinten kürzen — Firmennamen wachsen nach rechts, anders als deutsche
     Substantive
   - zuletzt unscharf, für Tippfehler
3. **Unscharfe Treffer werden markiert**, nicht stillschweigend übernommen.

Was keine Firma ist — Kasse, Derivate, Sicherheiten — kommt in einen eigenen
Topf. Die Abgrenzung läuft über die Stellung des Wortes, nicht über sein
bloßes Vorkommen: „USD CASH" ist Kasse, „Cash America International" ist eine
Firma.

**Der Rohtext jeder Bestandszeile bleibt erhalten.** Eine bessere Zuordnung
lässt sich damit später nachrechnen, ohne noch einmal abzurufen
(`skripte/zuordnen.py`).

---

## 7. Die Durchschau

Die Hauptansicht des Dashboards, und der Grund für die kanonische Firma.

Ein ETF ist keine Position, sondern hundert. Die Durchschau löst ihn auf und
rechnet zusammen, wieviel man von jeder Firma tatsächlich hält — direkt plus
anteilig über jeden Fonds.

Zwei Ehrlichkeiten sind dabei eingebaut:

- **Was nicht aufgelöst werden konnte, wird ausgewiesen.** Wenn ein Fonds
  keine Bestandsdatei liefert, steht dort eine Quote „aufgelöst zu 99,9 %",
  nicht stillschweigend ein zu kleines Gewicht.
- **Sektorquoten aus zwei Quellen werden nicht addiert.** Der Broker nennt
  „IT", der Emittent „Computer & Netzwerk". Dass beides dasselbe meint, ist
  eine Behauptung, die niemand geprüft hat. Also erscheinen sie getrennt, mit
  einem Hinweis.

---

## 8. Die Rechenschicht im Einzelnen

Alle folgenden Module kennen weder Netz noch Datenbank.

| Thema | Wo | Was es beantwortet |
|---|---|---|
| Durchschau | `durchschau/` | Wieviel halte ich von welcher Firma, über alle Fonds hinweg? |
| Abweichung | `durchschau/abweichung.py` | Wie weit bin ich von meiner Zielallokation weg? |
| Kennzahlen | `kennzahlen.py` | Wie konzentriert ist das Depot, wer trägt das Ergebnis? |
| Wertentwicklung | `wertentwicklung.py` | Was hat eine Position gekostet, was ist sie wert? |
| Zeitachse | `zeitreihe.py` | Depotwert im Verlauf, Rendite, größter Rückgang |
| Steuer | `steuer/` | Abgeltungsteuer, FIFO, Vorabpauschale, Verlusttöpfe |
| Prognosen | `prognosen/` | Ist diese Aussage überhaupt falsifizierbar? Ist sie eingetroffen? |
| Management | `management/` | Volatilität, Beta, Korrelationen, Szenarien, Themen |
| Risikoprofil | `management/risiko.py` | Fünf Felder mit benannten Skalen, daraus eine Note |
| Hinweise | `management/hinweise.py` | Aus gerissenen Regeln werden Lage, Bedeutung, Frage |
| Simulation | `management/simulation.py` | Wie stünde das Depot nach einem Kauf? |
| Finanzen | `finanzen/` | Kennzahlen und Abschlüsse je Position, als Reihen |
| Befunde | `befunde.py` | Welche Schwelle ist gerissen? |
| Nachrichten | `nachrichten/` | Welche Meldung zählt, und wer hat sie geschrieben? |

### Ein paar Besonderheiten, die den Charakter zeigen

**Die Steuersätze stehen in der Datenbank, nicht im Programm.** Ein Steuersatz
ist eine politische Entscheidung, kein Naturgesetz; er ändert sich, und dann
soll man eine Zeile ändern, nicht neu ausliefern.

**Das Prognose-Logbuch lehnt Aussagen ab.** Wer „Nvidia wird gut laufen"
einträgt, bekommt eine Absage: Die Aussage kann nicht falsch werden. Verlangt
werden ein Bezug, eine Richtung, eine Schwelle und ein Datum. Abgelehnte
Aussagen werden trotzdem gespeichert — sie sind der Beleg, dass die Hürde
wirkt.

**Die Zeitachse zeigt zwei Renditen.** Eine, die Einzahlungen herausrechnet,
und eine, die es nicht tut. Beide stimmen, sie beantworten verschiedene
Fragen, und wer nur eine zeigt, führt in die Irre.

**Befunde sind keine Empfehlungen.** Ein Befund sagt: „Telekommunikation liegt
8,7 Punkte über der Zielquote, Schwelle ist 5." Er sagt nicht, was zu tun ist.
Das Regelwerk auf der Analyse-Seite führt neunzehn solcher Regeln mit Ist,
Schwelle und Status.

**Ein Hinweis geht einen Schritt weiter, aber nicht zwei.** Er nennt dazu, was
die Zahl bedeutet — als Rechnung: „Verlöre die Währung 10 %, entspräche das
8,5 % des Depotwerts" — und stellt die Frage, die dann zu beantworten ist.
Ein Test prüft, dass kein Hinweis anweist und jede Frage eine Frage bleibt.

**Das Risikoprofil ist eine Konvention, keine Messung.** Fünf Felder, jedes mit
zwei benannten Skalenenden, gleich gewichtet zu einer Note. Was fehlt, ist
nicht ruhig, sondern nicht messbar und fällt aus der Note heraus.

**Die Simulation rechnet, was sich rechnen lässt.** Gewichte und Gruppen folgen
aus Beträgen; Jahresschwankung und Gleichlauf bräuchten die Kursreihe einer
Position, die es noch nicht gibt. Beide Felder sind deshalb als „übernommen"
gekennzeichnet.

---

## 9. Die Datenbank

Postgres, 34 Tabellen. Grob nach Zweck:

| Gruppe | Tabellen | Inhalt |
|---|---|---|
| Kern | `wertpapier`, `firma`, `firma_alias`, `firma_isin`, `klassifikation` | Die drei Ebenen |
| Bestand | `schnappschuss`, `bestand`, `kurs`, `kurshistorie` | Was wann im Depot lag |
| Durchschau | `fondsbestand`, `fondskosten`, `indexzusammensetzung`, `zielallokation` | Was in den Fonds steckt |
| Handel | `transaktion`, `dokument` | Buchungen und Belege |
| Steuer | `steuerparameter`, `steuerabzug`, `verlusttopf`, `vorabpauschale` | Sätze und Stände |
| Nachrichten | `nachricht`, `unternehmensereignis`, `anbieterstufe` | Meldungen und Termine |
| Finanzen | `kennzahl`, `abschlusswert`, `dividende`, `firma_cik` | Zahlen der Unternehmen |
| Modelltexte | `kommentar`, `briefing_meldung`, `thema` | Was ein Modell schrieb, und wovon |
| Prognosen | `prognose`, `prognose_abgelehnt` | Das Logbuch |
| Betrieb | `abruf_protokoll`, `migration`, `namenssuche_offen`, `firma_index` | Was lief und was offen ist |

### Wie Schemaänderungen laufen

Achtzehn Migrationsdateien, durchnummeriert, werden beim Start der Reihe nach
angewendet. Jede angewendete Datei wird mit einer Prüfsumme vermerkt.

**Wer eine angewendete Migration nachträglich ändert, bekommt einen Fehler.**
Der Grund: Sonst hätten Entwicklung und Betrieb stillschweigend verschiedene
Schemata, und der Unterschied fiele erst auf, wenn eine Abfrage nicht mehr
passt. Wer etwas ändern will, legt eine neue Migration an.

### Zwei getrennte Umgebungen

`betrieb` hält die echten Daten. `entwicklung` ist zum Ausprobieren da und
lässt sich jederzeit wegwerfen (`skripte/zuruecksetzen.py`). Welche gilt,
entscheidet ein Eintrag in der Konfigurationsdatei.

---

## 10. Die zwei Ausgänge

### Der MCP-Server, für Claude Code

Siebzehn Werkzeuge. Sie geben Zahlen zurück, keine Sätze — was daraus zu
schließen ist, ist Sache des Modells, das sie aufruft.

| Werkzeug | Was es liefert |
|---|---|
| `bestand` | Die Positionen eines Stichtags |
| `durchschau`, `durchschau_firma` | Effektives Gewicht je Firma |
| `abweichung` | Abstand zur Zielallokation |
| `position_detail` | Alles zu einer Position |
| `risikoprofil` | Die fünf Felder mit ihren Zahlen und die Hinweise |
| `position_pruefen` | Wie das Depot nach einem geplanten Kauf stünde |
| `nachrichtenfeed` | Meldungen zu den Einzelwerten |
| `finanzdaten` | Kennzahlen und Abschlüsse einer Firma |
| `kommentar` | Der jüngste Text eines Modells |
| `transaktionen` | Buchungen |
| `steuerlage`, `teilverkauf` | Steuerstand und FIFO-Vorschau |
| `kosten` | Fondskosten |
| `dokument` | Belege |
| `prognose_eintragen`, `prognose_pruefen` | Das Logbuch |

Lesende Werkzeuge zuerst, schreibende zuletzt — in der Reihenfolge, in der sie
im Verzeichnis erscheinen.

### Das Dashboard, für den Browser

Eine einzige HTML-Datei, 2.576 Zeilen, ohne Framework und ohne Bauwerkzeug.
Dahinter ein kleiner Webserver mit 27 Schnittstellen.

Sieben Reiter: Portfolio, Finanzdaten, Nachrichten, Analyse, Steuer,
Einschätzungen, Betrieb.

**Er lauscht nur auf 127.0.0.1.** Das heißt: nur vom selben Rechner
erreichbar, kein Passwort nötig, aber auch von außen nicht erreichbar. Das ist
die ganze Sicherheitsarchitektur, und für ein Programm, das auf einem Rechner
in der eigenen Wohnung läuft, ist sie angemessen.

**Warum eine Datei ohne Framework.** Ein Bauwerkzeug ist eine Abhängigkeit,
die in zwei Jahren nicht mehr baut. Eine HTML-Datei öffnet sich in zehn
Jahren noch.

---

## 11. Wo Sprachmodelle vorkommen

An zwei Stellen, beide freiwillig:

- **Managerkommentar** — liest die Analyse und schreibt Lage, Risiken,
  Implikationen, Fragen an den Inhaber und prüfbare Aussagen.
- **Morgen-Briefing** — liest die vorsortierten Nachrichten. Steht auf der
  Seite Nachrichten über dem Feed; geschrieben wird es auf Knopfdruck oder,
  mit `BRIEFING_IM_TAGESLAUF=ja`, vom nächtlichen Lauf.

Beide sprechen mit dem Modell über dieselbe schmale Stelle: Systemtext rein,
Text raus. Dahinter kann die Anthropic-Schnittstelle stecken oder ein Modell
auf dem eigenen Rechner (Ollama).

Das ist auch eine Datenschutzfrage:

| Modell | Was den Rechner verlässt |
|---|---|
| Ollama | nichts |
| Anthropic | der Prompt: Firmennamen, Gewichte in Prozent, Meldungstexte |

Keine Eurobeträge, sofern nicht ausdrücklich freigeschaltet. Ohne Eintrag in
der Konfiguration gibt es keinen Text — dann sagt das Programm, warum, statt
einen zu erfinden.

**Jeder Modelltext wird mit seinem Zusammenhang gespeichert:** Datum, Modell,
Version des Prompts, die vollständige Eingabe und die Hinweise der
Prüfregeln. Ein Text ohne seine Eingabe wäre in einem Monat nicht mehr
überprüfbar.

---

## 12. Was von Hand gepflegt wird

Fünf Dinge entscheidet der Inhaber, nicht das Programm und schon gar nicht ein
Modell:

| Was | Wo | Warum |
|---|---|---|
| Zielallokation | Dashboard, Reiter Analyse | Was man anstrebt, ist eine Absicht |
| Klassifikation | Tabelle `klassifikation` | Welche Einteilung gilt, ist eine Wahl |
| Themen | `skripte/themen.py` | „Worauf setze ich" ist eine Wertung |
| Anbieterstufen | `skripte/anbieter.py` | Wer Automat ist und wer Redaktion |
| Steuersätze | Tabelle `steuerparameter` | Politik, kein Naturgesetz |

Die meisten dieser Tabellen haben ein Notizfeld. Eine Wertung ohne
Begründung lässt sich nicht widersprechen.

Die Zielallokation lässt sich als einzige im Dashboard bearbeiten. Der Server
prüft dabei nur eines: dass die Summe der Zielquoten nicht über 100 % liegt.
Ob die Aufteilung klug ist, prüft er nicht — das ist nicht seine Sache.

---

## 13. Wie geprüft wird

Vier Ebenen, von schnell nach gründlich.

**558 Tests, eine halbe Sekunde, ohne Datenbank.** Sie prüfen die Rechner. Die
größten Blöcke: Zuordnung (74), Namenssuche (37), Nachrichten (36), Prognosen
und Einordnung (je 31), Steuer (27), Risikoprofil (26).

Die Tests arbeiten mit **echten Daten**, nicht mit erfundenen: echte
Schlagzeilen aus dem Feed, echte Antworten der SEC, echte Firmennamen aus
Bestandsdateien. Erfundene Beispiele wären leichter zu bestehen und würden
nichts beweisen.

**Die Rauchprobe** (`skripte/rauchprobe.py`) startet den MCP-Server wie Claude
Code es täte und ruft jedes Werkzeug einmal auf. Sie fängt, was Tests nicht
sehen: dass die Teile zusammen laufen.

**Der Prüfstein.** Eine Datei mit 227 echten Meldungen, an der sich jede
Änderung an der Nachrichten-Vorsortierung messen muss.

**Die Prüfregeln über Modelltexten.** Anweisungen, fehlende Abschnitte,
erfundene Verweise, erfundene Kürzel.

---

## 14. Betrieb

Kein Docker. Der Grund ist unspektakulär: Was erst nach der Anmeldung startet,
steht nach einem Systemupdate still. Stattdessen drei LaunchAgents, die das
Betriebssystem selbst startet:

| Dienst | Wann |
|---|---|
| Abruf | täglich 22:30 |
| Dashboard | dauerhaft, startet neu wenn es abstürzt |
| Sicherung | täglich 3:15, als Textabzug |

Die Zugangsdaten liegen **nicht** im Projektverzeichnis, sondern in einer
Konfigurationsdatei unter `~/.config/portfolio-agent/`, nur für den eigenen
Benutzer lesbar und vom Versionsverwaltungssystem ausgeschlossen.

---

## 15. Wo was liegt

```
src/portfolio_agent/
  abruf/          Holer: Broker, CSV, Emittenten-Bestandsdateien
  zuordnung/      Rechner: von der Bestandszeile zur Firma
  durchschau/     Rechner: effektives Gewicht, Verdichtung, Abweichung
  steuer/         Rechner: Abgeltung, FIFO, Vorabpauschale
  prognosen/      Rechner: Falsifizierbarkeit, Auswertung
  management/     Rechner: Volatilität, Korrelation, Szenarien,
                  Risikoprofil, Hinweise, Simulation
  finanzen/       Holer + Rechner: SEC-Abschlüsse, Kennzahlen, Reihen
  nachrichten/    Holer + Rechner: Quellen, Einordnung, Bündelung
  kommentar/      Leser: Prompts, Modellanbindung, Prüfregeln
  server/         Ausgeber: MCP-Server und seine Werkzeuge
  oberflaeche/    Ausgeber: Dashboard (app.py + seite.html)
  speicher.py     Brücke zwischen Datenbank und Rechenschicht
  datenbank.py    Verbindung und Migrationen
  befunde.py      Regelwerk: welche Schwelle ist gerissen
  konfiguration.py

skripte/          Befehle von Hand: abruf, briefing, kommentar, themen,
                  anbieter, zuordnen, sicherung, rauchprobe, seeden …
migrationen/      18 nummerierte SQL-Dateien
tests/            23 Testdateien, dazu echte Prüfdaten unter tests/daten/
betrieb/          LaunchAgents und Installationsskript
```

---

## 16. Die Regeln, die überall gelten

Wer im Projekt etwas ändert, hält sich an diese:

- **Deutsche Bezeichner, deutsche Kommentare.** Und die Kommentare begründen
  das Warum, nicht das Was. Was der Code tut, steht im Code.
- **Rechner kennen keine Datenbank.** Wer eine braucht, gehört woandershin.
- **Was geraten würde, wird nicht gespeichert.** Ein fehlender Wert bleibt
  fehlend und wird als fehlend angezeigt.
- **Was weggefiltert wird, wird gezählt.** Ein Filter, dessen Wirkung niemand
  sieht, ist einer, dem niemand widersprechen kann.
- **Rohdaten bleiben erhalten.** Eine bessere Auswertung soll ohne neuen Abruf
  möglich sein.
- **Angewendete Migrationen werden nicht geändert.** Neue anlegen.
- **Keine Aufträge, keine Kursprognosen, keine Empfehlungen.** Das Programm
  legt Zahlen hin. Was daraus folgt, entscheidet der Inhaber.
