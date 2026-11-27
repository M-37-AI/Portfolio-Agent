-- Kommentare: was ein Modell zu den Zahlen sagt - gespeichert, datiert, belegt.
--
-- Der Server rechnet, das Modell liest. Was das Modell schreibt, ist eine
-- Einschaetzung und wird als solche abgelegt: mit Datum, Modellname, Fassung
-- des Prompts und den Eingaben, die es gesehen hat. So laesst sich jede
-- Aussage darin auf die Zahlen zurueckfuehren, die ihr zugrunde lagen - und
-- ein spaeterer Leser weiss, welches Modell mit welchem Wissensstand sprach.
--
-- Ein Kommentar je Art und Tag; ein zweiter Lauf am selben Tag ersetzt den
-- ersten. Alte Kommentare bleiben stehen: sie sind das Archiv dessen, was
-- wann gesagt wurde.

create table if not exists kommentar (
    kommentar_id   serial primary key,
    art            text not null check (art in ('manager', 'briefing')),
    datum          date not null,
    erstellt_am    timestamptz not null default now(),
    modell         text not null,
    prompt_version text not null,
    text           text not null,
    eingaben       jsonb,
    -- Was die Pruefung des Textes anzumerken hatte (etwa eine Formulierung,
    -- die wie eine Anweisung klingt). Der Text wird nicht veraendert; der
    -- Leser sieht den Hinweis.
    hinweise       text[],
    unique (art, datum)
);
