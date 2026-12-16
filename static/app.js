"use strict";

/* ===================================================== definições + token */
const DEFAULTS = { sens: 1.6, accel: 1.2, scroll: 1.2, invert: false, inertia: true };
const settings = Object.assign({}, DEFAULTS, JSON.parse(localStorage.getItem("mr.settings") || "{}"));
const saveSettings = () => localStorage.setItem("mr.settings", JSON.stringify(settings));

const params = new URLSearchParams(location.search);
let token = params.get("token") || localStorage.getItem("mr.token") || "";
if (params.get("token")) localStorage.setItem("mr.token", token);

const $ = (s) => document.querySelector(s);
const $$ = (s) => [...document.querySelectorAll(s)];

function toast(msg, ms = 1800) {
  const t = $("#toast");
  t.textContent = msg; t.hidden = false;
  clearTimeout(toast._t); toast._t = setTimeout(() => (t.hidden = true), ms);
}

/* ===================================================== ligação WebSocket */
let ws = null, backoff = 500;
function connect() {
  if (!token) { toast("Falta o token: abre o link que o Mac mostrou, ou cola-o nas definições.", 5000); return; }
  const proto = location.protocol === "https:" ? "wss" : "ws";
  ws = new WebSocket(`${proto}://${location.host}/ws?token=${encodeURIComponent(token)}`);
  ws.onopen = () => { $("#status").classList.add("on"); backoff = 500; loadActions(); };
  ws.onclose = () => {
    $("#status").classList.remove("on");
    setTimeout(connect, backoff); backoff = Math.min(backoff * 2, 8000);
  };
  ws.onmessage = (e) => { const m = JSON.parse(e.data); if (m.t === "error") toast("Erro: " + m.msg); };
}
function send(m) { if (ws && ws.readyState === 1) ws.send(JSON.stringify(m)); }
document.addEventListener("visibilitychange", () => {
  // o iOS mata o socket em segundo plano; volta a ligar logo que a app reaparece
  if (!document.hidden && (!ws || ws.readyState > 1)) { backoff = 500; connect(); }
});

/* ===================================================== separadores */
$$(".tab").forEach((b) => b.addEventListener("click", () => {
  $$(".tab").forEach((x) => x.classList.toggle("active", x === b));
  $$(".view").forEach((v) => v.classList.toggle("active", v.id === "view-" + b.dataset.view));
  if (b.dataset.view !== "pad") closeKeyboard();
}));

/* ===================================================== trackpad */
const pad = $("#pad");
const TAP_MS = 220, TAP_MOVE = 8, HOLD_MS = 380;

let acc = { dx: 0, dy: 0, sx: 0, sy: 0 };  // acumulado até ao próximo frame
let rafPending = false;
function flush() {
  rafPending = false;
  if (acc.dx || acc.dy) { send({ t: "move", dx: +acc.dx.toFixed(2), dy: +acc.dy.toFixed(2) }); }
  // o scroll vai em píxeis inteiros: guarda a parte fracionária para o próximo frame
  const sx = Math.trunc(acc.sx), sy = Math.trunc(acc.sy);
  if (sx || sy) send({ t: "scroll", dx: sx, dy: sy });
  acc = { dx: 0, dy: 0, sx: acc.sx - sx, sy: acc.sy - sy };
}
function schedule() { if (!rafPending) { rafPending = true; requestAnimationFrame(flush); } }

let g = null;        // gesto atual
let dragging = false;
let inertiaRaf = null;

function centroid(touches) {
  let x = 0, y = 0;
  for (const t of touches) { x += t.clientX; y += t.clientY; }
  return { x: x / touches.length, y: y / touches.length };
}

pad.addEventListener("touchstart", (e) => {
  e.preventDefault();
  cancelAnimationFrame(inertiaRaf);
  const now = performance.now();
  if (!g || e.touches.length === 1 && !g.active) {
    g = { start: now, maxTouches: 0, moved: 0, active: true, last: centroid(e.touches), lastT: now, vy: 0, vx: 0 };
  }
  g.maxTouches = Math.max(g.maxTouches, e.touches.length);
  g.last = centroid(e.touches); g.lastT = now;
  clearTimeout(g.holdTimer);
  if (e.touches.length === 1 && !dragging) {
    g.holdTimer = setTimeout(() => {
      if (g && g.active && g.moved < TAP_MOVE && g.maxTouches === 1) {
        dragging = true; pad.classList.add("dragging"); send({ t: "down", b: "left" });
      }
    }, HOLD_MS);
  }
}, { passive: false });

pad.addEventListener("touchmove", (e) => {
  e.preventDefault();
  if (!g) return;
  const now = performance.now();
  const c = centroid(e.touches);
  const dx = c.x - g.last.x, dy = c.y - g.last.y;
  const dt = Math.max(now - g.lastT, 1);
  g.last = c; g.lastT = now;
  g.moved += Math.hypot(dx, dy);
  if (g.moved > TAP_MOVE) clearTimeout(g.holdTimer);

  if (e.touches.length >= 2) {
    const k = settings.scroll * (settings.invert ? -1 : 1) * 1.6;
    acc.sx += dx * k; acc.sy += dy * k;
    g.vx = (dx * k) / dt; g.vy = (dy * k) / dt;   // px/ms para a inércia
    g.scrolled = true;
  } else if (!g.scrolled) {
    const speed = Math.hypot(dx, dy) / dt;          // px/ms
    const f = settings.sens * (1 + settings.accel * Math.min(speed, 2.5));
    acc.dx += dx * f; acc.dy += dy * f;
  }
  schedule();
}, { passive: false });

function endTouch(e) {
  e.preventDefault();
  if (!g || e.touches.length > 0) {
    if (g && e.touches.length > 0) g.last = centroid(e.touches);
    return;
  }
  clearTimeout(g.holdTimer);
  const dur = performance.now() - g.start;
  const isTap = dur < TAP_MS + 80 && g.moved < TAP_MOVE;
  if (dragging) {
    dragging = false; pad.classList.remove("dragging"); send({ t: "up", b: "left" });
  } else if (isTap && g.maxTouches === 1) {
    send({ t: "click", b: "left" });
  } else if (isTap && g.maxTouches === 2) {
    send({ t: "click", b: "right" });
  } else if (g.scrolled && settings.inertia && performance.now() - g.lastT < 60) {
    startInertia(g.vx, g.vy);
  }
  g = null;
}
pad.addEventListener("touchend", endTouch, { passive: false });
pad.addEventListener("touchcancel", endTouch, { passive: false });

function startInertia(vx, vy) {
  let last = performance.now();
  const step = (now) => {
    const dt = now - last; last = now;
    const decay = Math.pow(0.995, dt);
    vx *= decay; vy *= decay;
    if (Math.hypot(vx, vy) < 0.02) return;
    acc.sx += vx * dt; acc.sy += vy * dt; flush();
    inertiaRaf = requestAnimationFrame(step);
  };
  inertiaRaf = requestAnimationFrame(step);
}

// botões físicos de clique (premir e manter = arrastar com o outro dedo no pad)
for (const [id, b] of [["#btn-left", "left"], ["#btn-right", "right"]]) {
  const el = $(id);
  el.addEventListener("touchstart", (e) => { e.preventDefault(); el.classList.add("pressed"); send({ t: "down", b }); }, { passive: false });
  const up = (e) => { e.preventDefault(); el.classList.remove("pressed"); send({ t: "up", b }); };
  el.addEventListener("touchend", up, { passive: false });
  el.addEventListener("touchcancel", up, { passive: false });
  el.addEventListener("click", () => send({ t: "click", b }));  // rato/desktop
}

/* ===================================================== teclado */
const input = $("#kbd-input");
const SENTINEL = "​​";   // mantém sempre algo no campo para o ⌫ disparar eventos
const mods = new Set(), locked = new Set();

function resetInput() { input.value = SENTINEL; input.setSelectionRange(1, 1); }

function openKeyboard() {
  document.body.classList.add("kbd-open");
  $("#keybar").hidden = false;
  resetInput(); input.focus();
}
function closeKeyboard() {
  document.body.classList.remove("kbd-open");
  $("#keybar").hidden = true;
  input.blur();
}
$("#btn-kbd").addEventListener("click", openKeyboard);
$("#btn-kbd-close").addEventListener("click", closeKeyboard);
input.addEventListener("blur", () => setTimeout(() => {
  if (document.activeElement !== input && !$("#keybar").hidden && !keybarTouch) closeKeyboard();
}, 50));

function activeMods() { return [...new Set([...mods, ...locked])]; }
function clearOneShot() { mods.clear(); renderMods(); }
function renderMods() {
  $$(".mod").forEach((b) => {
    b.classList.toggle("on", mods.has(b.dataset.mod));
    b.classList.toggle("lock", locked.has(b.dataset.mod));
  });
}

function sendChar(ch) {
  const m = activeMods();
  if (m.length && !(m.length === 1 && m[0] === "shift")) {
    send({ t: "key", k: ch.toLowerCase(), mods: m });   // atalho, ex.: ⌘S
  } else {
    send({ t: "text", s: m.includes("shift") ? ch.toUpperCase() : ch });
  }
  clearOneShot();
}
function sendKey(k) { send({ t: "key", k, mods: activeMods() }); clearOneShot(); }

input.addEventListener("beforeinput", (e) => {
  switch (e.inputType) {
    case "insertText":
    case "insertReplacementText":
      if (e.data) { e.preventDefault(); [...e.data].forEach(sendChar); }
      break;
    case "insertLineBreak":
    case "insertParagraph":
      e.preventDefault(); sendKey("return"); break;
    case "deleteContentBackward":
    case "deleteWordBackward":
    case "deleteSoftLineBackward":
      e.preventDefault(); sendKey("backspace"); break;
  }
});
// fallback para casos que o iOS não deixa cancelar (ex.: composição de acentos)
input.addEventListener("input", () => {
  const v = input.value;
  if (v === SENTINEL) return;
  const typed = v.replaceAll("​", "");
  if (typed) [...typed].forEach(sendChar);
  else if (v.length < SENTINEL.length) sendKey("backspace");
  resetInput();
});
input.addEventListener("keydown", (e) => {
  if (e.key === "Enter") { e.preventDefault(); sendKey("return"); }
});

// barra de teclas especiais: não deixar roubar o foco ao campo (senão o teclado fecha)
let keybarTouch = false;
const keybar = $("#keybar");
keybar.addEventListener("touchstart", () => { keybarTouch = true; }, { passive: true });
keybar.addEventListener("mousedown", (e) => e.preventDefault());
keybar.addEventListener("touchend", (e) => {
  const btn = e.target.closest("button");
  e.preventDefault();             // impede o blur do input
  keybarTouch = false;
  if (btn) btn.click();
}, { passive: false });

let lastModTap = { mod: null, t: 0 };
$$(".mod").forEach((b) => b.addEventListener("click", () => {
  const m = b.dataset.mod, now = performance.now();
  if (lastModTap.mod === m && now - lastModTap.t < 350) {   // duplo toque = trancar
    mods.delete(m); locked.has(m) ? locked.delete(m) : locked.add(m);
  } else if (locked.has(m)) {
    locked.delete(m);
  } else {
    mods.has(m) ? mods.delete(m) : mods.add(m);
  }
  lastModTap = { mod: m, t: now };
  renderMods();
}));
$$("#keybar .k[data-key]").forEach((b) => b.addEventListener("click", () => sendKey(b.dataset.key)));
$$("#keybar .k[data-combo]").forEach((b) => b.addEventListener("click", () => {
  const parts = b.dataset.combo.split("+");
  send({ t: "key", k: parts.pop(), mods: parts });
}));

// manter o layout ajustado à zona visível quando o teclado do iOS está aberto
function fitViewport() {
  const vv = window.visualViewport;
  const h = vv ? vv.height : window.innerHeight;
  document.documentElement.style.setProperty("--vh", h + "px");
  window.scrollTo(0, 0);
}
if (window.visualViewport) {
  visualViewport.addEventListener("resize", fitViewport);
  visualViewport.addEventListener("scroll", fitViewport);
}
window.addEventListener("resize", fitViewport);
fitViewport();

/* ===================================================== ações rápidas */
async function loadActions() {
  const box = $("#actions");
  try {
    const r = await fetch(`/api/actions?token=${encodeURIComponent(token)}`);
    if (!r.ok) throw new Error(r.status === 401 ? "token inválido" : "HTTP " + r.status);
    const { actions } = await r.json();
    box.innerHTML = "";
    if (!actions.length) { box.innerHTML = '<p class="empty">Sem ações. Edita ~/.mac-remote/config.json no Mac.</p>'; return; }
    const groups = {};
    actions.forEach((a) => (groups[a.group || "Outras"] ||= []).push(a));
    for (const [name, list] of Object.entries(groups)) {
      const h = document.createElement("h3"); h.textContent = name; box.append(h);
      const grid = document.createElement("div"); grid.className = "grid"; box.append(grid);
      for (const a of list) grid.append(actionButton(a));
    }
  } catch (err) {
    box.innerHTML = `<p class="empty">Não consegui carregar as ações (${err.message}).</p>`;
  }
}

function actionButton(a) {
  const b = document.createElement("button");
  b.className = "action";
  b.innerHTML = `<span class="ico"></span><span class="lbl"></span>`;
  b.querySelector(".ico").textContent = a.icon || "•";
  b.querySelector(".lbl").textContent = a.label || a.id;
  const fire = () => send({ t: "action", id: a.id });
  if (a.repeat) {
    let timer = null, rep = null;
    const stop = () => { clearTimeout(timer); clearInterval(rep); b.classList.remove("pressed"); };
    b.addEventListener("touchstart", (e) => {
      e.preventDefault(); b.classList.add("pressed"); fire();
      timer = setTimeout(() => (rep = setInterval(fire, 120)), 400);
    }, { passive: false });
    b.addEventListener("touchend", stop); b.addEventListener("touchcancel", stop);
    b.addEventListener("click", (e) => { if (!("ontouchstart" in window)) fire(); });
  } else {
    b.addEventListener("click", () => {
      if (a.confirm && !confirm(`${a.label}?`)) return;
      fire();
    });
  }
  return b;
}

/* ===================================================== definições */
const dlg = $("#settings");
$("#btn-settings").addEventListener("click", () => {
  $("#set-sens").value = settings.sens;
  $("#set-accel").value = settings.accel;
  $("#set-scroll").value = settings.scroll;
  $("#set-invert").checked = settings.invert;
  $("#set-inertia").checked = settings.inertia;
  $("#set-token").value = token;
  dlg.showModal();
});
dlg.addEventListener("close", () => {
  settings.sens = +$("#set-sens").value;
  settings.accel = +$("#set-accel").value;
  settings.scroll = +$("#set-scroll").value;
  settings.invert = $("#set-invert").checked;
  settings.inertia = $("#set-inertia").checked;
  saveSettings();
  const t = $("#set-token").value.trim();
  if (t !== token) {
    token = t; localStorage.setItem("mr.token", t);
    if (ws) ws.close(); else connect();
  }
});

connect();
