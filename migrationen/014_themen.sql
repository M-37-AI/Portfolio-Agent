-- Themen: eine Einteilung von Hand, quer zu den Sektoren.
--
-- Ein Sektor kommt vom Broker oder vom Emittenten und ordnet Firmen nach
-- Branche. Ein Thema ordnet sie nach der Frage, worauf man setzt: Satelliten,
-- Quantum, Krypto. ViaSat (Telekommunikation) und Rocket Lab (Raumfahrt)
-- liegen in zwei Sektoren und einem Thema. Wieviel im Thema steckt, ist eine
-- der Fragen, die ein Manager zuerst stellt - und die Einteilung dafuer ist
-- eine Wertung, die niemand fuer einen trifft. Deshalb von Hand, wie die
-- Zielallokation, und mit Notiz, warum.

create table if not exists thema (
    firmen_id text primary key references firma (firmen_id) on delete cascade,
    thema     text not null,
    notiz     text,
    stand     date not null default current_date
);
