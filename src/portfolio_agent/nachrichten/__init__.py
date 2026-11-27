"""Nachrichten zu den Positionen - aus mehr als einer Quelle.

Der Broker liefert zu jedem Papier die letzten zehn Meldungen eines einzigen
Anbieters. Das ist eine Quelle, nicht die Nachrichtenlage. Hier kommen
weitere dazu, und alle landen in derselben Tabelle ``nachricht``, unterscheidbar
ueber ``quelle``.

Der Grundsatz bleibt: der Server sammelt und ordnet zu, das Modell liest. Es
gibt hier keine Stimmung, keine Gewichtung nach Wichtigkeit, keine
Zusammenfassung - nur Schlagzeile, Anbieter, Zeitpunkt, Verweis, und die
Antwort auf die Frage, zu welcher Firma die Meldung gehoert.
"""
