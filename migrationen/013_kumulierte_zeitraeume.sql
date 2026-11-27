-- Kumulierte Zeitraeume als eigene Art der Abschlusswerte.
--
-- Cashflows werden seit Jahresbeginn berichtet - sechs Monate, neun Monate -
-- und fuer diese Zeitraeume vergibt die SEC kein "frame". Sie werden trotzdem
-- gelesen, damit perioden.py das zweite und dritte Quartal daraus rechnen
-- kann; sonst haette der operative Cashflow je Jahr nur ein Quartal.
--
-- Eine eigene Migration statt einer Aenderung an 012: eine angewandte
-- Migration wird nicht mehr angefasst, sonst stimmt sie nirgends mehr mit
-- dem ueberein, was in der Datenbank steht.

alter table abschlusswert drop constraint if exists abschlusswert_periode_art_check;
alter table abschlusswert add constraint abschlusswert_periode_art_check
    check (periode_art in ('quartal','jahr','stichtag','kumuliert'));
