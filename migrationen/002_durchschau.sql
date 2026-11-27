-- Stufe 1: Durchschau.
--
-- Der Rohtext jeder Bestandszeile bleibt erhalten, damit eine bessere
-- Zuordnung spaeter ohne erneuten Abruf nachgerechnet werden kann.

create table if not exists schnappschuss (
    schnappschuss_id bigserial primary key,
    stichtag         date        not null,
    quelle           text        not null,
    erzeugt_am       timestamptz not null default now(),
    vollstaendig     boolean     not null default false,
    meldung          text,
    unique (stichtag, quelle)
);

create table if not exists bestand (
    schnappschuss_id bigint not null
                     references schnappschuss (schnappschuss_id) on delete cascade,
    isin             text   not null,
    rohtext_name     text   not null,
    stueck           numeric(28,10) not null,
    kurs             numeric(20,6),
    waehrung         text,
    wert_eur         numeric(20,2)  not null,
    primary key (schnappschuss_id, isin)
);

-- Fondsbestaende der Emittenten. Gewicht als Anteil (0..1), nicht als Prozent:
-- eine Einheit im ganzen System erspart eine Klasse von Rechenfehlern.
create table if not exists fondsbestand (
    fonds_isin      text not null,
    stichtag        date not null,
    laufende_nr     integer not null,
    rohtext_name    text not null,
    titel_isin      text,
    gewicht         numeric(14,12) not null,
    wert_fondswaehrung numeric(24,2),
    sektor_roh      text,
    land_roh        text,
    waehrung_roh    text,
    firmen_id       text references firma (firmen_id) on delete set null,
    zuordnungsart   text,
    zuordnung_sicher boolean,
    zuordnung_guete numeric(6,4),
    zuordnung_begruendung text,
    topf            text,
    primary key (fonds_isin, stichtag, laufende_nr)
);

create index if not exists fondsbestand_firma_idx on fondsbestand (firmen_id);
create index if not exists fondsbestand_stichtag_idx on fondsbestand (fonds_isin, stichtag);

-- Fuer swapbasierte Fonds: die Indexzusammensetzung ist der einzige ehrliche
-- Weg zur Durchschau. Liegt sie nicht vor, wird der Fonds als nicht
-- durchschaubar ausgewiesen statt ueber den Traegerkorb hochgerechnet.
create table if not exists indexzusammensetzung (
    index_name      text not null,
    stichtag        date not null,
    laufende_nr     integer not null,
    rohtext_name    text not null,
    titel_isin      text,
    gewicht         numeric(14,12) not null,
    firmen_id       text references firma (firmen_id) on delete set null,
    zuordnungsart   text,
    zuordnung_sicher boolean,
    quelle          text,
    primary key (index_name, stichtag, laufende_nr)
);

-- Die Zielallokation kommt von Hand. Sie ist die eine Eingabe, die kein Modell
-- treffen darf, deshalb steht sie in einer eigenen Tabelle mit Gueltigkeit
-- statt in einer Berechnung.
create table if not exists zielallokation (
    achse       text not null check (achse in ('firma','sektor','land','waehrung')),
    schluessel  text not null,
    sollgewicht numeric(9,6) not null check (sollgewicht >= 0 and sollgewicht <= 1),
    gueltig_ab  date not null default current_date,
    gueltig_bis date,
    notiz       text,
    primary key (achse, schluessel, gueltig_ab)
);

create table if not exists kurs (
    isin     text not null,
    datum    date not null,
    kurs     numeric(20,6) not null,
    waehrung text not null,
    quelle   text,
    primary key (isin, datum)
);
