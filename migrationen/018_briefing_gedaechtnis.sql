-- Was in welchem Briefing stand.
--
-- Ein morgendliches Briefing, das jeden Tag bei null anfaengt, erzaehlt die
-- Geschichte von gestern noch einmal, sobald ein Verlag sie noch einmal
-- aufgreift - und das tun sie tagelang. Der Leser bekommt dann nicht "was
-- ist neu", sondern "was steht gerade herum".
--
-- Also merkt sich das Briefing, welche Meldungen es schon verarbeitet hat.
-- Beim naechsten Lauf traegt jede Meldung ein Kennzeichen: neu oder schon
-- berichtet. Was schon berichtet wurde, faellt nicht weg - eine
-- Kapitalerhoehung, die gestern angekuendigt und heute genehmigt wurde, ist
-- dieselbe Geschichte mit neuem Stand. Aber das Briefing kann sie als
-- Fortsetzung schreiben statt als Neuigkeit.
--
-- **Warum eine eigene Tabelle und nicht das Feld eingaben.** In ``kommentar``
-- steht unter ``eingaben``, was dem Modell vorgelegt wurde - ein Abbild des
-- Prompts, zum Nachvollziehen. Kennungen dort hineinzuschreiben, die nie im
-- Prompt standen, machte aus dem Abbild eine Mischung. Was in welchem
-- Briefing stand, ist eine eigene Tatsache und bekommt eine eigene Zeile.

create table if not exists briefing_meldung (
    datum        date not null,
    nachricht_id text not null references nachricht (nachricht_id) on delete cascade,
    primary key (datum, nachricht_id)
);

create index if not exists briefing_meldung_datum_idx
    on briefing_meldung (datum desc);
