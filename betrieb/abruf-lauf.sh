#!/bin/bash
# Huelle um den taeglichen Abruf, aufgerufen von launchd.
#
# Wiederholt bei Fehlschlag mit wachsendem Abstand. Der haeufigste Grund fuer
# einen Fehlschlag ist kein Fehler, sondern ein Netz, das nach dem Aufwachen
# noch nicht steht - dafuer lohnt kein Alarm, nur ein zweiter Versuch.
#
# Nicht ueber launchd KeepAlive geloest: ein Dienst, den launchd bei jedem
# Fehlschlag sofort neu startet, klopft im Stoerungsfall im Sekundentakt beim
# Broker an. Das ist genau das Verhalten, das eine interne Schnittstelle
# uebelnimmt.
set -uo pipefail

PROJEKT="${PORTFOLIO_AGENT_PROJEKT:?PORTFOLIO_AGENT_PROJEKT ist nicht gesetzt}"
VERSUCHE="${PORTFOLIO_AGENT_VERSUCHE:-3}"
PAUSE="${PORTFOLIO_AGENT_PAUSE:-300}"

cd "$PROJEKT" || exit 78

for (( versuch = 1; versuch <= VERSUCHE; versuch++ )); do
    echo "$(date '+%Y-%m-%d %H:%M:%S') Abruf, Versuch $versuch von $VERSUCHE"
    if uv run skripte/abruf.py; then
        echo "$(date '+%Y-%m-%d %H:%M:%S') Abruf erfolgreich"
        exit 0
    fi
    if (( versuch < VERSUCHE )); then
        echo "$(date '+%Y-%m-%d %H:%M:%S') fehlgeschlagen, warte ${PAUSE}s"
        sleep "$PAUSE"
        PAUSE=$(( PAUSE * 2 ))
    fi
done

echo "$(date '+%Y-%m-%d %H:%M:%S') Abruf endgueltig fehlgeschlagen"
# Der Grund steht in der Tabelle abruf_protokoll. Die Zahlen sind dann von
# gestern, was bei einem Depot vollkommen reicht.
exit 1
