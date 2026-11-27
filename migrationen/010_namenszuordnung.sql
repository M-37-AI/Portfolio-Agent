-- Firmen, die nur ueber einen Fonds im Depot liegen, bekommen eine ISIN.
--
-- Bestandsdateien von Fonds nennen keine ISIN. iShares liefert in der
-- deutschen Fassung Emittententicker, Name, Sektor, Land und Waehrung - und
-- sonst nichts. Damit war jede Firma, die nur ueber einen Fonds im Depot
-- steckt, dem Broker gegenueber namenlos: seine Stammdaten haengen an der
-- ISIN. Im echten Depot betraf das 166 von 181 Firmen und 20,84 % des
-- Depotwerts, die in der Groessenklasse als "(nicht klassifiziert)" standen.
--
-- Der Weg dorthin fuehrt ueber die Namenssuche des Brokers. Sie schlaegt vor,
-- geprueft wird in zuordnung/namenssuche.py. Was hier landet, ist deshalb
-- **abgeleitet und nicht abgelesen** - und muss sich als solches erkennen
-- lassen:
--
-- * ``quelle`` sagt, woher die Verbindung stammt.
-- * ``begruendung`` sagt, warum genau diese ISIN und keine andere. Ohne sie
--   waere die Zuordnung eine Behauptung; mit ihr laesst sie sich bestreiten.
-- * ``genau`` unterscheidet die bewiesene von der bloss belegten Zuordnung:
--   bei Namensgleichheit wahr, bei einem Praefixtreffer falsch.
--
-- Von Hand gesetzte Verbindungen bleiben unangetastet: der Abruf schreibt nur,
-- wo noch nichts steht (siehe lauf.py). Wer eine Zuordnung selbst zieht, soll
-- sie nicht am naechsten Morgen ueberschrieben finden.

alter table firma_isin
    add column if not exists begruendung text,
    add column if not exists genau boolean,
    add column if not exists gefunden_am date;

-- Was sich NICHT zuordnen liess, mit Grund. Ohne diese Tabelle waere die
-- Luecke unsichtbar: eine Firma ohne ISIN saehe aus wie eine, die noch nie
-- gesucht wurde. Der Unterschied zwischen "nicht versucht" und "versucht und
-- nicht belegbar" ist der zwischen einer offenen Aufgabe und einer Grenze.
create table if not exists namenssuche_offen (
    firmen_id   text primary key references firma (firmen_id) on delete cascade,
    rohtext     text not null,
    stammform   text,
    -- Die Anfrage, die zuletzt gestellt wurde. Kuerzer als die Stammform
    -- heisst: die volle Bezeichnung fand nichts und es wurde von hinten
    -- gekuerzt.
    frage       text,
    grund       text not null,
    -- Die Vorschlaege, die nicht durchkamen. Sie stehen hier, damit eine
    -- Zuordnung von Hand nicht bei null anfangen muss.
    vorschlaege text[],
    versucht_am date not null default current_date
);

create index if not exists namenssuche_offen_versucht_idx
    on namenssuche_offen (versucht_am);
