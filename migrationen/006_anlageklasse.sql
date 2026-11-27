-- Die Anlageklasse, wie der Emittent sie selbst angibt.
--
-- Die Abgrenzung "keine Firma" laeuft ueber die Stellung des Wortes im Namen,
-- weil das ohne Zusatzangaben funktioniert. Wo der Emittent seine Zeilen aber
-- selbst als Barmittel oder Derivat ausweist, ist das die belastbarere
-- Auskunft: "BLK ICS USD LIQ AGENCY DIS" ist dem Namen nach nicht als
-- Liquiditaet erkennbar, der Anlageklasse nach schon.

alter table fondsbestand
    add column if not exists anlageklasse_roh text;

alter table indexzusammensetzung
    add column if not exists anlageklasse_roh text;
