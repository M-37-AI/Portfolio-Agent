# Der Newsfeed-Agent, erklärt

Diese Datei erklärt in einfacher Sprache, was der Newsfeed-Agent tut, wie die
Qualität der Nachrichten zustande kommt und wie das Ganze technisch aufgebaut
ist. Sie setzt kein Vorwissen voraus.

Drei Nachbardateien gehen weiter: [`architektur.md`](architektur.md)
beschreibt das gesamte Projekt technisch in derselben Sprache,
[`newsfeed-agent.md`](newsfeed-agent.md) begründet die Entscheidungen zum
Briefing im Detail, die [`README.md`](README.md) beschreibt Bedienung und
Hintergrund.

---

## Teil 1: Was der Agent tut

### Das Problem

Zu den fünfzehn Einzelwerten im Depot erscheinen viele Meldungen. An zwei
Tagen im September 2026 waren es 316. Wer sie alle liest, verbringt den
Morgen damit — und findet darin vielleicht ein Dutzend Dinge, die wirklich
passiert sind.

Der Rest ist dreierlei:

- **Kursgeplauder.** Sätze, die ein Automat aus einem Kursstand erzeugt hat.
  „IonQ-Aktie unter 38-Tage-Linie." „IBM am 9.9. 3,38 %, Volumen 82 % normaler
  Tage." Das ist keine Nachricht, das ist eine Zahl in Prosa.
- **Wiederholung.** Als IBM und die NASA ein Mondmodell veröffentlichten,
  stand diese eine Meldung fünfzehnmal im Feed — in zwei Sprachen, von
  fünfzehn Verlagen, jedes Mal anders formuliert.
- **Verwechslung.** „4 stocks to watch on Thursday: WPC, IBM, M, and META"
  steht unter IBM und handelt von vier Firmen. „Watch the US Open presented by
  IBM" ist Werbung.

### Was herauskommt

Ein kurzer Text am Morgen. Er nennt, was seit gestern bei den eigenen
Positionen passiert ist, sortiert nach Bedeutung fürs Depot, und jede Aussage
ist auf ihre Quelle verlinkt. Aus 316 Meldungen werden ungefähr zwanzig
Geschichten und ungefähr vierhundert Wörter.

### Die Grundregel

Das ganze Projekt folgt einem Satz: **rechnen und lesen sind zwei Berufe.**

Was sich ausrechnen lässt, rechnet der Server. Gewichte, Häufigkeiten,
Wortüberschneidungen, welcher Verlag welche Stufe hat — das sind Fragen mit
genau einer richtigen Antwort. Ein Sprachmodell, das sie schätzt, ist ein
Fehler.

Was Lesen erfordert, macht das Modell. Aus einem Dutzend Geschichten einen
Text machen, der sagt, was zählt — das kann keine Regel.

Der Agent ist also nicht „ein Modell, das Nachrichten liest". Er ist eine
Rechenstrecke, an deren Ende ein Modell steht und nur noch den Teil bekommt,
den es besser kann als jede Regel.

---

## Teil 2: Wie die Qualität zustande kommt

Sieben Schritte, in dieser Reihenfolge. Jeder wirft etwas weg oder legt etwas
zusammen, und jeder sagt, warum.

### Schritt 1: Woher die Meldungen kommen

Drei Wege, und sie sind unterschiedlich viel wert.

| Weg | Was er liefert | Im Bestand |
|---|---|---|
| Trade Republic | Schlagzeilen, je Papier die letzten zehn eines Anbieters | 140 |
| Google News | Schlagzeilen aus zwei Sprachsuchen je Firma | 1.117 |
| SEC EDGAR | Pflichtmeldungen im **Volltext** | 60 |

Der dritte Weg ist der wichtige. Eine Pflichtmeldung — bei amerikanischen
Firmen heißt das Formular 8-K, bei ausländischen 6-K — ist die Meldung des
Unternehmens selbst an die Börsenaufsicht. Kein Bericht darüber, sondern die
Sache. Sie steht kostenlos und vollständig im Netz, ohne Anmeldung und ohne
Bezahlschranke.

**Warum die anderen beiden keinen Volltext haben.** Sie liefern eine
Schlagzeile und einen Verweis. Der Verweis von Google News führt über eine
Zustimmungsseite, die sich ohne echten Browser nicht auflösen lässt, und
endet danach oft bei einem Verlag mit Bezahlschranke. In der ganzen
Datenbank ist das Feld für die Zusammenfassung bei diesen beiden Quellen in
keiner einzigen Zeile gefüllt.

**Wo die Grenze liegt.** Nur wer bei der SEC einreicht, ist dabei. Von
fünfzehn Einzelwerten sind das zwölf. Drone Volt und MindBio haben keine
Nummer bei der Aufsicht, Volatus ist eingetragen, reicht aber nichts ein. Für
diese drei bleibt die Presse die einzige Quelle.

### Schritt 2: Handelt die Meldung überhaupt von der Firma?

Zwei Prüfungen.

Die erste ist alt und streng: Eine Meldung, die unter einer Firma steht, muss
ihren Namen als eigenes Wort nennen. Eine Suche nach „Arqit Quantum" bringt
sonst auch „Quantum eMotion".

Die zweite fragt, ob die Firma das Thema ist oder nur vorkommt:

- Steht der Name **vorn**, ist die Firma das Thema.
- Zählt die Schlagzeile drei oder mehr Kürzel auf („WPC, IBM, M, and META"),
  ist die Firma Beiwerk.
- Führt ein Doppelpunkt ein anderes Thema ein und der Name kommt erst danach
  („Lockheed Martin-Aktie: Was haben Quantencomputer von IBM damit zu tun?"),
  ebenfalls.
- Steht „presented by" davor, ist es Werbung.

Zwei Beteiligte sind dabei keine Aufzählung: „IBM, NASA launch AI model"
nennt zwei Namen an einer Sache.

### Schritt 3: Was für eine Meldung ist das?

Vier Schubladen, in der Rangfolge, in der sie im Briefing stehen:

1. **Ereignis** — die Firma hat etwas getan oder ihr ist etwas geschehen.
   Auftrag, Übernahme, Zahlen, Personalwechsel, Kapitalerhöhung, Zulassung.
2. **Einschätzung** — jemand urteilt über die Aktie. Kursziel, Hoch- oder
   Herabstufung, „unterbewertet", „lohnt sich der Einstieg".
3. **Unklar** — kein Muster greift. Aussagen von Vorständen zum Beispiel.
4. **Kurskommentar** — nur der Kurs. Kommt nicht einzeln ins Briefing,
   sondern wird gezählt.

Dass „unklar" über dem Kurskommentar steht, ist Absicht. Nicht eingeordnet
heißt nicht leer.

Bei Pflichtmeldungen entfällt das Raten: Das Formular trägt ein Feld mit den
Punkten, unter denen eingereicht wurde. Punkt 1.01 ist eine wesentliche
Vertragsvereinbarung, 2.02 das Geschäftsergebnis, 5.02 ein Wechsel im
Vorstand. Das Gesetz hat das Ereignis schon eingeordnet.

Ein Beispiel für die Reihenfolge: „Rocket Lab stock rises on new solar cell
launch" trifft zwei Muster. Es gilt als Ereignis, weil die Solarzelle die
Nachricht ist und der Kurs nur ihre Verpackung.

### Schritt 4: Wer hat es geschrieben?

Drei Stufen, in einer Tabelle von Hand gepflegt:

- **primaer** — das Unternehmen oder die Aufsicht selbst. Fünf Einträge.
- **verlag** — eine Redaktion hat gelesen und aufgeschrieben. Sieben.
- **automat** — Texte, die aus Kursdaten erzeugt wurden. Zehn.

Ein Automat, der kein Ereignis meldet, fliegt raus. Meldet derselbe Automat
einen Auftrag, bleibt er stehen — dann trägt er eine Tatsache, gleich wer sie
aufgeschrieben hat.

**Warum von Hand.** Dass ein bestimmter Dienst Automatentexte liefert und
Reuters nicht, ist eine Wertung, keine Zahl aus den Daten. Sie gehört
demjenigen, dem das Depot gehört — wie die Themen und die Zielallokation. Ein
Modell darf sie nicht treffen, sonst stünde die Frage, welche Quelle zählt,
in einem Prompt statt in einer Zeile, die man ändern kann.

**Wer nicht eingetragen ist, gilt als Redaktion.** Ein unbekannter Absender
ist kein schlechter. Derzeit sind 22 Absender gepflegt, rund 170 stehen offen.
`uv run skripte/anbieter.py` zeigt sie nach Häufigkeit sortiert — das ist die
Arbeitsliste.

### Schritt 5: Dieselbe Geschichte einmal zählen

Die Datenbank legt bisher nur wortgleiche Schlagzeilen zusammen. Fünfzehn
verschiedene Formulierungen derselben Meldung blieben fünfzehn Zeilen.

Jetzt werden sie gebündelt, an zwei Merkmalen:

- **Gleiche Wörter.** Zwei Schlagzeilen, die sich zu 40 Prozent überschneiden,
  erzählen dasselbe. Das reicht innerhalb einer Sprache.
- **Gemeinsame Anker.** Über Sprachgrenzen reicht es nicht, denn „Kartierung
  von Eis und Kratern" und „map ice and craters" haben kein Wort gemeinsam.
  Was bleibt, sind Namen und Zahlen, die eine Übersetzung überstehen: NASA,
  ETH, Lockheed, 2,36 (mit und ohne Komma gleich gelesen).

Zwei Dinge zählen dabei ausdrücklich **nicht** als Anker: der Name der Firma
selbst und ihr Börsenkürzel. Beide stehen in fast jeder ihrer Meldungen und
würden alles mit allem verbinden. Das Kürzel wird dort gelesen, wo es als
Kürzel geschrieben steht — in Klammern, nach einem Dollarzeichen, hinter dem
Börsenplatz.

Verglichen wird gegen die erste Fassung einer Geschichte, und gegen die
übrigen nur mit dem strengeren Maß. Sonst zieht ein einzelner Artikel, der
zwei Themen erwähnt, beide in einen Topf.

Was übrig bleibt, macht das Modell: Es bekommt die Anweisung, erkennbar
gleiche Ereignisse zusammenzufassen. Es kann Sprachen, die Rechnung kann nur
Zeichen zählen.

### Schritt 6: Was stand gestern schon da?

Ein Briefing, das jeden Morgen bei null anfängt, erzählt dieselbe Geschichte
wieder, sobald ein Verlag sie nochmal aufgreift — und das tun sie tagelang.

Deshalb merkt sich der Agent, welche Meldungen er schon verarbeitet hat. Beim
nächsten Lauf trägt jede Geschichte ein Kennzeichen: neu oder Fortsetzung.

Eine Fortsetzung fällt nicht weg. Eine Kapitalerhöhung, gestern angekündigt
und heute genehmigt, ist dieselbe Geschichte mit neuem Stand. Aber das
Briefing kann sie als Fortsetzung schreiben statt als Neuigkeit.

Gemerkt wird das ganze Bündel, nicht nur die eine Fassung — sonst kämen die
übrigen vierzehn morgen als Neuigkeit zurück. Nach vierzehn Tagen verfällt
der Eintrag: Was nach drei Wochen wieder auftaucht, ist ein neuer Anlass.

### Schritt 7: Der Deckel

Höchstens dreißig Geschichten gehen in den Prompt, die wichtigsten zuerst.
Ein Briefing, das fünfzig Geschichten abarbeitet, ist keins.

Eine Ausnahme: **Was gelesen wurde, wird nicht abgeschnitten.** Meldungen mit
Volltext sind das Knappste im Feed — an einem Tag drei von hundert — und der
einzige Grund, warum das Briefing mehr sagen kann als die Schlagzeile.

### Was das zusammen ergibt

Ein echter Lauf über zwei Tage:

| | |
|---|---|
| Gesichtet | 316 |
| Kurskommentar | −34 |
| Automatentexte ohne Ereignis | −29 |
| Firma nur erwähnt | −1 |
| Weitere Fassungen derselben Geschichte | −15 |
| Unterhalb der genannten Gewichte | −95 |
| **Im Briefing** | **20** |

### Und was der Filter nicht kann

Drei Dinge, die offen bleiben:

- **Über Sprachgrenzen bündelt er unvollständig.** Wenn zwei Verlage denselben
  Vorgang in zwei Sprachen ganz verschieden benennen und keinen Eigennamen
  teilen, bleiben es zwei Geschichten. Das Modell fängt das meistens auf.
- **„Unklar" ist eine große Schublade.** Aussagen von Vorständen, längere
  Betrachtungen, Berichte über Dritte — was kein Muster trifft, landet dort.
  Das ist ehrlicher als eine erzwungene Zuordnung, aber es ist keine Auskunft.
- **Die Anbieterstufen sind erst zum kleinen Teil gepflegt.** 22 von rund 190
  Absendern. Alles Ungepflegte gilt als Redaktion und kommt durch.

**Was weggeräumt wurde, steht im Prompt.** Nicht die Meldungen selbst, aber
ihre Zahl und der Grund. Ein Filter, dessen Wirkung niemand sieht, ist einer,
dem niemand widersprechen kann. Deshalb endet jedes Briefing mit einem
Abschnitt „Am Rand", in dem steht, wieviel ausgelassen wurde.

### Was das Modell überhaupt zu sehen bekommt

Zwei Grenzen, absichtlich eng gezogen.

**Vom Depot nur das Gewicht** jeder Firma, zu der eine Meldung vorliegt.
Keine Eurobeträge, keine Stückzahlen, keine anderen Kennzahlen, und keine
Liste der übrigen Positionen. Das Modell erfährt von einer Firma nur dann,
dass sie im Depot liegt, wenn zu ihr auch eine Meldung vorliegt.

**Von den Nachrichten alles.** Schlagzeile, Volltext wo vorhanden, Anbieter,
Zeitpunkt, Weg und Verweis. Das sind ohnehin öffentliche Meldungen.

### Und wie man merkt, ob der Text stimmt

Nach dem Schreiben läuft der Text durch vier Prüfungen:

1. Klingt ein Satz wie eine Kauf- oder Verkaufsanweisung?
2. Fehlt einer der vier Abschnitte?
3. Zeigt ein Link auf eine Adresse, die in keiner Meldung stand? Das ist der
   einfachste Weg, eine Quelle zu erfinden.
4. Steht ein Kürzel in Großbuchstaben im Text, das in keiner Meldung vorkam?
   Das ist der einfachste Weg, eine Firma zu erfinden.

Was auffällt, wird dem Text als Hinweis beigelegt, nicht stillschweigend
verbessert.

---

## Teil 3: Die Architektur, in einfacher Sprache

### Das Grundmuster

Der Agent besteht aus vier Sorten Bausteinen:

1. **Holer** — reden mit der Außenwelt und schreiben in die Datenbank.
2. **Rechner** — nehmen Daten entgegen, geben Daten zurück, kennen weder Netz
   noch Datenbank. Das ist der größte Teil.
3. **Die Datenbank** — hält, was geholt wurde, und was von Hand gepflegt wird.
4. **Der Leser** — der Prompt und das Sprachmodell dahinter.

Der Trick liegt bei Nummer 2. Weil die Rechner nichts von außen brauchen,
lassen sie sich ohne laufende Datenbank prüfen. Die 495 Tests des Projekts
laufen in einer halben Sekunde und klopfen nirgends an.

### Der Weg der Daten

```
   Trade Republic ─┐
   Google News ────┼──►  Tabelle nachricht  ──►  Vorsortierung  ──►  Prompt  ──►  Text
   SEC EDGAR ──────┘         (Rohdaten)          (Rechnen)                       (Lesen)
                                   ▲                    ▲
                         Tabelle bestand      Tabelle anbieterstufe
                          (Gewichte)          Tabelle briefing_meldung
                                               (von Hand / Gedächtnis)
```

Schritt für Schritt:

1. **Der Abruf** (`skripte/abruf.py`, läuft täglich) holt Positionen und
   Kurse vom Broker, dann Nachrichten aus den drei Quellen. Alles landet in
   derselben Tabelle, mit einem Feld, das den Weg festhält.
2. **Der Briefing-Lauf** (`skripte/briefing.py`) liest die Meldungen eines
   Zeitfensters, holt die Gewichte aus dem Depot und die Anbieterstufen aus
   der Tabelle, und lässt die Vorsortierung darüberlaufen.
3. **Die Vorsortierung** ist reine Rechnung: die sieben Schritte aus Teil 2.
   Heraus kommt eine Liste von Geschichten plus die Zahlen, was ausgelassen
   wurde.
4. **Der Prompt** wird daraus gebaut: ein Satz Anweisungen, die Liste als
   JSON, der Auftrag.
5. **Das Modell** schreibt den Text. Welches Modell, steht in der
   Konfigurationsdatei.
6. **Das Ergebnis** wird gespeichert, zusammen mit der Eingabe, gegen die es
   geschrieben wurde, und den Hinweisen der Prüfregeln.

### Wo was liegt

| Datei | Was sie tut |
|---|---|
| `nachrichten/google_news.py` | Sucht bei Google News, je Firma und Sprache |
| `nachrichten/sec_meldungen.py` | Holt Pflichtmeldungen bei der SEC im Volltext |
| `nachrichten/relevanz.py` | Nennt die Meldung die Firma als eigenes Wort? |
| `nachrichten/einordnung.py` | Meldungsart und Bezugsgrad |
| `nachrichten/buendel.py` | Legt dieselbe Geschichte zusammen |
| `nachrichten/anbieter.py` | Schlägt die Stufe eines Absenders nach |
| `kommentar/briefing.py` | Vorsortierung, Prompt, Prüfregeln |
| `kommentar/modell.py` | Spricht mit dem Sprachmodell |
| `skripte/briefing.py` | Der Befehl zum Ausführen |
| `skripte/anbieter.py` | Die Anbieterstufen pflegen |

Alle Bezeichner und Kommentare sind auf Deutsch, und die Kommentare
begründen das Warum, nicht das Was.

### Die Tabellen

| Tabelle | Inhalt | Woher |
|---|---|---|
| `nachricht` | Jede Meldung, mit Weg, Anbieter, Verweis und Volltext | Abruf |
| `bestand` | Die Positionen eines Stichtags mit ihrem Wert | Abruf |
| `firma_cik` | Die Nummer jeder Firma bei der SEC | Abruf |
| `anbieterstufe` | Welcher Absender Automat, Verlag oder Primärquelle ist | Von Hand |
| `briefing_meldung` | Was in welchem Briefing stand | Jeder Lauf |
| `kommentar` | Die fertigen Texte mit Datum, Modell und Eingabe | Jeder Lauf |

Die letzte Tabelle hält auch den Managerkommentar, der zur Analyse-Seite
gehört. Beide Texte teilen sich Maschinerie und Ablage; ein Feld
unterscheidet sie.

### Warum ein Sprachmodell austauschbar ist

Der Agent spricht mit dem Modell über eine schmale Stelle: Systemtext rein,
Text raus. Dahinter kann die Anthropic-Schnittstelle stecken oder ein Modell
auf dem eigenen Rechner (Ollama). Was in der Konfigurationsdatei steht,
entscheidet.

Das ist auch eine Datenschutzfrage. Bei Ollama verlässt nichts den Rechner.
Bei Anthropic verlässt der Prompt ihn — also Firmennamen, Gewichte in Prozent
und Meldungstexte, aber keine Eurobeträge und nicht die Zusammensetzung des
Depots.

Ohne Eintrag gibt es kein Briefing. Dann sagt das Skript, warum, statt eines
zu erfinden.

### Wie man es ausführt

```bash
# Nur ansehen, was das Modell bekäme - braucht kein Modell,
# und nichts verlässt den Rechner
uv run skripte/briefing.py --trocken

# Den vollständigen Prompt ausgeben
uv run skripte/briefing.py --prompt

# Schreiben lassen und ablegen
uv run skripte/briefing.py

# Größeres Zeitfenster
uv run skripte/briefing.py --tage 2

# Anbieterstufen pflegen
uv run skripte/anbieter.py
uv run skripte/anbieter.py --setzen "GuruFocus=automat"
```

### Wie geprüft wird, dass es stimmt

Drei Ebenen.

**Tests ohne Datenbank.** Jeder Rechenschritt hat eigene Tests, und sie
arbeiten mit echten Schlagzeilen aus dem Feed. Erfundene Beispiele wären
leichter zu bestehen und würden nichts beweisen: Die Muster sind gegen die
Formulierungen echter Verlage gebaut.

**Ein Prüfstein.** Eine Datei mit 227 echten Meldungen aus drei Tagen,
festgehalten, mit allem darin, was die Vorsortierung können muss — dieselbe
Geschichte in zwei Sprachen, Kurszeilen aus Automatenfedern, drei
Pflichtmeldungen mit Volltext. An ihm misst sich jede Änderung an den
Mustern. Ohne so etwas ist jede Verbesserung Behauptung.

**Die Prüfregeln über dem fertigen Text.** Die vier Prüfungen aus Teil 2.

### Was noch fehlt

Das Briefing lebt im Skript und in der Datenbank. Es gibt keine Anzeige im
Dashboard, keine Schaltfläche und kein Werkzeug für Claude Code. Der Weg
dahin ist kurz — die Maschinerie steht —, aber gebaut ist er nicht.
