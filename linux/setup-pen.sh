#!/bin/bash
# Prepara o Linux (Mint/Ubuntu) da pen para te ligares ao Mac de casa.
# Instala o Tailscale e o RustDesk e liga o Tailscale à tua conta.
# Uso:  bash setup-pen.sh
set -e
RUSTDESK_VER="1.5.5"
MAC_IP="100.70.59.102"        # IP Tailscale do Mac (tailscale ip -4 no Mac)

echo "== Tailscale =="
if ! command -v tailscale >/dev/null; then
  curl -fsSL https://tailscale.com/install.sh | sh
fi

echo "== RustDesk =="
if ! command -v rustdesk >/dev/null; then
  ARCH=$(uname -m)            # x86_64 na maioria dos PCs
  DEB="/tmp/rustdesk.deb"
  wget -q --show-progress -O "$DEB" \
    "https://github.com/rustdesk/rustdesk/releases/download/${RUSTDESK_VER}/rustdesk-${RUSTDESK_VER}-${ARCH}.deb"
  sudo apt-get install -y "$DEB"
fi

echo "== Ligar o Tailscale =="
if ! tailscale status >/dev/null 2>&1; then
  echo "Vai abrir (ou mostrar) um link. Inicia sessão com a MESMA conta do Mac."
  sudo tailscale up --hostname="pen-linux"
fi

if tailscale ping -c 1 "$MAC_IP" >/dev/null 2>&1; then
  echo "✔ O Mac ($MAC_IP) responde pelo Tailscale."
else
  echo "! O Mac ($MAC_IP) não respondeu. Está ligado, com Wi-Fi e com o Tailscale ativo?"
fi

echo
echo "Pronto. Abre o RustDesk (menu → Internet → RustDesk), escreve $MAC_IP no ID e liga-te."
echo "Alternativa sem RustDesk (terminal):  ssh vascojesus@$MAC_IP"
nohup rustdesk >/dev/null 2>&1 &
