# Mac Remote

> **Acesso total ao Mac (ecrã completo) de qualquer computador ou do iPhone:** corre `./setup-mac.sh` no Mac.
> O script configura a energia, o SSH e as atualizações, instala o Tailscale e o RustDesk (se tiveres Homebrew) e
> diz-te o que falta fazer à mão. Depois ligas-te com o **RustDesk** (Linux, Windows, iPhone) ao IP Tailscale do Mac.
> `./setup-mac.sh --check` só verifica, sem mudar nada.
>
> A app abaixo (trackpad, teclado e ações) é um complemento leve para o iPhone.

Controla o Mac a partir do iPhone (trackpad, teclado e ações rápidas) através da tua rede **Tailscale**.

```
iPhone (app no ecrã principal)  ──Tailscale (WireGuard)──▶  Mac: server.py
   trackpad · teclado · ações                                CGEvent / osascript
```

## Instalação (uma vez)

1. **Tailscale** no Mac e no iPhone, com a mesma conta (App Store nos dois).
2. Copia esta pasta para o Mac, por exemplo para `~/mac-remote`.
3. No Terminal do Mac:
   ```bash
   cd ~/mac-remote
   ./run.sh
   ```
   Na primeira vez instala as dependências. No fim mostra um link, por exemplo
   `http://meu-mac.tail1234.ts.net:8765/?token=...`
4. **Permissão de Acessibilidade** (obrigatória para o rato e o teclado): vai a Definições do Sistema →
   Privacidade e segurança → **Acessibilidade** e ativa a app onde o `run.sh` está a correr (o Terminal,
   ou o iTerm). Depois **reinicia o `./run.sh`**.
5. No iPhone, com o Tailscale ligado, abre o link no **Safari** e depois Partilhar → **Adicionar ao ecrã principal**.
   Faz isto a partir do link com o token: a app do ecrã principal guarda-o.

## Gestos

| Gesto | Ação |
|---|---|
| 1 dedo a mover | mover o cursor (com aceleração) |
| toque | clique (dois toques = duplo clique) |
| toque com 2 dedos | clique direito |
| 2 dedos a mover | scroll (com inércia) |
| manter premido ~0,4 s e mover | arrastar (o pad fica azul) |
| botões Clique / Direito | premir e manter também serve para arrastar |

**Teclado** (botão ⌨︎): escreve com o teclado do iPhone, acentos incluídos. A barra por cima tem
⌘ ⌥ ⌃ ⇧ (um toque aplica-se à próxima tecla, dois toques trancam), esc, tab, setas, ⌘C/⌘V/⌘Z.
Por exemplo, ⌘ e depois `s` grava.

Em ⚙︎ ajustas a sensibilidade, a aceleração, a velocidade e o sentido do scroll.

## Ações rápidas

Ficam em `~/.mac-remote/config.json` (criado na primeira execução). As alterações aparecem quando voltas a abrir o separador.

```json
{"id": "vscode", "group": "Apps", "label": "VS Code", "icon": "💻", "type": "open_app", "value": "Visual Studio Code"}
```

| `type` | `value` |
|---|---|
| `media` | `play_pause`, `next`, `previous`, `volume_up`, `volume_down`, `mute`, `brightness_up`, `brightness_down` |
| `keys` | combinação, ex. `cmd+shift+4`, `ctrl+up` |
| `open_app` | nome da app |
| `url` | link a abrir |
| `shortcut` | nome de um Atalho (app Atalhos) |
| `applescript` | script AppleScript |
| `shell` | comando de terminal |

Opções: `"repeat": true` repete enquanto o botão está premido; `"confirm": true` pede confirmação.
O iPhone só envia o `id`. Os comandos ficam no Mac, por isso ninguém consegue correr comandos arbitrários.

## Arrancar sozinho com o Mac

```bash
./install-autostart.sh          # instala o LaunchAgent
tail -f ~/.mac-remote/server.log  # para veres o link
./install-autostart.sh --uninstall
```
⚠️ Neste modo a permissão de Acessibilidade é dada ao **python** do `.venv`, e não ao Terminal.
O script mostra-te o caminho. Arrasta-o para a lista de Acessibilidade com o botão `+` (usa ⌘⇧G para colar o caminho).

## Segurança

- Por omissão o servidor só escuta no **IP Tailscale** do Mac, por isso não é acessível na rede local nem na internet.
- Cada ligação precisa do **token** (guardado em `~/.mac-remote/token`). Para gerar um novo: `./run.sh --new-token`.
- Opcional: nas ACLs do Tailscale podes restringir a porta 8765 do Mac ao teu iPhone.
- **HTTPS (opcional):** `./run.sh --serve` e depois `tailscale serve --bg 8765` (é preciso ativar HTTPS na
  consola do Tailscale). O link passa a `https://meu-mac.….ts.net/?token=…`.

## Problemas comuns

- **Ponto vermelho no topo**: o Tailscale está desligado no iPhone, ou o servidor não está a correr.
- **O cursor não mexe, mas as ações de apps funcionam**: falta a permissão de Acessibilidade (ou reiniciar depois de a dares).
- **Teclas de volume ou brilho não fazem nada**: alguns teclados ou monitores externos ignoram-nas. Usa uma ação `applescript`,
  por exemplo `set volume output volume ((output volume of (get volume settings)) + 6)`.
- **Atalhos com letras trocadas** num layout não-US: os atalhos usam a posição das teclas (layout US).
  O texto normal escreve-se sempre bem, seja qual for o layout.

## Ficheiros

- `server.py`: servidor HTTP/WebSocket (aiohttp), token, ações
- `control.py`: rato, teclado e teclas multimédia via Quartz/CGEvent. Fora do macOS (ou com `MAC_REMOTE_DRYRUN=1`) só regista as ações no log
- `static/`: app web do iPhone (PWA)
- `default_config.json`: ações por omissão
