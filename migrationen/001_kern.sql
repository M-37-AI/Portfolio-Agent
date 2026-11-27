-- Der Kern: drei Ebenen - Wertpapier, Unternehmen, Klassifikation.
--
-- Die kanonische Einheit ist die Firma, nicht das Wertpapier. Alphabet A und
-- Alphabet C sind zwei ISINs und ein Klumpenrisiko. Wer auf ISIN-Ebene
-- aggregiert, misst genau das falsch, worum es geht.

create table if not exists firma (
    firmen_id    text primary key,
    name         text        not null,
    stammform    text        not null,
    angelegt_am  timestamptz not null default now(),
    notiz        text
);

create index if not exists firma_stammform_idx on firma (stammform);

-- Eine Firma hat mehrere ISINs: Gattungen, Zweitnotierungen, Hinterlegungs-
-- scheine. Genau deshalb ist die ISIN der Schluessel der Zeile, nicht der Firma.
create table if not exists firma_isin (
    isin       text primary key,
    firmen_id  text not null references firma (firmen_id) on delete cascade,
    quelle     text not null default 'manuell',
    angelegt_am timestamptz not null default now()
);

create index if not exists firma_isin_firma_idx on firma_isin (firmen_id);

-- Belegte Schreibweisen. Jede hier hinterlegte Variante erspart der unscharfen
-- Suche einen Versuch - und unscharfe Treffer sind die einzigen, die raten.
create table if not exists firma_alias (
    alias      text not null,
    firmen_id  text not null references firma (firmen_id) on delete cascade,
    stammform  text not null,
    sicher     boolean not null default true,
    quelle     text,
    primary key (alias, firmen_id)
);

-- Ebene drei. Getrennt von der Firma, weil Klassifikationen einen Stand und
-- eine Quelle haben und sich aendern, ohne dass die Firma eine andere wird.
create table if not exists klassifikation (
    firmen_id  text primary key references firma (firmen_id) on delete cascade,
    sektor     text,
    branche    text,
    land       text,
    region     text,
    waehrung   text,
    quelle     text,
    stand      date
);

-- Ebene eins. Die Replikationsart entscheidet, ob ein Fonds durchgerechnet
-- werden darf: bei swapbasierten Fonds steht in der Bestandsdatei der
-- Traegerkorb, nicht das Indexexposure.
create table if not exists wertpapier (
    isin                 text primary key,
    name                 text not null,
    art                  text not null default 'aktie'
                         check (art in ('aktie','fonds','anleihe','sonstiges')),
    waehrung             text,
    replikationsart      text check (replikationsart in
                             ('physisch','sampling','swap','unbekannt')),
    index_name           text,
    teilfreistellung_art text default 'keine' check (teilfreistellung_art in
                             ('keine','aktienfonds','mischfonds',
                              'immobilienfonds','immobilienfonds_ausland')),
    emittent             text,
    bestandsquelle       text,
    firmen_id            text references firma (firmen_id) on delete set null,
    notiz                text
);

create index if not exists wertpapier_emittent_idx on wertpapier (emittent);
