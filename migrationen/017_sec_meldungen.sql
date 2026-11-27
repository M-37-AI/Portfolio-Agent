-- Volltext zu einer Meldung, wo es einen gibt.
--
-- Bisher stand in ``nachricht`` nur eine Schlagzeile und ein Verweis. Bei
-- beiden Quellen war ``zusammenfassung`` in jeder der 1.168 Zeilen leer:
-- der Broker liefert keine, und Google News liefert als "description" den
-- Verweis noch einmal. Das Briefing las damit ausschliesslich Ueberschriften.
--
-- Die Pflichtmeldungen der SEC (8-K, 6-K) sind der Fall, in dem es besser
-- geht: sie sind die Meldung selbst, im Volltext, ohne Bezahlschranke und
-- ohne Zustimmungsdialog. Dieser Text gehoert neben die Schlagzeile.
--
-- Getrennt von ``zusammenfassung``, nicht statt ihrer: eine Zusammenfassung
-- ist, was die Quelle selbst geschrieben hat; ``volltext`` ist, was gelesen
-- wurde. Wer beides in eine Spalte legt, kann spaeter nicht mehr sagen,
-- welches von beidem er vor sich hat.

alter table nachricht
    add column if not exists volltext text;

comment on column nachricht.volltext is
    'Der gelesene Text der Meldung. Leer, wo die Quelle nur eine Schlagzeile liefert.';
