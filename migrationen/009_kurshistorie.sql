-- Kurshistorie fuer die Zeitachse.
--
-- Bewusst getrennt von der Tabelle 'kurs': dort steht der Tagesschlusskurs aus
-- dem Abruf, mit dem der Depotwert bewertet wird. Hier stehen bereinigte
-- Kurse - um Splits und Ausschuettungen korrigiert -, mit denen Renditen
-- gerechnet werden.
--
-- Beides in eine Tabelle zu legen waere der naheliegende und falsche Weg: ein
-- bereinigter Kurs von vorgestern neben einem unbereinigten von heute erzeugt
-- an der Nahtstelle einen Sprung, den es nie gegeben hat.

create table if not exists kurshistorie (
    isin           text not null,
    datum          date not null,
    schluss        numeric(20,6) not null,
    -- Um Splits und Ausschuettungen bereinigt. Nur diese Reihe taugt fuer
    -- Renditen; der Schlusskurs taugt fuer die Anzeige.
    bereinigt      numeric(20,6),
    waehrung       text,
    quelle         text,
    abgerufen_am   timestamptz not null default now(),
    primary key (isin, datum)
);

create index if not exists kurshistorie_datum_idx on kurshistorie (datum);
