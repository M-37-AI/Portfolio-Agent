-- Nachrichten aus mehr als einer Quelle.
--
-- Bisher kam jede Meldung ueber den Broker, und der fuehrt je Papier die
-- letzten zehn eines einzigen Anbieters. Das ist eine Quelle, nicht die
-- Nachrichtenlage. Jetzt kommen weitere Wege dazu, und die Tabelle muss
-- sagen koennen, ueber welchen eine Meldung kam: ``quelle`` ist der Weg
-- (trade_republic, google_news), ``anbieter`` bleibt der Verlag. Reuters ueber
-- den Broker und Reuters ueber Google News sind zwei Wege zu einem Verlag.
--
-- ``sprache`` steht dabei, weil dieselbe Firma auf Deutsch und Englisch
-- gesucht wird und ein Leser wissen will, was ihn hinter dem Verweis erwartet.

alter table nachricht
    add column if not exists quelle  text not null default 'trade_republic',
    add column if not exists sprache text;

-- Der Feed fragt nach Zeit ueber alle Papiere, nicht je Papier.
create index if not exists nachricht_zeit_idx on nachricht (veroeffentlicht_am desc);
