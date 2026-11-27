Portfolio Agent

--- PROMPT ---

Auftrag

Bau einen MCP-Server namens Portfolio Agent.
Er läuft auf einem Mac mini, der ohnehin durchgehend läuft, und wird nicht über
eine eigene Oberfläche bedient, sondern über Claude Code. Er bereitet das eigene
Depot bei Trade Republic so auf, dass ein Sprachmodell sinnvoll darüber reden
kann, und hört genau da auf, wo es anfangen würde zu raten.

Die Leitentscheidung: rechnen und lesen sind zwei Berufe.

Gerechnet wird deterministisch: Gewichte, Überschneidungen, Abweichung von der
Sollstruktur, Steuerlage, Kosten. Das sind Zahlen mit genau einem richtigen
Ergebnis; ein Modell, das sie schätzt, ist ein Fehler, kein Feature.
Gelesen wird vom Modell: Geschäftsberichte, Ad-hoc-Meldungen, Factsheets,
Basisinformationsblätter. Unstrukturierter Text, aus dem strukturierte Fakten
werden, mit denen die Rechenschicht weiterarbeitet.

Architektur

Alles läuft lokal auf dem Mac mini. Kein Docker: was erst nach der Anmeldung
startet, steht nach einem Systemupdate still.

Python ab 3.12, verwaltet mit uv. Postgres als Datenbank, getrennt für
Entwicklung und Betrieb. MCP-SDK 2.x. Dort heißt die Serverklasse MCPServer,
nicht mehr FastMCP.

Bezeichner, Tabellen- und Spaltennamen sowie Kommentare auf Deutsch. Kommentare
begründen das Warum, nicht das Was.

Der Kern

Alles hängt an der kanonischen Firma. Die Emittenten schreiben dasselbe
Unternehmen unterschiedlich (NVIDIA CORP, Nvidia Corporation, NVIDIA), und
solange das drei Zeichenketten sind, ist die Durchschau unmöglich. Bau das
zuerst, vor jedem Werkzeug.

Die kanonische Einheit ist die Firma, nicht das Wertpapier: Alphabet A und
Alphabet C sind zwei ISINs und ein Klumpenrisiko. Wer auf ISIN-Ebene
aggregiert, misst genau das falsch, worum es geht. Also drei Ebenen:
Wertpapier, Unternehmen, Klassifikation.

Die Zuordnung läuft über die ISIN, wo der Emittent sie mitliefert, sonst über
den Namen: Rechtsformen und Gattungszusätze fallen weg, dann exakte Stammform,
dann Kürzen von hinten (Firmennamen wachsen nach rechts, anders als deutsche
Substantive), zuletzt unscharf für Tippfehler; unscharfe Treffer werden
als unsicher markiert, nicht stillschweigend übernommen. Kasse, Derivate und
Sicherheiten sind keine Firmen und gehören in einen eigenen Topf; die
Abgrenzung läuft über die Stellung des Wortes, nicht sein bloßes Vorkommen
(USD CASH ist Kasse, Cash America International ist eine Firma).

Die Zuordnung kennt keine Datenbank. Sie arbeitet auf Text und einem
übergebenen Index und ist deshalb ohne Postgres prüfbar. Der Rohtext jeder
Bestandszeile bleibt erhalten, damit eine bessere Zuordnung später ohne
erneuten Abruf nachgerechnet werden kann.

Die Durchschau

    Effektives Gewicht(Firma) = ( Σ Wert(Fonds) × Gewicht(Firma im Fonds)
                                  + Direktbestand(Firma) ) / Gesamtwert

Die Formel ist trivial. Die Ehrlichkeit ist die Arbeit:

Bei swapbasierten Fonds steht in der Bestandsdatei der Trägerkorb, nicht das
Indexexposure. Wer den durchrechnet, bekommt eine Zahl heraus, die aussieht wie
ein Ergebnis und keines ist. Solche Positionen werden über die
Indexzusammensetzung aufgelöst oder als nicht durchschaubar ausgewiesen.

Bestandsdateien summieren sich fast nie auf 100 %. Der Rest ist Kasse im Fonds,
Derivate, Wertpapierleihe, Kleinstpositionen. Er wird gezeigt und nicht auf die
Firmen verteilt. Eine Durchschau, die immer aufgeht, lügt.

Stufe 1: Durchschau

Effektive Gewichte je Firma über alle Fonds und Direktbestände hinweg, dazu die
Angabe, wieviel des Depots überhaupt aufgelöst werden konnte. Wahlweise nach
Firma, Sektor, Land oder Währung. Wo die Klassifikation fehlt, wird das
gesagt statt eine Null ausgegeben.

Dazu die Abweichung von einer Zielallokation. Die Zielallokation kommt von
Hand; sie ist die eine Eingabe, die kein Modell treffen darf.

Stufe 2: Abruf

Es gibt keine offizielle Schnittstelle bei Trade Republic. Nutzbar ist die
interne über die Bibliothek pytr: nur lesend, mit Telefonnummer, PIN, 2FA und
Gerätekopplung. Damit kommen Positionen, Transaktionen, Kurse und Dokumente
herein.

Der Zustand ist ein Schnappschuss pro Tag, kein Live-Durchgriff. Ein Modell,
das in einer Analyse zwanzig Werkzeugaufrufe macht, darf nicht zwanzigmal beim
Broker anklopfen. Nebeneffekt: der Server bleibt benutzbar, wenn die
Schnittstelle sich dreht; dann sind die Zahlen eben von gestern, was bei einem
Depot vollkommen reicht.

Der Abruf ist austauschbar. Alles Weitere hängt an den Tabellen, nicht an pytr:
fällt der Zugang weg, werden Positionen als CSV eingepflegt und Kurse von einem
regulären Anbieter geholt, und die Durchschau funktioniert unverändert.

Die Fondsbestände kommen von den Emittenten selbst, die sie täglich als CSV
veröffentlichen: strukturiert und offiziell, kein Scraping. Bau die Parser für
die Häuser, die tatsächlich im Depot liegen, nicht für alle.

Stufe 3: Steuerlage

Der Teil, in dem deutsche Anleger real Geld liegenlassen. Der Broker führt die
Steuer automatisch ab; der Wert liegt in der Planung davor: Ausschöpfung des
Sparerpauschbetrags über das Jahr, Stand der beiden Verlustverrechnungstöpfe,
Teilfreistellung bei Aktienfonds, Vorabpauschale zum Jahreswechsel, und die
FIFO-Lage je Position: welche Tranche bei einem Teilverkauf zuerst dran wäre
und was das kostet.

Alles deterministisch, alles nachrechenbar. Sätze und Freibeträge stehen als
Parameter mit Gültigkeitszeitraum in der Datenbank, nicht als Konstante im Code.

Stufe 4: Prognose-Logbuch

Jede Einschätzung des Modells wird mit Zeitstempel, Begründung, Kursstand und
Prüfdatum weggeschrieben; nach Ablauf wird ausgewertet, was daraus geworden ist.

Angenommen werden nur falsifizierbare Aussagen: eine Richtung, ein Bezug, ein
Datum. „Tech ist ambitioniert bewertet" wird abgelehnt. „Position X liegt am
31.12. unter Y EUR" wird angenommen. Ein Werkzeug, das über die eigene
Trefferquote Buch führt, ist der Punkt der Übung, nicht eine Nebenfunktion.

Der Werkzeugschnitt

Kein Werkzeug gibt eine Empfehlung zurück. Werkzeuge geben Zahlen und Texte
zurück; die Bewertung ist Sache des Modells und wird protokolliert.

Lesend: Bestand, Durchschau, Abweichung, Transaktionen, Steuerlage, Kosten,
Dokument. Schreibend, und zwar ausschließlich in die eigene Datenbank:
Prognose eintragen und prüfen.

Der Server handelt nicht. Nicht weil es technisch unmöglich wäre, sondern weil
eine undokumentierte Schnittstelle ohne Testumgebung kein Ort für automatische
Ordererteilung ist. Der Agent analysiert; auf „Kaufen" drückt ein Mensch.

Betrieb

Der Server selbst läuft auf Zuruf über stdio, der tägliche Abruf als Dienst,
der beim Booten startet und nach einem Absturz wieder hochkommt, ohne dass sich
jemand anmelden muss. Migrationen laufen beim Start: ein Programmstand, der
eine neue Spalte braucht, holt sie sich selbst. Nächtlich ein Textabzug der
Datenbank; der lässt sich auch in zehn Jahren noch lesen.

Zugangsdaten gehören nicht ins Verzeichnis des Projekts.

Schreib eine .env.example und ein README.md, das die Entscheidungen begründet
statt Dateien aufzuzählen, plus eine kurze Betriebsanleitung.

Arbeitsweise

Bau in den vier Stufen oben, jede für sich lauffähig, jede ein eigener Commit
mit deutscher Nachricht. Migrationen als nummerierte SQL-Dateien mit Skripten
für Migrieren, Seeden und Zurücksetzen.

Prüf Zuordnung und Durchschau gegen echte Schreibweisen aus Bestandsdateien:
Rechtsformen, Aktiengattungen, ADR-Zusätze, Kassezeilen, Tippfehler. Der
Prüflauf läuft ohne Datenbank.

Ein Demo-Seed gehört dazu, der den Punkt des Projekts in einer Zahl zeigt, und
zwar mit unvollständigen Fondsbeständen, damit sichtbar wird, dass die
Durchschau ausweist, was sie nicht auflösen konnte.

Was bewusst fehlt

Keine Ordererteilung. Keine Kursprognose, kein Backtest, keine Signale. Das
ist ein anderes Produkt. Keine Mehrbenutzerfähigkeit: ein Depot, eine Person.
Keine Weitergabe als laufender Dienst; Anlageberatung ist erlaubnispflichtig,
weitergegeben wird höchstens der Code, und im Sprachgebrauch heißt es Analyse.

Fertig ist es, wenn

- dieselbe Firma über mehrere ETFs hinweg als ein Klumpen erscheint und die Zahl stimmt,
- Alphabet A und Alphabet C als eine Firma zählen,
- ein swapbasierter ETF nicht durchgerechnet, sondern mit Begründung ausgewiesen wird,
- die Quoten sich nicht auf 100 % schönrechnen,
- ein Abruf ohne Handgriff den Tagesschnappschuss erzeugt,
- die Steuerlage sagt, was ein Teilverkauf nach FIFO kostet,
- eine unfalsifizierbare Prognose abgelehnt wird,
- und Claude Code ohne Zusatzerklärung damit arbeiten kann.
