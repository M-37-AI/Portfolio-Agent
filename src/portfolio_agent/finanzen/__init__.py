"""Finanzdaten zu den Positionen - Kennzahlen vom Broker, Abschluesse von der SEC.

Zwei Arten von Zahlen, zwei Quellen, und der Unterschied ist die Sache:

* **Kennzahlen** (KGV, KBV, Dividendenrendite, Marktkapitalisierung, Beta,
  Gewinn je Aktie) sind Momentaufnahmen. Sie haengen am Kurs von heute und
  sind morgen andere. Der Broker liefert sie taeglich; hier werden sie
  taeglich weggeschrieben, damit sich eine Reihe daraus ergibt.
* **Abschlusswerte** (Umsatz, Ergebnis, Cashflow, Bilanz) sind Tatsachen aus
  einem eingereichten Bericht. Sie aendern sich nicht, sie kommen dazu. Die
  SEC stellt sie aus den XBRL-Daten der Berichte bereit - fuer Firmen, die
  dort einreichen, und nur fuer die.

Gerechnet wird, was sich aus beidem rechnen laesst (Nettomarge,
Eigenkapitalquote, Wachstum), und jede gerechnete Zahl ist als solche
gekennzeichnet. Geschaetzt wird nichts: Kursziele und Analystenurteile, die
der Broker mitliefert, bleiben draussen - das sind Prognosen, und Prognosen
gehoeren ins Logbuch, nicht in eine Tabelle mit Tatsachen.
"""
