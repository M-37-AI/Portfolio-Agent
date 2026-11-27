-- Mehr Klassifikation zu den Unternehmen.
--
-- Alles hiervon liefert der Broker in den Stammdaten mit; es wurde bisher nur
-- nicht ausgewertet. Marktkapitalisierung, Indexzugehoerigkeit, WKN und Ticker
-- kommen bei jedem Abruf ohnehin durch die Leitung.
--
-- Die Groessenklasse wird NICHT gespeichert, sondern aus der
-- Marktkapitalisierung gerechnet: ihre Grenzen sind eine Konvention, keine
-- Tatsache. Wer sie anders zieht, bekommt andere Klassen und dieselben Zahlen -
-- und das geht nur, wenn die Zahl daneben steht.

alter table klassifikation
    add column if not exists marktkapitalisierung_eur numeric(24,2),
    add column if not exists wkn text,
    add column if not exists ticker text,
    add column if not exists beschreibung text,
    add column if not exists stand_kapitalisierung date;

-- Indexzugehoerigkeit. Eine Firma steht in mehreren Indizes; deshalb eine
-- eigene Tabelle und keine Spalte mit Trennzeichen.
create table if not exists firma_index (
    firmen_id  text not null references firma (firmen_id) on delete cascade,
    index_id   text not null,
    index_name text not null,
    quelle     text,
    stand      date,
    primary key (firmen_id, index_id)
);

create index if not exists firma_index_index_idx on firma_index (index_id);
