#!/bin/bash
# Prepara o Mac para ficar sempre ligado em casa e acessível de qualquer lado (Tailscale + RustDesk + SSH).
# Uso:  ./setup-mac.sh            (pede a palavra-passe de administrador uma vez)
#       ./setup-mac.sh --check    (só verifica, não muda nada)
set -u

CHECK_ONLY=0
[ "${1:-}" = "--check" ] && CHECK_ONLY=1

G=$'\e[32m'; Y=$'\e[33m'; R=$'\e[31m'; B=$'\e[1m'; N=$'\e[0m'
ok()   { echo "  ${G}✔${N} $*"; }
warn() { echo "  ${Y}!${N} $*"; TODO+=("$*"); }
bad()  { echo "  ${R}✘${N} $*"; TODO+=("$*"); }
step() { echo; echo "${B}== $* ==${N}"; }
TODO=()

[ "$(uname)" = "Darwin" ] || { echo "Este script é para macOS."; exit 1; }
MACOS_MAJOR=$(sw_vers -productVersion | cut -d. -f1)
IS_LAPTOP=0; pmset -g batt | grep -q InternalBattery && IS_LAPTOP=1

echo "${B}Mac Remote: configuração do Mac${N}  (macOS $(sw_vers -productVersion), $(uname -m))"
if [ $CHECK_ONLY = 0 ]; then
  echo "Vou pedir a tua palavra-passe de administrador para alterar as definições de energia e de partilha."
  sudo -v || exit 1
  # manter o sudo vivo enquanto o script corre
  while true; do sudo -n true; sleep 50; kill -0 "$$" || exit; done 2>/dev/null &
fi

port_open() { nc -z -G 1 127.0.0.1 "$1" >/dev/null 2>&1; }
open_sharing() { open "x-apple.systempreferences:com.apple.Sharing-Settings.extension" 2>/dev/null; }

# ------------------------------------------------------------------ energia
step "Energia (nunca suspender quando ligado à corrente)"
if [ $CHECK_ONLY = 0 ]; then
  # -c = só quando está ligado à corrente; com bateria mantém o comportamento normal
  sudo pmset -c sleep 0 disksleep 0 displaysleep 10 womp 1 tcpkeepalive 1 ttyskeepawake 1 powernap 1
fi
S=$(pmset -g custom | awk '/AC Power/{ac=1} ac && $1=="sleep"{print $2; exit}')
[ "$S" = "0" ] && ok "Ligado à corrente: o Mac não suspende (o ecrã apaga-se aos 10 min, o que é normal)." \
               || bad "O Mac ainda suspende quando está ligado à corrente (sleep=$S)."
if [ $IS_LAPTOP = 1 ]; then
  warn "MacBook: deixa a TAMPA ABERTA (com o brilho no mínimo). Com a tampa fechada e sem monitor externo, o macOS suspende e desliga o ecrã interno."
fi

# ------------------------------------------------------------------ atualizações
step "Atualizações automáticas (evitar reinícios sem estares em casa)"
if [ $CHECK_ONLY = 0 ]; then
  sudo defaults write /Library/Preferences/com.apple.SoftwareUpdate AutomaticallyInstallMacOSUpdates -bool false
fi
V=$(defaults read /Library/Preferences/com.apple.SoftwareUpdate AutomaticallyInstallMacOSUpdates 2>/dev/null)
[ "$V" = "0" ] && ok "As atualizações do macOS já não se instalam sozinhas (as de segurança continuam). Atualiza quando estiveres em casa." \
               || warn "As atualizações do macOS ainda se instalam sozinhas. Desliga isto em Definições → Geral → Atualização de software."

# ------------------------------------------------------------------ FileVault
step "FileVault"
if fdesetup status | grep -q "On"; then
  if [ "$MACOS_MAJOR" -ge 26 ]; then
    warn "FileVault ligado. Depois de um reinício, o Mac só arranca o Tailscale DEPOIS de alguém pôr a palavra-passe. No macOS 26 dá para desbloquear por SSH, mas só a partir da rede de casa. Para reinícios planeados usa:  sudo fdesetup authrestart  (reinicia sem pedir a palavra-passe)."
  else
    warn "FileVault ligado e macOS < 26: depois de um reinício inesperado perdes o acesso até alguém pôr a palavra-passe no Mac. Para reinícios planeados usa:  sudo fdesetup authrestart"
  fi
else
  ok "FileVault desligado: o Mac arranca sozinho depois de reiniciar (mas o disco não está encriptado)."
fi

# ------------------------------------------------------------------ SSH
step "Início de sessão remoto (SSH)"
if ! port_open 22 && [ $CHECK_ONLY = 0 ]; then
  sudo systemsetup -setremotelogin on >/dev/null 2>&1 || true
  sleep 1
fi
if port_open 22; then ok "SSH ativo (porta 22)."
else
  bad "SSH desligado. Ativa: Definições → Geral → Partilha → Início de sessão remoto."
  [ $CHECK_ONLY = 0 ] && open_sharing
fi

# ------------------------------------------------------------------ Partilha de ecrã
step "Partilha de ecrã (VNC, alternativa ao RustDesk)"
if port_open 5900; then ok "Partilha de ecrã ativa (porta 5900)."
else
  warn "Partilha de ecrã desligada. Ativa em Definições → Geral → Partilha → Partilha de ecrã. Nas opções (ⓘ), ativa também 'Visualizadores VNC podem controlar o ecrã com palavra-passe' para clientes Linux."
  [ $CHECK_ONLY = 0 ] && open_sharing
fi

# ------------------------------------------------------------------ Homebrew
step "Homebrew"
BREW=$(command -v brew || ls /opt/homebrew/bin/brew 2>/dev/null || true)
if [ -n "$BREW" ]; then ok "Homebrew instalado."
else
  warn "Homebrew não instalado (é opcional, mas instala o Tailscale e o RustDesk automaticamente). Para o instalar: /bin/bash -c \"\$(curl -fsSL https://raw.githubusercontent.com/Homebrew/install/HEAD/install.sh)\" e depois volta a correr este script."
fi

# ------------------------------------------------------------------ Tailscale
step "Tailscale"
if [ ! -d /Applications/Tailscale.app ] && [ -n "$BREW" ] && [ $CHECK_ONLY = 0 ]; then
  "$BREW" install --cask tailscale-app || "$BREW" install --cask tailscale || true
fi
TS=/Applications/Tailscale.app/Contents/MacOS/Tailscale
if [ -x "$TS" ]; then
  ok "Tailscale instalado."
  if "$TS" status >/dev/null 2>&1; then
    TS_IP=$("$TS" ip -4 2>/dev/null | head -1)
    TS_DNS=$("$TS" status --json 2>/dev/null | python3 -c 'import json,sys;print(json.load(sys.stdin)["Self"]["DNSName"].rstrip("."))' 2>/dev/null)
    ok "Tailscale ligado: ${B}${TS_IP}${N}  ${TS_DNS}"
  else
    bad "O Tailscale não está ligado. Abre a app Tailscale e inicia sessão."
    [ $CHECK_ONLY = 0 ] && open -a Tailscale
  fi
  warn "Na app Tailscale (ícone na barra de menus) → Definições: ativa 'Launch at login'. Na consola (login.tailscale.com → Machines → este Mac → ⋯): escolhe 'Disable key expiry', para não perderes o acesso daqui a 180 dias."
else
  bad "Tailscale não instalado. Instala-o pela App Store ou em https://tailscale.com/download/mac"
fi

# ------------------------------------------------------------------ RustDesk
step "RustDesk (ecrã remoto completo)"
if [ ! -d /Applications/RustDesk.app ] && [ -n "$BREW" ] && [ $CHECK_ONLY = 0 ]; then
  "$BREW" install --cask rustdesk || true
fi
if [ -d /Applications/RustDesk.app ]; then
  ok "RustDesk instalado."
  warn "RustDesk: abre-o e dá as 3 permissões que ele pede (Gravação de ecrã, Acessibilidade, Monitorização de entrada)."
  warn "RustDesk → Definições → Segurança: ativa 'Ativar acesso direto por IP' e define uma 'Palavra-passe permanente' forte."
  warn "RustDesk → Definições → Geral: ativa o arranque com o sistema ('Iniciar serviço'), para funcionar mesmo no ecrã de login."
  [ $CHECK_ONLY = 0 ] && open -a RustDesk
else
  bad "RustDesk não instalado. Descarrega o .dmg para Apple Silicon (aarch64) em https://github.com/rustdesk/rustdesk/releases/latest"
fi

# ------------------------------------------------------------------ resumo
step "Resumo"
if [ ${#TODO[@]} -eq 0 ]; then
  echo "  ${G}Está tudo pronto.${N}"
else
  echo "  Falta fazer à mão:"
  i=1; for t in "${TODO[@]}"; do echo "   $i. $t"; i=$((i+1)); done
fi
echo
echo "  Para te ligares de fora (com o Tailscale ligado no outro dispositivo):"
echo "   • RustDesk:        ${TS_IP:-<IP Tailscale do Mac>}  (no campo 'ID', usa o IP)"
echo "   • VNC (Remmina):   vnc://${TS_IP:-<IP>}"
echo "   • SSH:             ssh $(whoami)@${TS_DNS:-${TS_IP:-<IP>}}"
echo
echo "  Para voltares a verificar mais tarde:  ./setup-mac.sh --check"
