#!/bin/bash
# Richtet die launchd-Dienste ein.
#
#   sudo betrieb/installieren.sh            # einrichten
#   sudo betrieb/installieren.sh --entfernen
#
# Braucht sudo, weil LaunchDaemons in /Library/LaunchDaemons liegen. Genau das
# ist der Punkt: von dort starten sie beim Booten, ohne dass sich jemand
# anmeldet.
set -euo pipefail

PROJEKT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
BENUTZER="${SUDO_USER:-$(id -un)}"
HEIM="$(dscl . -read "/Users/$BENUTZER" NFSHomeDirectory | awk '{print $2}')"
ZIEL="/Library/LaunchDaemons"
DIENSTE=(de.portfolio-agent.abruf de.portfolio-agent.sicherung de.portfolio-agent.oberflaeche)

if [[ "${1:-}" == "--entfernen" ]]; then
    for dienst in "${DIENSTE[@]}"; do
        launchctl bootout "system/$dienst" 2>/dev/null || true
        rm -f "$ZIEL/$dienst.plist"
        echo "entfernt: $dienst"
    done
    exit 0
fi

if [[ $EUID -ne 0 ]]; then
    echo "Bitte mit sudo aufrufen." >&2
    exit 1
fi

# uv liegt je nach Installation an verschiedenen Stellen; launchd erbt kein
# Benutzer-PATH, deshalb wird er hier festgeschrieben.
UV_PFAD="$(sudo -u "$BENUTZER" bash -lc 'command -v uv' 2>/dev/null || true)"
if [[ -z "$UV_PFAD" ]]; then
    echo "uv nicht gefunden. Ohne uv laeuft der Abruf nicht." >&2
    exit 1
fi
PFAD="$(dirname "$UV_PFAD"):/usr/local/bin:/opt/homebrew/bin:/usr/bin:/bin:/usr/sbin:/sbin"

mkdir -p "$HEIM/Library/Logs"
chown "$BENUTZER" "$HEIM/Library/Logs" 2>/dev/null || true

for dienst in "${DIENSTE[@]}"; do
    vorlage="$PROJEKT/betrieb/$dienst.plist"
    [[ -f "$vorlage" ]] || { echo "uebersprungen (fehlt): $dienst"; continue; }

    sed -e "s|__PROJEKT__|$PROJEKT|g" \
        -e "s|__BENUTZER__|$BENUTZER|g" \
        -e "s|__HEIM__|$HEIM|g" \
        -e "s|__PFAD__|$PFAD|g" \
        -e "s|__PFAD_UV__|$UV_PFAD|g" \
        "$vorlage" > "$ZIEL/$dienst.plist"

    chown root:wheel "$ZIEL/$dienst.plist"
    chmod 644 "$ZIEL/$dienst.plist"
    plutil -lint "$ZIEL/$dienst.plist" >/dev/null

    launchctl bootout "system/$dienst" 2>/dev/null || true
    launchctl bootstrap system "$ZIEL/$dienst.plist"
    echo "eingerichtet: $dienst"
done

echo
echo "Status:  launchctl print system/de.portfolio-agent.abruf | head -20"
echo "Sofort:  sudo launchctl kickstart -p system/de.portfolio-agent.abruf"
echo "Log:     tail -f $HEIM/Library/Logs/portfolio-agent-abruf.log"
