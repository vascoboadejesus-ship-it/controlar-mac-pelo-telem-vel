#!/usr/bin/env python3
"""Mac Remote: controla o Mac a partir do iPhone pela tua rede Tailscale.

Uso:
    python3 server.py              # escuta só no IP Tailscale do Mac
    python3 server.py --serve      # escuta em 127.0.0.1 (para usar com `tailscale serve`, HTTPS)
    python3 server.py --host 0.0.0.0   # (não recomendado) qualquer interface
"""
import argparse
import asyncio
import hmac
import json
import logging
import os
import secrets
import shutil
import subprocess
import sys
from pathlib import Path

from aiohttp import WSMsgType, web

from control import MEDIA_KEYS, make_controller

ROOT = Path(__file__).resolve().parent
STATIC = ROOT / "static"
CONF_DIR = Path(os.environ.get("MAC_REMOTE_HOME", Path.home() / ".mac-remote"))
CONF_FILE = CONF_DIR / "config.json"
TOKEN_FILE = CONF_DIR / "token"

log = logging.getLogger("mac-remote")

TAILSCALE_CANDIDATES = [
    "tailscale",
    "/Applications/Tailscale.app/Contents/MacOS/Tailscale",
    "/usr/local/bin/tailscale",
    "/opt/homebrew/bin/tailscale",
]


# ---------------------------------------------------------------- configuração
def load_config():
    CONF_DIR.mkdir(parents=True, exist_ok=True)
    if not CONF_FILE.exists():
        shutil.copy(ROOT / "default_config.json", CONF_FILE)
        log.info("Criei %s (edita-o para mudares as ações rápidas)", CONF_FILE)
    with open(CONF_FILE, encoding="utf-8") as f:
        return json.load(f)


def load_token():
    CONF_DIR.mkdir(parents=True, exist_ok=True)
    if TOKEN_FILE.exists():
        return TOKEN_FILE.read_text().strip()
    token = secrets.token_urlsafe(24)
    TOKEN_FILE.write_text(token)
    os.chmod(TOKEN_FILE, 0o600)
    return token


def tailscale_cli():
    for c in TAILSCALE_CANDIDATES:
        path = shutil.which(c) or (c if os.path.exists(c) else None)
        if path:
            return path
    return None


def tailscale_ip():
    cli = tailscale_cli()
    if not cli:
        return None
    try:
        out = subprocess.run([cli, "ip", "-4"], capture_output=True, text=True, timeout=5)
        ip = out.stdout.strip().splitlines()[0] if out.stdout.strip() else None
        return ip
    except Exception:
        return None


def tailscale_dnsname():
    cli = tailscale_cli()
    if not cli:
        return None
    try:
        out = subprocess.run([cli, "status", "--json"], capture_output=True, text=True, timeout=5)
        return json.loads(out.stdout)["Self"]["DNSName"].rstrip(".")
    except Exception:
        return None


# ---------------------------------------------------------------- ações
def parse_combo(combo):
    """'cmd+shift+3' -> ('3', ['cmd', 'shift'])"""
    parts = [p.strip().lower() for p in combo.split("+")]
    aliases = {"command": "cmd", "option": "alt", "opt": "alt", "control": "ctrl"}
    parts = [aliases.get(p, p) for p in parts]
    mods = [p for p in parts[:-1]]
    return parts[-1], mods


def run_action(ctl, action):
    t, v = action["type"], action.get("value", "")
    if t == "media":
        if v not in MEDIA_KEYS:
            raise ValueError(f"tecla multimédia desconhecida: {v}")
        ctl.media(v)
    elif t == "keys":
        key, mods = parse_combo(v)
        ctl.key(key, mods)
    elif t == "open_app":
        ctl.open_app(v)
    elif t == "url":
        ctl.open_url(v)
    elif t == "shortcut":
        ctl.shortcut(v)
    elif t == "applescript":
        ctl.applescript(v)
    elif t == "shell":
        ctl.run_shell(v)
    else:
        raise ValueError(f"tipo de ação desconhecido: {t}")


# ---------------------------------------------------------------- web
def check_token(request):
    token = request.query.get("token") or request.headers.get("X-Token", "")
    return hmac.compare_digest(token.encode(), request.app["token"].encode())


async def api_actions(request):
    if not check_token(request):
        raise web.HTTPUnauthorized(text="token inválido")
    cfg = load_config()  # relê para apanhar alterações sem reiniciar
    request.app["config"] = cfg
    public = [{k: a.get(k) for k in ("id", "group", "label", "icon", "repeat", "confirm")}
              for a in cfg.get("actions", [])]
    return web.json_response({"actions": public})


async def ws_handler(request):
    if not check_token(request):
        raise web.HTTPUnauthorized(text="token inválido")
    ws = web.WebSocketResponse(heartbeat=15)
    await ws.prepare(request)
    ctl = request.app["ctl"]
    who = request.headers.get("Tailscale-User-Login") or request.remote
    log.info("ligado: %s", who)
    try:
        async for msg in ws:
            if msg.type != WSMsgType.TEXT:
                continue
            try:
                m = json.loads(msg.data)
                handle(request.app, ctl, m)
            except Exception as e:
                log.exception("erro a processar %r", msg.data)
                await ws.send_json({"t": "error", "msg": str(e)})
    finally:
        # nunca deixar um botão do rato "preso" se a ligação cair a meio de um arrasto
        for b in list(getattr(ctl, "buttons_down", ())):
            ctl.mouse_up(b)
        log.info("desligado: %s", who)
    return ws


def handle(app, ctl, m):
    t = m.get("t")
    if t == "move":
        ctl.move(float(m["dx"]), float(m["dy"]))
    elif t == "scroll":
        ctl.scroll(float(m.get("dx", 0)), float(m.get("dy", 0)))
    elif t == "click":
        ctl.click(m.get("b", "left"))
    elif t == "down":
        ctl.mouse_down(m.get("b", "left"))
    elif t == "up":
        ctl.mouse_up(m.get("b", "left"))
    elif t == "text":
        ctl.type_text(str(m["s"])[:2000])
    elif t == "key":
        ctl.key(str(m["k"]), [str(x) for x in m.get("mods", [])])
    elif t == "action":
        actions = {a["id"]: a for a in app["config"].get("actions", [])}
        a = actions.get(m.get("id"))
        if not a:
            raise ValueError("ação desconhecida")
        log.info("ação: %s", a["id"])
        run_action(ctl, a)
    elif t == "ping":
        pass
    else:
        raise ValueError(f"mensagem desconhecida: {t}")


@web.middleware
async def no_cache(request, handler):
    resp = await handler(request)
    resp.headers["Cache-Control"] = "no-store"
    return resp


async def index(request):
    return web.FileResponse(STATIC / "index.html")


def make_app(token, config):
    app = web.Application(middlewares=[no_cache])
    app["token"] = token
    app["config"] = config
    app["ctl"] = make_controller()
    app.router.add_get("/", index)
    app.router.add_get("/api/actions", api_actions)
    app.router.add_get("/ws", ws_handler)
    app.router.add_static("/", STATIC)
    return app


def main():
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    p = argparse.ArgumentParser(description="Mac Remote")
    p.add_argument("--host", help="interface onde escutar (por omissão: IP Tailscale)")
    p.add_argument("--port", type=int)
    p.add_argument("--serve", action="store_true",
                   help="escutar em 127.0.0.1 para usar atrás de `tailscale serve` (HTTPS)")
    p.add_argument("--new-token", action="store_true", help="gerar um token novo")
    args = p.parse_args()

    if args.new_token and TOKEN_FILE.exists():
        TOKEN_FILE.unlink()
    config = load_config()
    token = load_token()
    port = args.port or config.get("port", 8765)

    if args.serve:
        host = "127.0.0.1"
        dns = tailscale_dnsname() or "<nome-do-mac>.<tailnet>.ts.net"
        url = f"https://{dns}/?token={token}"
        extra = f"\n  Corre também (uma vez):  tailscale serve --bg {port}\n"
    else:
        host = args.host or tailscale_ip()
        if not host:
            sys.exit("Não encontrei o Tailscale. Instala-o e liga-te (ou usa --host).")
        url = f"http://{tailscale_dnsname() or host}:{port}/?token={token}"
        extra = ""

    print("\n" + "=" * 64)
    print("  Mac Remote a correr.")
    print(f"  No iPhone (com o Tailscale ligado) abre no Safari:\n\n  {url}\n")
    print("  Depois: Partilhar → 'Adicionar ao ecrã principal'." + extra)
    print("=" * 64 + "\n")

    web.run_app(make_app(token, config), host=host, port=port, print=None)


if __name__ == "__main__":
    main()
