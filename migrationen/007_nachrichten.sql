-- Nachrichten und Unternehmensereignisse.
--
-- Der Broker liefert beides strukturiert: Schlagzeilen mit Quelle und Verweis,
-- und einen Terminkalender mit Quartalsveroeffentlichungen, Earnings Calls,
-- Dividenden und Hauptversammlungen.
--
-- Was er NICHT liefert, sind die Zahlen selbst - kein Umsatz, kein Gewinn,
-- kein Ergebnis je Aktie. Die stehen im Text der Meldungen und im
-- Geschaeftsbericht. Genau da verlaeuft die Arbeitsteilung dieses Projekts:
-- der Server haelt die Termine und die Texte, das Modell liest sie. Eine
-- Quartalszahl, die hier als Spalte staende, waere geraten.

create table if not exists nachricht (
    nachricht_id       text primary key,
    isin               text not null,
    firmen_id          text references firma (firmen_id) on delete set null,
    veroeffentlicht_am timestamptz not null,
    schlagzeile        text not null,
    zusammenfassung    text,
    anbieter           text,
    url                text,
    abgerufen_am       timestamptz not null default now()
);

create index if not exists nachricht_isin_zeit_idx
    on nachricht (isin, veroeffentlicht_am desc);
create index if not exists nachricht_firma_idx on nachricht (firmen_id);

create table if not exists unternehmensereignis (
    ereignis_id  text primary key,
    isin         text not null,
    firmen_id    text references firma (firmen_id) on delete set null,
    art          text not null check (art in
                     ('quartalszahlen','earnings_call','dividende',
                      'hauptversammlung','analystentermin','sonstiges')),
    zeitpunkt    date not null,
    titel        text not null,
    beschreibung text,
    webcast_url  text,
    abgerufen_am timestamptz not null default now()
);

create index if not exists ereignis_isin_zeit_idx
    on unternehmensereignis (isin, zeitpunkt desc);
create index if not exists ereignis_art_idx on unternehmensereignis (art, zeitpunkt desc);
