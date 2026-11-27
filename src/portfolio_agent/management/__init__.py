"""Portfoliomanagement - die Fragen, die ein Manager stellt, als Rechnung.

Wie schwankt das Depot, wie eng haengen seine Teile zusammen, wieviel steckt
in einem Thema, wie lange reicht die Kasse der Firmen, was kostet ein Absturz
der groessten Position? Das sind Rechnungen auf Zahlen, die schon da sind:
Wochenkurse, Kennzahlen des Brokers, Abschluesse der SEC, die Durchschau.

Was hier nicht steht: eine Meinung. Ob ein Beta von 2 zu hoch ist, sagt eine
Regel mit sichtbarer Schwelle im Regelwerk - und die Prosa dazu schreibt das
Modell im Kommentar, gekennzeichnet als Einschaetzung.

``rechnung`` kennt weder Datenbank noch Netz. ``lage`` holt die Zahlen und
stellt sie zusammen.
"""
