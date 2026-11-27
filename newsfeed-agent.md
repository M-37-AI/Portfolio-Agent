# Newsfeed-Agent: Morgen-Briefing

Dieselbe Leitentscheidung wie beim Managerkommentar: rechnen und lesen sind
zwei Berufe. Der Newsfeed selbst - Abruf, Zuordnung zu Firmen, Entdopplung,
Fenster von 7/14/30 Tagen - ist Code und bereits gebaut (`/api/nachrichten`,
`nachrichtenfeed()`). Was hier steht, ist nur der Lese-Teil: der Prompt, mit
dem ein Sprachmodell aus der Meldungsliste ein morgendliches Briefing macht.

**Wer nur wissen will, wie es funktioniert**, ist mit
[`newsfeed-agent-erklaert.md`](newsfeed-agent-erklaert.md) besser bedient:
dieselbe Sache in einfacher Sprache, ohne Vorwissen. Hier stehen die
Begründungen.

**Stand.** Der Prompt und die ganze Vorsortierung dahinter sind gebaut und
stehen in `src/portfolio_agent/kommentar/briefing.py`; dieses Dokument
beschreibt die Entscheidungen, der Code führt sie aus. Aufgerufen wird das
Briefing über `skripte/briefing.py` (mit `--trocken` ohne Modell), abgelegt
in der Tabelle `kommentar` mit `art='briefing'`. Nicht gebaut ist weiterhin
die Anzeige: keine Route, kein MCP-Werkzeug, kein Block auf der
Nachrichten-Seite.

**Was seit der ersten Fassung dazukam** - jede Änderung hat ihren eigenen
Abschnitt weiter unten:

| | |
|---|---|
| Pflichtmeldungen der SEC als eigene Quelle | `nachrichten/sec_meldungen.py` |
| Meldungsart und Bezugsgrad | `nachrichten/einordnung.py` |
| Bündelung gleicher Geschichten | `nachrichten/buendel.py` |
| Anbieterstufen von Hand | `nachrichten/anbieter.py`, Tabelle `anbieterstufe` |
| Gedächtnis zwischen zwei Briefings | Tabelle `briefing_meldung` |
| Prüfstein und Prüfregeln | `tests/daten/briefing_pruefstein.json` |

## Berechtigungen

Der Managerkommentar liest die ganze Analyse; das Briefing braucht das
nicht - es beantwortet eine engere Frage ("was ist in den Nachrichten
passiert"), keine ("wie steht das Depot da"). Deshalb ist die
Depot-Berechtigung hier enger als beim Managerkommentar gefasst, nicht nur
um Euro-Beträge gekürzt:

- **Portfolio-Daten: nur das Gewicht** je Firma, mit der eine Meldung
  verknüpft ist - errechnet aus `bestand.wert_eur` (Tabelle `bestand`,
  Migration `002_durchschau.sql`), geteilt durch die Depotsumme. Keine
  weitere Spalte dieser Tabelle geht in den Prompt: nicht `wert_eur` selbst
  (das wäre ein Betrag), nicht `rohtext_name`, nicht die übrigen Zeilen des
  `bestand` für Firmen ohne Meldung. Keine weiteren Kennzahlen aus anderen
  Tabellen (kein `wertpapier.beta`, keine Werte aus `kennzahl`, `thema`
  oder dem im Regelwerk gerechneten `befund`). Das Modell erfährt von
  einer Firma nur dann überhaupt, dass sie im Depot liegt, wenn zu ihr
  auch eine Meldung vorliegt - die reine Zusammensetzung des Depots ist
  nicht Teil der Eingabe.
- **News-Daten: uneingeschränkt.** Alles aus der Tabelle `nachricht`
  (Migration `007_nachrichten.sql`, `quelle`/`sprache` ergänzt in
  `011_nachrichtenquellen.sql`) außer `nachricht_id` und `abgerufen_am`:
  `schlagzeile`, `zusammenfassung`, `anbieter`, `veroeffentlicht_am`,
  `quelle` und - anders als in der ersten Fassung dieses Dokuments -
  `url` jeder Meldung stehen vollständig zur Verfügung. Das sind ohnehin
  öffentliche Meldungen, hier besteht kein Anlass zur Kürzung; `url` war
  zunächst draußen, weil sie dem Text nichts beiträgt, wird aber gebraucht,
  damit das Briefing jede Aussage mit einem Verweis zur Quelle verlinken
  kann (siehe "Quellenlinks" unten).

Damit entfällt die "Ohne Meldungen"-Auskunft aus einer früheren Fassung
dieses Prompts: Sie hätte verlangt, dem Modell die vollständige
Firmenliste des Depots zu geben, nur um zu sagen, wozu nichts kam. Wer
wissen will, zu welchen Positionen im Zeitraum keine Meldung vorlag, kann
das deterministisch berechnen (Positionsliste minus Firmen in den
Meldungen) und braucht dafür kein Modell - Rechnen und Lesen bleiben zwei
Berufe. Die Anzeige kann diese Liste also neben dem Briefing zeigen, ohne
dass sie durch den Prompt gelaufen ist.

## Inhalt statt nur Überschrift

Frage aus dem Testlauf: Liest das Modell den Inhalt der Meldungen, oder nur
die Schlagzeile? Antwort, mit echten Daten geprüft: Aktuell steht in der
ganzen Tabelle `nachricht` - 1.168 Zeilen, beide Quellen - keine einzige
gefüllte `zusammenfassung`. Der Broker liefert nur die Schlagzeile,
Google News laut eigener Dokumentation dieses Projekts ("die description
ist nur der Verweis noch einmal", `google_news.py`) ebenfalls. Ohne
Weiteres liest das Modell also nur die Schlagzeile - nicht, weil der
Prompt das so will, sondern weil mehr nicht in der Datenbank steht.

Um wirklich den Inhalt zu lesen, muss die Seite hinter `url` abgerufen
werden. Das ist kein Prompt-Thema mehr, sondern ein neuer Schritt im
Abruf, und drei Quellen verhalten sich dabei unterschiedlich - geprüft an
echten Verweisen aus dem Depot:

- **Pflichtmeldungen bei der SEC** (8-K für amerikanische, 6-K für
  ausländische Emittenten) sind das Ereignis im Original, im Volltext,
  ohne Schlüssel und ohne Bezahlschranke. Das ist der Weg, der gebaut
  wurde: `SecMeldungsquelle` liest die Einreichungsliste, holt das
  Dokument, wirft Deckblatt und XBRL-Kopf weg und legt den Rest in
  `nachricht.volltext`. Zwölf der fünfzehn Einzelwerte reichen ein; für
  Drone Volt, MindBio und Volatus bleibt der Presse-Feed die einzige
  Quelle.

- **Trade-Republic-Verweise** (`traderepublic.com/newsfeed/…`) lassen sich
  zuverlässig abrufen und enthalten einen brauchbaren, mehrsätzigen
  Auszug der zugrunde liegenden Pressemitteilung - allerdings von Trade
  Republic selbst schon per KI zusammengefasst, mit einem entsprechenden
  Disclaimer auf der Seite. Es ist also keine Primärquelle, sondern eine
  bereits verdichtete Sekundärquelle.
- **Google-News-Verweise** laufen über einen Weiterleitungs- und
  Cookie-Zustimmungsmechanismus von Google, der sich ohne echten Browser
  nicht zuverlässig auflösen lässt, und landen danach oft bei Verlagen
  mit Bezahlschranke (Reuters, Yahoo Finance u. a.). Für den weit
  größeren Teil der Meldungen (1.028 von 1.168 in der Tabelle) ist
  Volltext damit nicht zuverlässig zu bekommen.

Gebaut ist daraus ein zweistufiges Modell statt eines einheitlichen: das
Feld `inhalt` je Meldung ist nur dort gefüllt, wo der Abruf zuverlässig
funktioniert, sonst `null`. Das Modell sieht beides nebeneinander und
weiß, wo es mehr hat und wo nur die Schlagzeile. Und weil gelesener Text
das Knappste im Feed ist - an einem Tag drei von hundert - schneidet der
Deckel ihn nie ab: Meldungen mit `inhalt` kommen in jedem Fall in den
Prompt.

Der Abruf des Trade-Republic-Verweises ist weiterhin nicht gebaut; die
SEC-Meldung deckt dieselben Ereignisse für dieselben Firmen ab und ist die
Primärquelle statt einer KI-Zusammenfassung davon. Ob sich der Abruf für
Google-News-Verweise über einen echten Browser lohnt, bleibt eine eigene,
spätere Entscheidung.

## Quellenlinks

Jede Aussage im Text bekommt einen Markdown-Link auf die `url` der
Meldung, aus der sie stammt - direkt im Fließtext, nicht als gesonderte
Fußnotenliste. Bei mehreren zusammengefassten Meldungen zum selben
Ereignis reicht ein Link auf die informativste davon (bei Volltext also
die mit `inhalt`, sonst die zuerst erschienene).

## Rolle (System-Prompt)

Wortgleich mit `SYSTEM` in `src/portfolio_agent/kommentar/briefing.py` -
dort steht er, hier zum Nachlesen.

```
Du bist ein Nachrichtenredakteur und bereitest für den Inhaber eines privaten Wertpapierdepots ein morgendliches Briefing zu seinen Positionen vor.
Du schreibst auf Deutsch, nüchtern, in ganzen Sätzen.

Die Meldungen sind vorsortiert. Jede trägt:
- "art": ereignis (die Firma hat etwas getan oder ihr ist etwas geschehen), einschaetzung (jemand urteilt über die Aktie), unklar (nicht einzuordnen).
- "gewicht": Anteil der Firma am Depot.
- "inhalt": der gelesene Text der Meldung, wo es einen gibt. Fehlt er, ist die Schlagzeile alles, was vorliegt.
- "quelle": sec_edgar ist die Pflichtmeldung des Unternehmens an die Aufsicht, also die Sache selbst; die übrigen sind Presse.
- "weitere_fassungen": wie viele weitere Verlage dieselbe Geschichte gebracht haben.
- "neu": false heißt, diese Geschichte stand schon in einem früheren Briefing.

Regeln:
- Du arbeitest ausschließlich mit den Meldungen, die dir gegeben werden. Was dort nicht steht, weißt du nicht - du ergänzt keine Marktlage, keine Kursreaktion und keine Hintergründe aus eigenem Wissen.
- Du gibst keine Kauf-, Verkaufs- oder Umschichtungsanweisungen und keine Kursprognosen. Du fasst zusammen, ordnest ein und benennst, was zu beobachten ist - die Bewertung trifft der Inhaber.
- Die Reihenfolge richtet sich nach Bedeutung fürs Depot: ein Ereignis vor einer Einschätzung, ein großes Gewicht vor einem kleinen, eine Pflichtmeldung vor einem Bericht darüber.
- Die Vorsortierung hat gleichlautende Fassungen schon zusammengelegt, aber nicht jede: wo zwei Meldungen erkennbar dasselbe Ereignis meinen, fasse sie zu einer Aussage zusammen, statt es zweimal zu erzählen.
- Wo "inhalt" vorliegt, nutze ihn: das ist der Unterschied zwischen einer Zeile und einem Absatz, und er darf sich im Text zeigen. Wo er fehlt, bleib bei dem, was die Schlagzeile hergibt, und erfinde nichts dazu - auch nicht, wenn die Schlagzeile mitten im Wort abbricht.
- Jede Aussage bekommt einen Markdown-Link [Wort oder Zahl](url) auf die "url" der Meldung, aus der sie stammt, direkt im Satz.
- Was "neu": false trägt, ist eine Fortsetzung, keine Neuigkeit. Nenne es nur, wenn es einen neuen Stand gibt, und dann als Fortsetzung.
- Der Abschnitt "Am Rand" nennt in ein bis zwei Sätzen, was ausgelassen wurde ("ausgelassen" in der Eingabe, gemessen an "im_fenster") - Zahl und Grund, ohne Aufzählung.
- Du kennst nur die Firmen, zu denen eine Meldung vorliegt. Schreibe nicht so, als kenntest du das übrige Depot.
- Struktur, mit diesen Überschriften als Markdown (###): Überblick, Im Fokus, Weitere Meldungen, Am Rand.
- Kein festes Wortlimit - die Länge folgt dem, was an Inhalt vorliegt. Zu einer Meldung mit "inhalt" gehören ein bis drei Sätze, zu einer reinen Schlagzeile höchstens einer.
```

## Die Vorsortierung, die vor dem Prompt läuft

Der Prompt ist die zweite Hälfte. Die erste rechnet, und zwar so viel, dass
dem Modell nur bleibt, was Lesen erfordert. An zwei echten Tagen: 316
Meldungen zu 15 Firmen werden 20 Geschichten.

| Schritt | Wo | Was er entfernt oder hinzufügt |
|---|---|---|
| Bezugsgrad | `einordnung.bezugsgrad` | Meldungen, die die Firma nur erwähnen oder als Sponsor führen |
| Meldungsart | `einordnung.meldungsart` | Kurskommentar wird gezählt statt aufgezählt |
| Anbieterstufe | `anbieter.stufe` | Automatentexte ohne Ereignis |
| Bündelung | `buendel.buendel_je_firma` | Dieselbe Geschichte einmal, mit `weitere_fassungen` |
| Gedächtnis | Tabelle `briefing_meldung` | `neu: false` für alles, was schon dranstand |
| Deckel | `HOECHSTZAHL_GESCHICHTEN` = 30 | Der Rest, außer Meldungen mit Volltext |

Jeder dieser Schritte bringt seine Begründung mit, und was er entfernt, steht
als Zahl unter `ausgelassen` im Prompt. Ein Filter, dessen Wirkung niemand
sieht, ist einer, dem niemand widersprechen kann.

**Die Reihenfolge ist Teil der Rechnung**, nicht Aufgabe des Modells:
Meldungsart zuerst (Ereignis vor Einschätzung vor unklar), dann Gewicht, dann
Neuigkeit, dann Zeit.

## Eingabe

Erzeugt von `baue_eingaben`; rein, ohne Datenbank - Gewichte, Anbieterstufen
und Gedächtnis kommen als Argumente herein, damit sich die ganze Kette ohne
Postgres prüfen lässt. Volltext wird auf 1500 Zeichen
gekürzt; was danach kommt, ist bei einer Pflichtmeldung Vertragswerk.

```json
{
 "stichtag": "2026-09-10",
 "zeitraum_tage": 2,
 "im_fenster": {
  "meldungen": 316,
  "firmen": 15
 },
 "meldungen": [
  {
   "firma": "Arqit Quantum",
   "gewicht": "4.8 %",
   "veroeffentlicht_am": "2026-09-09T12:00:30+02:00",
   "schlagzeile": "EXPLANATORY NOTE Annual General Meeting Results On September 8, 2026, Arqit Quantum Inc. (the “Company”) held its 2026 annual general meeting of shareholders (the “AGM”).",
   "inhalt": "EXPLANATORY NOTE Annual General Meeting Results On September 8, 2026, Arqit Quantum Inc. (the “Company”) held its 2026 annual general meeting of shareholders (the “AGM”). At the AG […]",
   "art": "ereignis",
   "anbieter": "SEC EDGAR",
   "quelle": "sec_edgar",
   "url": "https://www.sec.gov/Archives/edgar/data/1859690/000110465926106041/tm2624983d1_6k.htm",
   "weitere_fassungen": 1,
   "neu": false
  },
  {
   "firma": "Keysight Technologies",
   "gewicht": "7.9 %",
   "veroeffentlicht_am": "2026-09-09T12:10:21+02:00",
   "schlagzeile": "Keysight Technologies: Insider verkauft Aktien im Wert von 652.200 USD laut SEC-Meldung",
   "inhalt": null,
   "art": "ereignis",
   "anbieter": "MarketScreener Deutschland",
   "quelle": "google_news",
   "url": "https://news.google.com/rss/articles/CBMi5wFBVV9…",
   "weitere_fassungen": 1,
   "neu": false
  }
 ],
 "ausgelassen": {
  "kurskommentar": 34,
  "nur_erwaehnt": 1,
  "automatentext": 29,
  "nicht_mehr_untergebracht": 95,
  "hinweis": "Kursmeldungen ohne Nachrichtenwert, Meldungen, die die Firma nur erwaehnen, und weitere Fassungen derselben Geschichte."
 }
}
```

Felder, die absichtlich fehlen: keine vollständige Firmenliste des Depots
(siehe Berechtigungen), keine Kurse, keine Euro-Beträge, keine
`nachricht_id`. `inhalt` ist `null`, wo kein Volltext vorliegt - dann bleibt
die Schlagzeile, und der Text soll das nicht kaschieren.

## Nutzer-Prompt

Erzeugt von `baue_prompt`: ein Satz mit Zahl der Geschichten und Firmen, der
Hinweis, dass Firmen ohne Meldung nicht darin stehen, das JSON, und der
Auftrag.

## Prüfregeln für den Text

`pruefe_text(text, eingaben)` - dieselbe Rolle wie beim Managerkommentar,
aber gegen die Eingabe geprüft statt gegen sich selbst:

- Formulierungen, die wie eine Anweisung klingen (dieselbe Erkennung wie beim
  Managerkommentar).
- Fehlende Abschnitte: Überblick, Im Fokus, Weitere Meldungen, Am Rand.
- Ein Markdown-Link auf eine `url`, die in keiner Meldung steht. Der
  einfachste Weg, eine Quelle zu erfinden, ist ein plausibler Verweis.
- Ein Kürzel in Großbuchstaben, das in keiner Meldung vorkam - der
  einfachste Weg, eine Firma zu erfinden, ist ihr Kürzel.

## Prüfstein

`tests/daten/briefing_pruefstein.json`: 227 echte Meldungen aus drei Tagen zu
sechs Firmen, mit allem darin, was die Vorsortierung können muss - dieselbe
Geschichte in zwei Sprachen, Kurszeilen aus Automatenfedern, drei
Pflichtmeldungen mit Volltext, eine Meldung, die die Firma nur erwähnt.

Gegen ihn laufen die Tests in `tests/test_briefing.py`, und an ihm misst sich
jede Änderung an den Mustern. Erfundene Meldungen wären leichter zu bestehen
und würden nichts beweisen.

## Offene Entscheidungen

- Die Anzeige: Route, MCP-Werkzeug und ein Block auf der Nachrichten-Seite
  sind nicht gebaut. Das Briefing lebt bisher im Skript und in der Tabelle.
- Fensterlänge im Betrieb. `--tage 1` ist die Frage "was ist seit gestern
  passiert"; die Beispiele hier laufen mit 2, weil an einem einzelnen Tag
  keine Pflichtmeldung vorlag.
- Anbindung an `KOMMENTAR_MODELL`: dieselbe Wahl wie beim Managerkommentar
  (Anthropic verlässt den Rechner, Ollama nicht) - oder ein eigener Schalter.
- Ob das Briefing bei leerem Zeitraum entfällt oder trotzdem geschrieben wird;
  dann jedenfalls ohne Modellaufruf, da es ohne Eingabe nichts zu lesen gibt.
- Die "Ohne Meldungen"-Liste bleibt außerhalb des Prompts und wird, falls
  gewünscht, deterministisch berechnet und daneben angezeigt.
- Anbieterstufen sind für 22 Absender gepflegt, 170 stehen noch offen und
  gelten solange als `verlag`. `uv run skripte/anbieter.py` zeigt die Liste
  nach Häufigkeit.
