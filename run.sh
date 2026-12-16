#!/bin/bash
# Instala as dependências (na 1.ª vez) e arranca o Mac Remote.
set -e
cd "$(dirname "$0")"
if [ ! -d .venv ]; then
  echo "A criar ambiente Python e a instalar dependências…"
  python3 -m venv .venv
  .venv/bin/pip install -q --upgrade pip
  .venv/bin/pip install -q -r requirements.txt
fi
exec .venv/bin/python server.py "$@"
