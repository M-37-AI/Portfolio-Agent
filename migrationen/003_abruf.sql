-- Stufe 2: Abruf.
--
-- Alles Weitere haengt an diesen Tabellen, nicht an pytr. Faellt der Zugang
-- weg, werden Positionen als CSV eingepflegt und Kurse von einem regulaeren
-- Anbieter geholt - die Durchschau funktioniert unveraendert.

create table if not exists transaktion (
    transaktion_id text primary key,
    isin           text,
    datum          date not null,
    art            text not null check (art in
                       ('kauf','verkauf','dividende','zins','gebuehr','steuer',
                        'einzahlung','auszahlung','sonstiges')),
    stueck         numeric(28,10),
    kurs           numeric(20,6),
    betrag_eur     numeric(20,2) not null,
    gebuehren_eur  numeric(20,2) not null default 0,
    steuern_eur    numeric(20,2) not null default 0,
    waehrung       text,
    rohtext        text,
    quelle         text not null default 'trade_republic',
    erfasst_am     timestamptz not null default now()
);

create index if not exists transaktion_isin_datum_idx on transaktion (isin, datum);
create index if not exists transaktion_datum_idx on transaktion (datum);

create table if not exists dokument (
    dokument_id   text primary key,
    isin          text,
    datum         date,
    art           text,
    titel         text,
    pfad          text,
    quelle        text,
    abgerufen_am  timestamptz not null default now(),
    -- Der Volltext wird abgelegt, damit das Modell lesen kann, ohne dass der
    -- Server die Datei erneut beim Broker holt.
    text_inhalt   text
);

create index if not exists dokument_isin_datum_idx on dokument (isin, datum desc);

-- Ohne Protokoll ist ein Dienst, der nachts laeuft, nicht zu beurteilen: man
-- sieht nur, dass Zahlen alt sind, nicht warum.
create table if not exists abruf_protokoll (
    id        bigserial primary key,
    lauf_am   timestamptz not null default now(),
    schritt   text not null,
    quelle    text,
    status    text not null check (status in ('ok','fehler','uebersprungen')),
    meldung   text,
    zeilen    integer,
    dauer_ms  integer
);

create index if not exists abruf_protokoll_lauf_idx on abruf_protokoll (lauf_am desc);
