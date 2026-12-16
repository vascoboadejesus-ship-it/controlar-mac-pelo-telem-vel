"""Controlo do rato, teclado e teclas multimédia do macOS (Quartz / CGEvent).

Fora do macOS (ou com MAC_REMOTE_DRYRUN=1) usa um backend que só regista as
ações no log, o que serve para testar a interface sem um Mac.
"""
import logging
import os
import subprocess
import sys
import time

log = logging.getLogger("control")

# Códigos de tecla (layout ANSI/US). Usados para atalhos com modificadores.
KEYCODES = {
    "a": 0, "s": 1, "d": 2, "f": 3, "h": 4, "g": 5, "z": 6, "x": 7, "c": 8, "v": 9,
    "b": 11, "q": 12, "w": 13, "e": 14, "r": 15, "y": 16, "t": 17,
    "1": 18, "2": 19, "3": 20, "4": 21, "6": 22, "5": 23, "=": 24, "9": 25, "7": 26,
    "-": 27, "8": 28, "0": 29, "]": 30, "o": 31, "u": 32, "[": 33, "i": 34, "p": 35,
    "l": 37, "j": 38, "'": 39, "k": 40, ";": 41, "\\": 42, ",": 43, "/": 44,
    "n": 45, "m": 46, ".": 47, "`": 50,
    "return": 36, "enter": 36, "tab": 48, "space": 49, "backspace": 51, "delete": 51,
    "escape": 53, "esc": 53, "forwarddelete": 117,
    "left": 123, "right": 124, "down": 125, "up": 126,
    "home": 115, "end": 119, "pageup": 116, "pagedown": 121,
    "f1": 122, "f2": 120, "f3": 99, "f4": 118, "f5": 96, "f6": 97,
    "f7": 98, "f8": 100, "f9": 101, "f10": 109, "f11": 103, "f12": 111,
}

# Teclas especiais do sistema (NX_KEYTYPE_*), enviadas como eventos NSSystemDefined.
MEDIA_KEYS = {
    "volume_up": 0, "volume_down": 1, "brightness_up": 2, "brightness_down": 3,
    "mute": 7, "play_pause": 16, "next": 17, "previous": 18,
}

DOUBLE_CLICK_TIME = 0.4  # segundos
DOUBLE_CLICK_DIST = 8    # pontos


class BaseController:
    def run_shell(self, cmd):
        log.info("shell: %s", cmd)
        subprocess.Popen(cmd, shell=True)

    def applescript(self, script):
        log.info("applescript: %s", script)
        subprocess.Popen(["osascript", "-e", script])

    def open_app(self, name):
        self.run_shell_args(["open", "-a", name])

    def open_url(self, url):
        self.run_shell_args(["open", url])

    def shortcut(self, name):
        self.run_shell_args(["shortcuts", "run", name])

    def run_shell_args(self, args):
        log.info("exec: %s", args)
        subprocess.Popen(args)


class DryRunController(BaseController):
    """Backend de teste: só regista."""
    buttons_down = set()

    def __getattr__(self, name):
        def _log(*a, **kw):
            log.info("[dry-run] %s %s %s", name, a, kw or "")
        return _log

    def run_shell(self, cmd):
        log.info("[dry-run] shell: %s", cmd)

    def applescript(self, script):
        log.info("[dry-run] applescript: %s", script)

    def run_shell_args(self, args):
        log.info("[dry-run] exec: %s", args)


class MacController(BaseController):
    def __init__(self):
        import Quartz  # pyobjc-framework-Quartz
        from AppKit import NSEvent  # pyobjc-framework-Cocoa
        self.Q = Quartz
        self.NSEvent = NSEvent
        self.buttons_down = set()
        self._last_click = (0.0, 0.0, 0.0, 0)  # t, x, y, count
        self._src = Quartz.CGEventSourceCreate(Quartz.kCGEventSourceStateHIDSystemState)
        try:
            from ApplicationServices import AXIsProcessTrusted
            if not AXIsProcessTrusted():
                log.warning("SEM PERMISSÃO DE ACESSIBILIDADE: o rato e o teclado não vão funcionar. "
                            "Ativa-a em Definições do Sistema → Privacidade e segurança → Acessibilidade "
                            "para a app onde corres isto (ex.: Terminal) e reinicia o servidor.")
        except Exception:  # pragma: no cover
            pass

    # ---------- rato ----------
    def _pos(self):
        loc = self.Q.CGEventGetLocation(self.Q.CGEventCreate(None))
        return loc.x, loc.y

    def _bounds(self):
        """União dos ecrãs ativos (suporta vários monitores)."""
        Q = self.Q
        err, ids, n = Q.CGGetActiveDisplayList(16, None, None)
        rects = [Q.CGDisplayBounds(d) for d in ids[:n]] or [Q.CGDisplayBounds(Q.CGMainDisplayID())]
        x0 = min(r.origin.x for r in rects)
        y0 = min(r.origin.y for r in rects)
        x1 = max(r.origin.x + r.size.width for r in rects)
        y1 = max(r.origin.y + r.size.height for r in rects)
        return x0, y0, x1 - 1, y1 - 1

    def move(self, dx, dy):
        Q = self.Q
        x, y = self._pos()
        x0, y0, x1, y1 = self._bounds()
        nx = min(max(x + dx, x0), x1)
        ny = min(max(y + dy, y0), y1)
        if "left" in self.buttons_down:
            etype, btn = Q.kCGEventLeftMouseDragged, Q.kCGMouseButtonLeft
        elif "right" in self.buttons_down:
            etype, btn = Q.kCGEventRightMouseDragged, Q.kCGMouseButtonRight
        else:
            etype, btn = Q.kCGEventMouseMoved, Q.kCGMouseButtonLeft
        ev = Q.CGEventCreateMouseEvent(self._src, etype, (nx, ny), btn)
        Q.CGEventSetIntegerValueField(ev, Q.kCGMouseEventDeltaX, int(dx))
        Q.CGEventSetIntegerValueField(ev, Q.kCGMouseEventDeltaY, int(dy))
        Q.CGEventPost(Q.kCGHIDEventTap, ev)

    def _button_event(self, button, down, click_state=1):
        Q = self.Q
        x, y = self._pos()
        if button == "right":
            etype = Q.kCGEventRightMouseDown if down else Q.kCGEventRightMouseUp
            btn = Q.kCGMouseButtonRight
        else:
            etype = Q.kCGEventLeftMouseDown if down else Q.kCGEventLeftMouseUp
            btn = Q.kCGMouseButtonLeft
        ev = Q.CGEventCreateMouseEvent(self._src, etype, (x, y), btn)
        Q.CGEventSetIntegerValueField(ev, Q.kCGMouseEventClickState, click_state)
        Q.CGEventPost(Q.kCGHIDEventTap, ev)

    def _click_count(self):
        t = time.monotonic()
        x, y = self._pos()
        lt, lx, ly, count = self._last_click
        if t - lt < DOUBLE_CLICK_TIME and abs(x - lx) < DOUBLE_CLICK_DIST and abs(y - ly) < DOUBLE_CLICK_DIST:
            count = min(count + 1, 3)
        else:
            count = 1
        self._last_click = (t, x, y, count)
        return count

    def click(self, button="left"):
        n = self._click_count() if button == "left" else 1
        self._button_event(button, True, n)
        self._button_event(button, False, n)

    def mouse_down(self, button="left"):
        self.buttons_down.add(button)
        self._button_event(button, True)

    def mouse_up(self, button="left"):
        self.buttons_down.discard(button)
        self._button_event(button, False)

    def scroll(self, dx, dy):
        Q = self.Q
        ev = Q.CGEventCreateScrollWheelEvent(self._src, Q.kCGScrollEventUnitPixel, 2, int(dy), int(dx))
        Q.CGEventPost(Q.kCGHIDEventTap, ev)

    # ---------- teclado ----------
    def _flags(self, mods):
        Q = self.Q
        f = 0
        if "cmd" in mods: f |= Q.kCGEventFlagMaskCommand
        if "shift" in mods: f |= Q.kCGEventFlagMaskShift
        if "alt" in mods: f |= Q.kCGEventFlagMaskAlternate
        if "ctrl" in mods: f |= Q.kCGEventFlagMaskControl
        return f

    def type_text(self, text):
        """Escreve texto Unicode (acentos incluídos) independentemente do layout."""
        Q = self.Q
        for ch in text:
            if ch == "\n":
                self.key("return")
                continue
            for down in (True, False):
                ev = Q.CGEventCreateKeyboardEvent(self._src, 0, down)
                Q.CGEventKeyboardSetUnicodeString(ev, len(ch.encode("utf-16-le")) // 2, ch)
                Q.CGEventPost(Q.kCGHIDEventTap, ev)

    def key(self, name, mods=()):
        """Carrega numa tecla (por nome) com modificadores, ex.: key('c', ['cmd'])."""
        Q = self.Q
        code = KEYCODES.get(name.lower())
        if code is None:
            if not mods:
                return self.type_text(name)
            log.warning("tecla desconhecida: %s", name)
            return
        flags = self._flags(mods)
        for down in (True, False):
            ev = Q.CGEventCreateKeyboardEvent(self._src, code, down)
            Q.CGEventSetFlags(ev, flags)
            Q.CGEventPost(Q.kCGHIDEventTap, ev)

    def media(self, name):
        key = MEDIA_KEYS[name]
        for down in (True, False):
            flags = 0xA00 if down else 0xB00
            ev = self.NSEvent.otherEventWithType_location_modifierFlags_timestamp_windowNumber_context_subtype_data1_data2_(
                14, (0, 0), flags, 0, 0, None, 8, (key << 16) | flags, -1)
            self.Q.CGEventPost(0, ev.CGEvent())


def make_controller():
    if sys.platform != "darwin" or os.environ.get("MAC_REMOTE_DRYRUN") == "1":
        log.warning("A correr em modo dry-run (sem controlo real do sistema).")
        return DryRunController()
    return MacController()
