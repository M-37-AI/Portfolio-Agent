-- Finanzdaten zu den Positionen: Kennzahlen vom Broker, Abschluesse von der SEC.
--
-- Zwei Tabellen, weil es zwei Arten von Zahlen sind. Eine Kennzahl (KGV,
-- Dividendenrendite) haengt am Kurs von heute und ist morgen eine andere -
-- sie traegt ein Datum und wird je Tag weggeschrieben, damit eine Reihe
-- entsteht. Ein Abschlusswert (Umsatz eines Quartals) ist eine Tatsache aus
-- einem eingereichten Bericht; er aendert sich nicht, er kommt dazu.

create table if not exists kennzahl (
    isin                     text not null,
    stand                    date not null,
    firmen_id                text references firma (firmen_id) on delete set null,
    -- Der eingetragene Name laut Broker ("International Business Machines
    -- Corp"). Die SEC fuehrt den, nicht "IBM" - er ist der Schluessel dorthin.
    rechtsname               text,
    kgv                      numeric,
    kbv                      numeric,
    dividendenrendite        numeric,
    marktkapitalisierung     numeric,
    waehrung                 text,
    beta                     numeric,
    gewinn_je_aktie          numeric,
    gewinn_je_aktie_waehrung text,
    mitarbeiter              integer,
    gruendungsjahr           integer,
    quelle                   text not null default 'trade_republic',
    abgerufen_am             timestamptz not null default now(),
    primary key (isin, stand)
);

create table if not exists dividende (
    isin      text not null,
    ex_datum  date not null,
    zahltag   date,
    betrag    numeric not null,
    waehrung  text,
    quelle    text not null default 'trade_republic',
    primary key (isin, ex_datum)
);

-- Welche Firma bei der SEC unter welcher Nummer einreicht - oder warum nicht.
-- cik null heisst: gesucht und nicht gefunden, mit Grund. Der Unterschied
-- zwischen "nicht versucht" und "reicht dort nicht ein" ist der zwischen
-- einer offenen Aufgabe und einer Grenze.
create table if not exists firma_cik (
    firmen_id   text primary key references firma (firmen_id) on delete cascade,
    cik         integer,
    sec_name    text,
    begruendung text not null,
    kandidaten  text[],
    versucht_am date not null default current_date
);

create table if not exists abschlusswert (
    cik            integer not null,
    kennzahl       text not null,
    periode_art    text not null check (periode_art in ('quartal','jahr','stichtag')),
    periode_ende   date not null,
    periode_start  date,
    wert           numeric not null,
    -- Woher genau: Taxonomie und Konzept, Formular und Einreichungsdatum.
    -- Ohne das waere die Zahl eine Behauptung; mit dem laesst sie sich am
    -- Bericht pruefen.
    konzept        text not null,
    taxonomie      text,
    einheit        text,
    rahmen         text,
    formular       text,
    eingereicht_am date,
    abgerufen_am   timestamptz not null default now(),
    primary key (cik, kennzahl, periode_art, periode_ende)
);

create index if not exists abschlusswert_cik_idx on abschlusswert (cik, periode_ende desc);
