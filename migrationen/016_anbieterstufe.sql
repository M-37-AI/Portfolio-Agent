-- Anbieterstufen: welcher Verlag ueberhaupt etwas erzaehlt.
--
-- Der Feed unterscheidet bisher nur, ueber welchen Weg eine Meldung kam
-- (``quelle``: trade_republic, google_news) und von welchem Verlag
-- (``anbieter``). Beides sagt nichts darueber, ob hinter dem Namen eine
-- Redaktion steht oder ein Automat, der aus einem Kurs einen Satz macht.
--
-- An einem echten Tag stammte das Kursgeplauder im Feed von Traders Union,
-- ad-hoc-news.de, boerse.de, GuruFocus und Finanzen.net - jeweils Texte, die
-- aus einem Kursstand erzeugt wurden. Daneben standen Reuters und die
-- Pressemitteilung des Unternehmens selbst. Diese drei Sorten sind nicht
-- gleich viel wert, und kein Merkmal in den Daten sagt, welche welche ist.
--
-- **Warum von Hand und nicht geraten.** Wie die Themen und die Zielallokation
-- ist das eine Wertung: dass GuruFocus Automatentexte liefert und Reuters
-- nicht, ist eine Behauptung ueber Verlage, keine Zahl aus den Daten. Ein
-- Modell koennte sie treffen - dann stuende die Frage, welche Quelle zaehlt,
-- in einem Prompt statt in einer Tabelle, und niemand koennte sie
-- widersprechen. Also von Hand, mit Notiz, warum.
--
-- **Was ein unbekannter Anbieter ist.** Nichts. Wer hier nicht steht, gilt
-- als 'verlag', also als neutral. Stillschweigend abzuwerten, was man noch
-- nicht eingetragen hat, waere ein Filter, den niemand beschlossen hat.

create table if not exists anbieterstufe (
    anbieter    text primary key,
    stufe       text not null check (stufe in ('primaer', 'verlag', 'automat')),
    notiz       text,
    stand       date not null default current_date
);

comment on table anbieterstufe is
    'primaer: das Unternehmen oder die Aufsicht selbst. verlag: eine Redaktion. '
    'automat: aus Kursdaten erzeugte Texte. Nicht eingetragen heisst verlag.';
