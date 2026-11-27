-- Stufe 4: Prognose-Logbuch.
--
-- Ein Werkzeug, das ueber die eigene Trefferquote Buch fuehrt, ist der Punkt
-- der Uebung, nicht eine Nebenfunktion. Deshalb ist der Kursstand bei
-- Erstellung eine Pflichtangabe: ohne ihn laesst sich hinterher nicht sagen,
-- ob "steigt" eingetroffen ist.

create table if not exists prognose (
    prognose_id     bigserial primary key,
    erstellt_am     timestamptz not null default now(),
    aussage         text not null,
    -- Die drei Bestandteile, ohne die eine Aussage nicht falsifizierbar ist.
    bezug_art       text not null check (bezug_art in ('isin','firma','kennzahl')),
    bezug           text not null,
    richtung        text not null check (richtung in ('unter','ueber','steigt','faellt')),
    schwelle        numeric(20,6),
    schwelle_prozent numeric(10,6),
    -- "mindestens 10 %" trifft bei genau 10 % zu, "ueber 10 %" nicht. Der
    -- Unterschied ist selten und trotzdem der Unterschied zwischen richtig
    -- und falsch.
    inklusive       boolean not null default false,
    einheit         text,
    pruefdatum      date not null,
    -- Kursstand bei Erstellung: der Bezugspunkt fuer Richtungsaussagen.
    kursstand       numeric(20,6),
    kursstand_datum date,
    begruendung     text not null,
    modell          text,
    status          text not null default 'offen'
                    check (status in ('offen','eingetroffen','verfehlt','nicht_pruefbar')),
    geprueft_am     timestamptz,
    istwert         numeric(20,6),
    istwert_datum   date,
    pruefnotiz      text
);

create index if not exists prognose_pruefdatum_idx on prognose (pruefdatum)
    where status = 'offen';
create index if not exists prognose_bezug_idx on prognose (bezug_art, bezug);

-- Abgelehnte Aussagen werden mitgeschrieben. Wer nur die angenommenen zaehlt,
-- fuehrt eine geschoente Statistik: die interessante Zahl ist, wieviel von dem,
-- was ein Modell sagen will, ueberhaupt pruefbar ist.
create table if not exists prognose_abgelehnt (
    id          bigserial primary key,
    versucht_am timestamptz not null default now(),
    aussage     text not null,
    grund       text not null,
    fehlend     text[],
    modell      text
);
