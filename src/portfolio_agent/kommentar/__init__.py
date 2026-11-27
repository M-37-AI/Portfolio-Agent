"""Kommentare: das Modell liest die Zahlen und schreibt, was es sieht.

Hier endet die Arbeitsteilung nicht, hier wird sie sichtbar. Alles, was ein
Kommentar sagt, stuetzt sich auf Zahlen, die der Server gerechnet hat und
die mit dem Kommentar gespeichert werden. Der Kommentar ist eine
Einschaetzung, so gekennzeichnet, mit Datum und Modellname - und er gibt
keine Anweisungen. Er benennt Lage, Risiken, Implikationen und Fragen; ob
und was jemand tut, entscheidet ein Mensch.

``modell`` spricht mit einem Sprachmodell (Anthropic oder Ollama),
``manager`` baut Eingaben und Prompt fuer den Managerkommentar und legt das
Ergebnis ab.
"""
