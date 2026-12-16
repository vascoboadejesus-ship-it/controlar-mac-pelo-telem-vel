#!/bin/bash
# Faz o Mac Remote arrancar sozinho quando inicias sessão (LaunchAgent).
# Uso: ./install-autostart.sh [--serve]      Remover: ./install-autostart.sh --uninstall
set -e
DIR="$(cd "$(dirname "$0")" && pwd)"
LABEL="com.local.mac-remote"
PLIST="$HOME/Library/LaunchAgents/$LABEL.plist"

if [ "$1" = "--uninstall" ]; then
  launchctl bootout "gui/$(id -u)/$LABEL" 2>/dev/null || true
  rm -f "$PLIST"; echo "Removido."; exit 0
fi

# garante que o venv existe
[ -d "$DIR/.venv" ] || { python3 -m venv "$DIR/.venv"; "$DIR/.venv/bin/pip" install -q -r "$DIR/requirements.txt"; }

EXTRA=""
[ "$1" = "--serve" ] && EXTRA="<string>--serve</string>"
mkdir -p "$HOME/Library/LaunchAgents" "$HOME/.mac-remote"
cat > "$PLIST" <<PL
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
  <key>Label</key><string>$LABEL</string>
  <key>ProgramArguments</key><array>
    <string>$DIR/.venv/bin/python</string><string>$DIR/server.py</string>$EXTRA
  </array>
  <key>WorkingDirectory</key><string>$DIR</string>
  <key>RunAtLoad</key><true/>
  <key>KeepAlive</key><true/>
  <key>StandardOutPath</key><string>$HOME/.mac-remote/server.log</string>
  <key>StandardErrorPath</key><string>$HOME/.mac-remote/server.log</string>
</dict></plist>
PL
launchctl bootout "gui/$(id -u)/$LABEL" 2>/dev/null || true
launchctl bootstrap "gui/$(id -u)" "$PLIST"
echo "Instalado. Log/URL: tail -f ~/.mac-remote/server.log"
echo "IMPORTANTE: dá permissão de Acessibilidade a:  $(readlink -f "$DIR/.venv/bin/python" 2>/dev/null || echo "$DIR/.venv/bin/python")"
