-- Stufe 3: Steuerlage.
--
-- Der Broker fuehrt die Steuer automatisch ab; der Wert liegt in der Planung
-- davor. Saetze und Freibetraege stehen als Parameter mit Gueltigkeitszeitraum
-- hier, nicht als Konstante im Code: Steuerrecht aendert sich zum
-- Jahreswechsel, Code sollte das nicht muessen.

create table if not exists steuerparameter (
    schluessel  text          not null,
    wert        numeric(16,8) not null,
    gueltig_ab  date          not null,
    gueltig_bis date,
    einheit     text          not null default 'satz'
                check (einheit in ('satz','eur','jahr')),
    quelle      text,
    notiz       text,
    primary key (schluessel, gueltig_ab)
);

-- Stand der beiden Verlustverrechnungstoepfe. Verluste aus Aktienverkaeufen
-- duerfen nur mit Gewinnen aus Aktienverkaeufen verrechnet werden - deshalb
-- zwei Toepfe und nicht eine Zahl.
create table if not exists verlusttopf (
    art       text not null check (art in ('aktien','sonstige','quellensteuer')),
    jahr      integer not null,
    stand_eur numeric(20,2) not null,
    stand_am  date not null,
    quelle    text,
    notiz     text,
    primary key (art, jahr, stand_am)
);

-- Was der Broker im laufenden Jahr bereits einbehalten oder freigestellt hat.
-- Ohne diesen Stand laesst sich die Ausschoepfung des Sparerpauschbetrags
-- nicht sagen, sondern nur schaetzen - und schaetzen ist hier ein Fehler.
create table if not exists steuerabzug (
    jahr       integer not null,
    art        text not null check (art in
                   ('freistellung_genutzt','kapitalertragsteuer',
                    'solidaritaetszuschlag','kirchensteuer','quellensteuer')),
    betrag_eur numeric(20,2) not null,
    stand_am   date not null,
    quelle     text,
    primary key (jahr, art, stand_am)
);

-- Vorabpauschale je Fonds und Jahr. Sie wird zum Jahreswechsel faellig und ist
-- der einzige Posten, den man im Dezember noch beeinflussen kann.
create table if not exists vorabpauschale (
    isin                     text not null,
    jahr                     integer not null,
    ruecknahmepreis_anfang   numeric(20,6),
    ruecknahmepreis_ende     numeric(20,6),
    ausschuettung_eur        numeric(20,2) not null default 0,
    stueck                   numeric(28,10),
    basisertrag_eur          numeric(20,2),
    wertsteigerung_eur       numeric(20,2),
    betrag_eur               numeric(20,2),
    teilfreistellung_eur     numeric(20,2),
    steuerpflichtig_eur      numeric(20,2),
    berechnet_am             timestamptz not null default now(),
    primary key (isin, jahr)
);

-- Laufende Kosten je Fonds. Die TER kommt aus dem Basisinformationsblatt und
-- wird vom Modell gelesen, nicht geraten.
create table if not exists fondskosten (
    isin              text primary key,
    ter               numeric(8,6),
    transaktionskosten numeric(8,6),
    erfolgsgebuehr    numeric(8,6),
    stand             date,
    quelle            text
);

-- --- Ausgangswerte ---------------------------------------------------------
-- Rechtsgroessen, nicht Meinungen. Sie stehen in der Migration, weil sie mit
-- dem Schema versioniert gehoeren und im Betrieb genauso gebraucht werden wie
-- in der Entwicklung.

insert into steuerparameter (schluessel, wert, gueltig_ab, gueltig_bis, einheit, quelle, notiz) values
    ('kapitalertragsteuer',        0.25,  '2009-01-01', null, 'satz', '§ 32d Abs. 1 EStG', 'Abgeltungsteuer'),
    ('solidaritaetszuschlag',      0.055, '1995-01-01', null, 'satz', 'SolZG', 'auf die Kapitalertragsteuer'),
    ('kirchensteuer_8',            0.08,  '2009-01-01', null, 'satz', 'KiStG BW/BY', 'Baden-Wuerttemberg und Bayern'),
    ('kirchensteuer_9',            0.09,  '2009-01-01', null, 'satz', 'KiStG uebrige Laender', 'uebrige Bundeslaender'),
    ('sparerpauschbetrag_einzel',  801,   '2009-01-01', '2022-12-31', 'eur', '§ 20 Abs. 9 EStG', null),
    ('sparerpauschbetrag_einzel',  1000,  '2023-01-01', null, 'eur', '§ 20 Abs. 9 EStG', 'seit Jahressteuergesetz 2022'),
    ('sparerpauschbetrag_zusammen',1602,  '2009-01-01', '2022-12-31', 'eur', '§ 20 Abs. 9 EStG', null),
    ('sparerpauschbetrag_zusammen',2000,  '2023-01-01', null, 'eur', '§ 20 Abs. 9 EStG', 'seit Jahressteuergesetz 2022'),
    ('teilfreistellung_aktienfonds',           0.30, '2018-01-01', null, 'satz', '§ 20 InvStG', 'Aktienquote mindestens 51 %'),
    ('teilfreistellung_mischfonds',            0.15, '2018-01-01', null, 'satz', '§ 20 InvStG', 'Aktienquote mindestens 25 %'),
    ('teilfreistellung_immobilienfonds',       0.60, '2018-01-01', null, 'satz', '§ 20 InvStG', null),
    ('teilfreistellung_immobilienfonds_ausland',0.80,'2018-01-01', null, 'satz', '§ 20 InvStG', 'ueberwiegend auslaendische Immobilien'),
    ('teilfreistellung_keine',                 0.00, '2018-01-01', null, 'satz', '§ 20 InvStG', null),
    ('vorabpauschale_faktor',      0.70,  '2018-01-01', null, 'satz', '§ 18 Abs. 1 InvStG', 'Basisertrag = Ruecknahmepreis x Basiszins x 0,7')
on conflict (schluessel, gueltig_ab) do nothing;

-- Basiszins je Jahr, vom Bundesministerium der Finanzen veroeffentlicht.
-- Bewusst nur die Jahre, die belegt sind. Fehlt ein Jahr, sagt das Werkzeug
-- das - eine geratene Vorabpauschale waere schlimmer als keine.
insert into steuerparameter (schluessel, wert, gueltig_ab, gueltig_bis, einheit, quelle) values
    ('basiszins_2018',  0.0087, '2018-01-01', '2018-12-31', 'satz', 'BMF-Schreiben'),
    ('basiszins_2019',  0.0052, '2019-01-01', '2019-12-31', 'satz', 'BMF-Schreiben'),
    ('basiszins_2020',  0.0007, '2020-01-01', '2020-12-31', 'satz', 'BMF-Schreiben'),
    ('basiszins_2021', -0.0045, '2021-01-01', '2021-12-31', 'satz', 'BMF-Schreiben'),
    ('basiszins_2022', -0.0005, '2022-01-01', '2022-12-31', 'satz', 'BMF-Schreiben'),
    ('basiszins_2023',  0.0255, '2023-01-01', '2023-12-31', 'satz', 'BMF-Schreiben'),
    ('basiszins_2024',  0.0229, '2024-01-01', '2024-12-31', 'satz', 'BMF-Schreiben'),
    ('basiszins_2025',  0.0253, '2025-01-01', '2025-12-31', 'satz', 'BMF-Schreiben')
on conflict (schluessel, gueltig_ab) do nothing;
