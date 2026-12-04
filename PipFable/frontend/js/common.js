/* ==========================================================================
   PipFable — common.js (shared by every page)
   Shell (ticker/nav/footer), sessions, API helpers, charts, toasts, SFX.
   Auth lives on login.html; protected pages redirect there when logged out.
   Each page adds its own script which defines window.initPage() and,
   optionally, window.pageTick() / window.pageRefresh() hooks.
   ========================================================================== */
"use strict";

/* ---------------- tiny helpers ---------------- */
const $ = (id) => document.getElementById(id);
const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
const fmt$ = (n, d = 2) => (n < 0 ? "-$" : "$") + Math.abs(n).toLocaleString("en-US", {minimumFractionDigits: d, maximumFractionDigits: d});
const fmtPx = (n, dec) => Number(n).toLocaleString("en-US", {minimumFractionDigits: dec ?? 2, maximumFractionDigits: dec ?? 2});
const signed = (n, d = 2) => (n >= 0 ? "+" : "") + fmt$(n, d);
const timeAgo = (iso) => {
  if (!iso) return "—";
  const s = Math.max(1, (Date.now() - new Date(iso).getTime()) / 1000);
  if (s < 60) return `${Math.floor(s)}s ago`;
  if (s < 3600) return `${Math.floor(s / 60)}m ago`;
  if (s < 86400) return `${Math.floor(s / 3600)}h ago`;
  return new Date(iso).toLocaleString();
};
const ageStr = (sec) => {
  if (sec == null) return "—";
  if (sec < 90) return "just now";
  if (sec < 3600) return `${Math.floor(sec / 60)}m ago`;
  if (sec < 86400) return `${Math.floor(sec / 3600)}h ago`;
  return `${Math.floor(sec / 86400)}d ago`;
};
const curFile = () => location.pathname.split("/").pop() || "index.html";

async function api(path, opts = {}) {
  const headers = {"Content-Type": "application/json", ...((opts && opts.headers) || {})};
  if (S.session && !headers["X-Session-Token"]) headers["X-Session-Token"] = S.session;
  const res = await fetch(path, {...opts, headers});
  const data = await res.json().catch(() => ({ok: false, error: "Bad server response"}));
  if (res.status === 401 && S.session && !path.startsWith("/api/admin/")) {
    // Player session died (e.g., server restarted) — clear + send to login.
    S.session = ""; S.user = "";
    localStorage.removeItem("pf_session"); localStorage.removeItem("pf_user");
    const page = document.body.dataset.page || "";
    if (page !== "home" && page !== "login" && page !== "reset") {
      window.location.href = "login.html?next=" + encodeURIComponent(curFile());
    }
    throw new Error("Session expired — please log in again.");
  }
  if (!data.ok) throw new Error(data.error || "Request failed");
  return data;
}
const post = (path, body) => api(path, {method: "POST", body: JSON.stringify(body)});

/* ---------------- sound (tiny WebAudio blips) ---------------- */
let AC = null;
function blip(freq = 660, dur = 0.12, type = "sine", when = 0) {
  try {
    AC = AC || new (window.AudioContext || window.webkitAudioContext)();
    const o = AC.createOscillator(), g = AC.createGain();
    o.type = type; o.frequency.value = freq;
    g.gain.setValueAtTime(0.12, AC.currentTime + when);
    g.gain.exponentialRampToValueAtTime(0.001, AC.currentTime + when + dur);
    o.connect(g).connect(AC.destination);
    o.start(AC.currentTime + when); o.stop(AC.currentTime + when + dur);
  } catch (_) {}
}
const sfx = {
  click: () => blip(520, 0.07, "square"),
  win:   () => { blip(523, .12); blip(659, .12, "sine", .1); blip(784, .2, "sine", .2); },
  lose:  () => { blip(220, .18, "sawtooth"); blip(160, .25, "sawtooth", .12); },
  gold:  () => { blip(880, .1); blip(1174, .18, "sine", .09); },
  level: () => [523, 659, 784, 1046, 1318].forEach((f, i) => blip(f, .16, "triangle", i * .1)),
};

/* ---------------- toasts ---------------- */
function toast(html, kind = "") {
  const t = document.createElement("div");
  t.className = "toast " + kind;
  t.innerHTML = html;
  $("toasts").appendChild(t);
  setTimeout(() => { t.classList.add("out"); setTimeout(() => t.remove(), 450); }, 4200);
}
const toastXP = (xp) => xp > 0 && toast(`✨ <b>+${xp} XP</b> earned`, "gold");
function toastAchievements(list = []) {
  list.forEach((a) => {
    toast(`🎖️ <b>Achievement unlocked: ${esc(a.title)}</b> ${a.icon}<br><span class="muted">${esc(a.desc)} · +${a.bonus_xp} XP</span>`, "gold");
    sfx.gold();
  });
}
function handleRewards(r) {
  if (!r) return;
  if (r.xp_earned) toastXP(r.xp_earned);
  toastAchievements(r.achievements);
  if (r.leveled_up) showLevelUp(r.old_level, r.new_level);
}

function showLevelUp(oldL, newL) {
  sfx.level();
  const tierName = newL >= 20 ? "👑 Strategist" : newL >= 10 ? "⚔️ Trader" : newL >= 5 ? "🛡️ Apprentice" : "🌱 Beginner";
  $("lu-text").textContent = `Level ${oldL} → ${newL}`;
  $("lu-tier").innerHTML = `<span class="tier-pill">${tierName}</span>`;
  $("levelup").classList.remove("hidden");
}

/* ---------------- global state ---------------- */
const S = {
  user: localStorage.getItem("pf_user") || "",
  session: localStorage.getItem("pf_session") || "",
  data: null,            // /api/state payload
  prices: {},            // symbol -> {price, change_pct, history, decimals, stale, age, source}
  live: true,
  symbols: [],           // [{symbol, name, decimals, source, interval}]
  lessons: [], quizzes: [], achDefs: [], leaders: [],
  termSymbol: "BTC/USD", termSide: "LONG", termCandles: [], termMeta: {},
  mg: {round: 1, w: 0, l: 0, candles: [], locked: true, roundId: null, symbol: "BTC/USD", meta: null},
  quiz: {id: null, idx: 0, answers: [], def: null},
  lesson: {id: null},
  _booted: false,
};

/* ==========================================================================
   Shell: ticker + topbar + footer + overlays, injected around each page.
   Pages only contain their own <main> content.
   ========================================================================== */
const NAV = [
  ["index.html", "home", "Home", "home"],
  ["dashboard.html", "grid", "Dashboard", "dashboard"],
  ["profile.html", "user", "Profile", "profile"],
  ["learn.html", "book", "Academy", "learn", [
    ["quizzes.html", "scroll", "Quizzes", "quizzes"],
    ["predict.html", "orb", "Predict", "predict"],
    ["challenges.html", "calendar", "Challenges", "challenges"],
  ]],
  ["trade.html", "chart", "Trade", "trade"],
  ["journal.html", "receipt", "Journal", "journal"],
  ["leaderboard.html", "trophy", "Ranks", "leaderboard"],
  ["achievements.html", "medal", "Badges", "achievements"],
];

function injectShell() {
  const active = document.body.dataset.page || "";
  const nav = NAV.map(([href, ic, label, key, kids]) => {
    if (!kids) return `<a href="${href}" class="${active === key ? "active" : ""}">${icon(ic)}<span>${label}</span></a>`;
    const inTrail = active === key || kids.some(([, , , k]) => k === active);
    const items = kids.map(([h, i, l, k]) =>
      `<a href="${h}" class="${active === k ? "active" : ""}">${icon(i)}<span>${l}</span></a>`).join("");
    return `<div class="nav-drop${inTrail ? " active-trail" : ""}">` +
      `<a href="${href}" class="${active === key ? "active" : ""}">${icon(ic)}<span>${label}</span></a>` +
      `<button class="nav-caret" aria-haspopup="true" aria-expanded="false" aria-label="Open ${label} submenu">▾</button>` +
      `<div class="nav-menu hidden">${items}</div></div>`;
  }).join("") +
    `<a href="admin.html" id="nav-admin" class="${active === "admin" ? "active" : ""} hidden">${icon("shield")}<span>Admin</span></a>`;

  document.body.insertAdjacentHTML("afterbegin", `
<div id="ticker"><span id="live-badge" class="live">● LIVE</span><div id="ticker-track"></div></div>
<header id="topbar">
  <a class="brand" href="index.html">
    <span class="brand-mark">${icon("shield")}</span>
    <span class="brand-name">Pip<em>Fable</em></span>
    <span class="brand-sub">Trading RPG Academy</span>
  </a>
  <nav id="mainnav">${nav}</nav>
  <div id="userchip" class="hidden">
    <a href="profile.html" id="uc-avlink" title="Your profile"><img id="uc-avatar" class="uc-avatar" alt="avatar"></a>
    <div class="uc-main">
    <div class="uc-row">
      <span id="uc-name">—</span>
      <span id="uc-tier" class="tier-pill">🌱 Beginner</span>
    </div>
    <div class="uc-xpbar"><div id="uc-xpfill"></div><span id="uc-xptext"></span></div>
    <div class="uc-row small">
      <span id="uc-level">Lv 1</span>
      <span id="uc-streak" title="Win streak">🔥 0</span>
      <span id="uc-balance" title="Virtual balance">💰 $10,000</span>
    </div>
    </div>
  </div>
  <button id="theme-btn" class="btn ghost sm" title="Switch theme">${icon("moon")}</button>
  <button id="logout-btn" class="btn ghost sm hidden" title="Log out">⏻</button>
</header>`);

  document.body.insertAdjacentHTML("beforeend", `
<footer><span id="foot-ver" class="pill">v…</span> PipFable · paper trading on REAL live prices for education only — not financial advice · data: Binance Vision · Kraken · Yahoo Finance · <a href="${FEEDBACK_URL}"${FEEDBACK_TARGET}>Report a bug</a> · <button class="linklike" id="foot-admin">owner?</button></footer>
<div id="levelup" class="overlay hidden">
  <div class="modal levelup-card">
    <div class="lu-burst">🎉</div>
    <h1>LEVEL UP!</h1>
    <div id="lu-text" class="big"></div>
    <div id="lu-tier"></div>
    <button class="btn primary big" id="lu-close">Continue Quest ⚔️</button>
  </div>
</div>
<div id="toasts"></div>`);
}

function bindShell() {
  document.querySelectorAll("[data-icon]").forEach((el) =>
    el.insertAdjacentHTML("afterbegin", icon(el.dataset.icon)));
  document.querySelectorAll("#mainnav a").forEach((a) =>
    a.addEventListener("click", () => sfx.click()));
  $("lu-close").addEventListener("click", () => { sfx.click(); $("levelup").classList.add("hidden"); });
  $("logout-btn").addEventListener("click", () => { sfx.click(); logout(); });
  $("theme-btn").addEventListener("click", () => {
    sfx.click();
    applyTheme(document.body.classList.contains("light") ? "dark" : "light");
    if (window.pageTick) { try { window.pageTick(); } catch (_) {} } // redraw charts in new theme
  });
  applyTheme(document.body.classList.contains("light") ? "light" : "dark");
  document.querySelectorAll(".nav-caret").forEach((c) =>
    c.addEventListener("click", (e) => {
      e.stopPropagation(); sfx.click();
      const drop = c.closest(".nav-drop");
      const menu = drop.querySelector(".nav-menu");
      const willOpen = menu.classList.contains("hidden");
      closeNavMenus();
      menu.classList.toggle("hidden", !willOpen);
      drop.classList.toggle("open", willOpen);
      c.setAttribute("aria-expanded", String(willOpen));
    }));
  document.addEventListener("click", (e) => { if (!e.target.closest(".nav-drop")) closeNavMenus(); });
  document.addEventListener("keydown", (e) => { if (e.key === "Escape") closeNavMenus(); });
  $("foot-admin").addEventListener("click", () => {
    if (sessionStorage.getItem("pf_admin")) window.location.href = "admin.html";
    else window.location.href = "login.html?mode=admin";
  });
}

/* ==========================================================================
   Admin tab visibility + logout (player auth lives on login.html)
   ========================================================================== */
function updateAdminNav() {
  const show = !!sessionStorage.getItem("pf_admin");
  const btn = $("nav-admin");
  if (btn) btn.classList.toggle("hidden", !show);
}

function logout() {
  if (S.session) post("/api/auth/logout", {}).catch(() => {});
  S.session = ""; S.user = ""; S.data = null;
  localStorage.removeItem("pf_session"); localStorage.removeItem("pf_user"); localStorage.removeItem("pf_onboard");
  window.location.href = "index.html";
}

/* ==========================================================================
   Shared renders: user chip + ticker
   ========================================================================== */
function renderUserChip() {
  const u = S.data; if (!u) return;
  $("userchip").classList.remove("hidden");
  $("uc-name").textContent = u.username;
  $("uc-name").title = u.trader_name || u.username;
  const _av = $("uc-avatar");
  if (_av) { _av.src = avatarSrc(u.avatar); _av.alt = u.username; }
  const pill = `${u.tier.icon} ${u.tier.name}`;
  $("uc-tier").textContent = pill;
  $("uc-tier").style.color = u.tier.color;
  $("uc-level").textContent = `Lv ${u.level.level}`;
  $("uc-streak").textContent = `🔥 ${u.streak}`;
  $("uc-balance").textContent = `💰 ${fmt$(u.balance, 0)}`;
  $("uc-xpfill").style.width = (u.level.progress * 100).toFixed(1) + "%";
  $("uc-xptext").textContent = `${u.level.xp_into_level}/${u.level.xp_for_next} XP`;
}

function renderTicker() {
  const badge = $("live-badge");
  const syms = Object.entries(S.prices);
  if (!syms.length) {
    badge.textContent = "● OFFLINE"; badge.className = "off";
    $("ticker-track").innerHTML = `<span class="tick-item muted">market feed unreachable — retrying…</span>`;
    return;
  }
  const anyStale = syms.some(([_, p]) => p.stale);
  const allLive = S.live && !anyStale;
  badge.textContent = allLive ? "● LIVE" : "● DELAYED";
  badge.className = allLive ? "live" : "delayed";
  const items = syms.map(([s, p]) => {
    const up = p.change_pct >= 0;
    return `<span class="tick-item" title="${esc(p.source || "")} · updated ${ageStr(p.age)}">${esc(s)} <b>${fmtPx(p.price, p.decimals)}</b>` +
      `<span class="${up ? "up" : "down"}">${up ? "▲" : "▼"} ${p.change_pct.toFixed(2)}%</span>${p.stale ? " <span class='pill'>delayed</span>" : ""}</span>`;
  }).join("");
  $("ticker-track").innerHTML = items + items; // doubled for seamless loop
}

/* ==========================================================================
   Candle chart renderer (shared by Predict + Trade pages)
   ========================================================================== */
function drawCandles(canvas, candles, opts = {}) {
  const ctx = canvas.getContext("2d");
  const W = canvas.width, H = canvas.height, pad = 46;
  ctx.clearRect(0, 0, W, H);
  if (!candles.length) return;
  const all = candles.flatMap((c) => [c.h, c.l]);
  let mn = Math.min(...all), mx = Math.max(...all);
  const span = (mx - mn) || 1; mx += span * 0.08; mn -= span * 0.08;
  const X = (i) => pad + (i + 0.5) * ((W - pad - 14) / candles.length);
  const Y = (p) => 10 + (1 - (p - mn) / (mx - mn)) * (H - 44);
  // grid
  const _lt = document.body.classList.contains("light");
  ctx.strokeStyle = _lt ? "rgba(70,85,130,.28)" : "rgba(139,148,184,.15)";
  ctx.fillStyle = _lt ? "#5b648a" : "#8b94b8";
  ctx.font = "11px sans-serif"; ctx.lineWidth = 1;
  for (let g = 0; g <= 4; g++) {
    const p = mn + (mx - mn) * g / 4, y = Y(p);
    ctx.beginPath(); ctx.moveTo(pad, y); ctx.lineTo(W - 10, y); ctx.stroke();
    ctx.fillText(fmtPx(p, opts.decimals ?? 2), 2, y + 4);
  }
  const cw = Math.max(3, ((W - pad - 14) / candles.length) * 0.62);
  candles.forEach((c, i) => {
    const up = c.c >= c.o;
    const col = c.ghost ? (_lt ? "#9aa7c7" : "#5b6b8c") : up ? "#10b981" : "#ef4444";
    ctx.strokeStyle = col; ctx.fillStyle = c.ghost ? (_lt ? "rgba(120,135,175,.45)" : "rgba(91,107,140,.35)") : col;
    ctx.lineWidth = Math.max(1, cw * 0.18);
    ctx.beginPath(); ctx.moveTo(X(i), Y(c.h)); ctx.lineTo(X(i), Y(c.l)); ctx.stroke();
    const yO = Y(c.o), yC = Y(c.c);
    ctx.fillStyle = c.ghost ? (_lt ? "rgba(120,135,175,.5)" : "rgba(91,107,140,.4)") : col;
    if (up) { ctx.globalAlpha = c.ghost ? 1 : 0.85; }
    ctx.fillRect(X(i) - cw / 2, Math.min(yO, yC), cw, Math.max(2, Math.abs(yC - yO)));
    ctx.globalAlpha = 1;
  });
  // entry markers for open positions
  (opts.markers || []).forEach((m) => {
    const y = Y(m.price);
    ctx.setLineDash([5, 4]); ctx.strokeStyle = m.side === "LONG" ? "#10b981" : "#ef4444";
    ctx.beginPath(); ctx.moveTo(pad, y); ctx.lineTo(W - 10, y); ctx.stroke(); ctx.setLineDash([]);
    ctx.fillStyle = ctx.strokeStyle; ctx.fillText(`${m.side} @ ${fmtPx(m.price, opts.decimals ?? 2)}`, pad + 4, y - 5);
  });
  // last price line
  const last = candles[candles.length - 1].c;
  ctx.strokeStyle = _lt ? "#b8860b" : "rgba(240,185,11,.7)"; ctx.setLineDash([3, 3]);
  ctx.beginPath(); ctx.moveTo(pad, Y(last)); ctx.lineTo(W - 10, Y(last)); ctx.stroke(); ctx.setLineDash([]);
  return {mn, mx};
}

function drawMessage(canvas, msg, sub = "") {
  const ctx = canvas.getContext("2d");
  ctx.clearRect(0, 0, canvas.width, canvas.height);
  ctx.fillStyle = document.body.classList.contains("light") ? "#5b648a" : "#8b94b8"; ctx.textAlign = "center";
  ctx.font = "700 18px sans-serif";
  ctx.fillText(msg, canvas.width / 2, canvas.height / 2 - 8);
  if (sub) { ctx.font = "13px sans-serif"; ctx.fillText(sub, canvas.width / 2, canvas.height / 2 + 18); }
  ctx.textAlign = "left";
}

/* ==========================================================================
   Boot + refresh + polling (per page load)
   ========================================================================== */
async function refreshCommon() {
  if (!S.user) return;
  try {
    const st = await api("/api/state");
    S.data = st.user;
  } catch (e) { console.warn("state:", e.message); return; }
  try {
    const px = await api("/api/prices");
    S.prices = px.prices; S.live = px.live;
  } catch (e) { S.live = false; console.warn("prices:", e.message); }
  renderUserChip(); renderTicker();
  if (S._booted && window.pageRefresh) window.pageRefresh();
}

function tickResetCountdown() {
  const el = $("ch-reset"); if (!el) return;
  const now = new Date();
  const mid = new Date(Date.UTC(now.getUTCFullYear(), now.getUTCMonth(), now.getUTCDate() + 1));
  const s = Math.max(0, Math.floor((mid - now) / 1000));
  const h = String(Math.floor(s / 3600)).padStart(2, "0"), m = String(Math.floor(s % 3600 / 60)).padStart(2, "0"), ss = String(s % 60).padStart(2, "0");
  el.textContent = `resets in ${h}:${m}:${ss}`;
}

function startPolling() {
  setInterval(async () => {
    try {
      const px = await api("/api/prices");
      S.prices = px.prices; S.live = px.live;
    } catch (_) { S.live = false; }
    renderTicker();
    if (window.pageTick) window.pageTick();
  }, 5000);
  setInterval(refreshCommon, 20000);
  setInterval(tickResetCountdown, 1000);
}

async function bootCommon() {
  try {
    S.symbols = (await api("/api/symbols")).symbols;
  } catch (e) { console.warn(e); }
  try {
    const h = await api("/api/health");
    if (h.version) $("foot-ver").textContent = "v" + h.version;
  } catch (_) { /* version badge stays placeholder */ }
  updateAdminNav();
  const page = document.body.dataset.page || "";
  const isPublic = page === "home" || page === "login" || page === "reset" || page === "admin";
  if (S.session) {
    try {
      const me = await api("/api/auth/me");
      S.user = me.username;
      localStorage.setItem("pf_user", S.user);
      if (me.need_onboarding) localStorage.setItem("pf_onboard", "1");
      $("logout-btn").classList.remove("hidden");
      await refreshCommon();
    } catch (e) {
      S.session = "";
      localStorage.removeItem("pf_session");
    }
  }
  if (!S.user && !isPublic) {
    window.location.href = "login.html?next=" + encodeURIComponent(curFile());
    return;
  }
  if (S.user && page !== "login" && localStorage.getItem("pf_onboard")) {
    setTimeout(openOnboarding, 400); // brand-new hero? pick username + avatar first
  }
  startPolling();
  S._booted = true;
  if (window.initPage) await window.initPage();
}

document.addEventListener("DOMContentLoaded", () => {
  injectShell();
  bindShell();
  bootCommon();
});

/* ==========================================================================
   Avatars + username onboarding popup (shown once, right after signup)
   ========================================================================== */
const AVATARS = ["bull", "bear", "whale", "rocket", "robot", "wizard",
                 "astronaut", "diamond", "samurai", "king"];
const AVATAR_LABEL = { bull: "Bull", bear: "Bear", whale: "Whale", rocket: "Rocket",
  robot: "Robot", wizard: "Wizard", astronaut: "Astronaut", diamond: "Diamond Hands",
  samurai: "Samurai", king: "Bull King" };

function avatarSrc(a) {
  return (a && a.startsWith("data:image/")) ? a
    : `img/avatars/${AVATARS.includes(a) ? a : "bull"}.png`;
}

/* Shrink any gallery photo to a 128px square JPEG data-URL. */
function processAvatarFile(file) {
  return new Promise((resolve, reject) => {
    if (!file || !file.type.startsWith("image/")) return reject(new Error("Pick an image file."));
    if (file.size > 8 * 1024 * 1024) return reject(new Error("Image too large (max 8 MB)."));
    const img = new Image();
    img.onload = () => {
      try {
        const S = 128, cv = document.createElement("canvas");
        cv.width = S; cv.height = S;
        const side = Math.min(img.width, img.height);
        cv.getContext("2d").drawImage(img, (img.width - side) / 2, (img.height - side) / 2,
                                      side, side, 0, 0, S, S);
        URL.revokeObjectURL(img.src);
        resolve(cv.toDataURL("image/jpeg", 0.85));
      } catch (e) { reject(new Error("Could not read that image.")); }
    };
    img.onerror = () => reject(new Error("Could not read that image."));
    img.src = URL.createObjectURL(file);
  });
}

function avatarPickerHTML(selected) {
  const tiles = AVATARS.map((a) =>
    `<button type="button" class="av-pick${a === selected ? " sel" : ""}" data-av="${a}" title="${AVATAR_LABEL[a]}">` +
    `<img src="img/avatars/${a}.png" alt="${AVATAR_LABEL[a]}"></button>`).join("");
  const custom = selected && selected.startsWith("data:");
  return `<div class="av-grid">${tiles}
    <label class="av-pick av-upload${custom ? " sel" : ""}" title="Upload your own picture">
      <input type="file" accept="image/*" class="hidden" data-av-upload>
      ${custom ? `<img src="${selected}" alt="Your upload">` : "<span>📷<small>UPLOAD</small></span>"}
    </label></div>`;
}

function wireAvatarPicker(root, choice, onChange, onError) {
  root.querySelectorAll("[data-av]").forEach((b) =>
    b.addEventListener("click", () => { sfx.click(); choice.value = b.dataset.av; onChange(); }));
  const up = root.querySelector("[data-av-upload]");
  up.addEventListener("change", async () => {
    if (!up.files[0]) return;
    try {
      choice.value = await processAvatarFile(up.files[0]);
    } catch (e) { up.value = ""; if (onError) onError(e.message); return; }
    up.value = "";
    onChange();
  });
}

function wirePwdEyes(root = document) {
  root.querySelectorAll(".pwd-eye").forEach((b) => {
    if (b._wired) return; b._wired = true;
    b.addEventListener("click", () => {
      const input = document.getElementById(b.dataset.for);
      if (!input) return;
      const show = input.type === "password";
      input.type = show ? "text" : "password";
      b.closest(".pwd-wrap").classList.toggle("showing", show);
      b.setAttribute("aria-label", show ? "Hide password" : "Show password");
      b.setAttribute("title", show ? "Hide password" : "Show password");
    });
  });
}

function openOnboarding() {
  if ($("onboard") || !S.user) return; // already open / logged out
  const tn = (S.data && (S.data.trader_name || S.data.username)) || S.user;
  const choice = { value: "bull" };
  document.body.insertAdjacentHTML("beforeend", `
<div id="onboard" class="overlay">
  <div class="modal onboard-card">
    <h1>Choose your legend ⚔️</h1>
    <p class="muted" id="ob-sub">Welcome, hero. Pick a username and avatar.</p>
    <label class="fld">Username
      <input id="ob-name" type="text" maxlength="16" placeholder="e.g. candleking" autocomplete="off">
    </label>
    <p id="ob-name-msg" class="small"></p>
    <label class="fld">Avatar</label>
    <div id="ob-avs"></div>
    <p id="ob-err" class="err"></p>
    <button id="ob-go" class="btn primary big">Begin the Quest ⚔️</button>
  </div>
</div>`);
  $("ob-sub").textContent = `Welcome, ${tn}. Pick a username and avatar.`;
  const render = () => {
    const box = $("ob-avs");
    box.innerHTML = avatarPickerHTML(choice.value);
    wireAvatarPicker(box, choice, render, (m) => { $("ob-err").textContent = m; });
  };
  render();
  let timer = null;
  $("ob-name").addEventListener("input", () => {
    clearTimeout(timer);
    const v = $("ob-name").value.trim();
    $("ob-name-msg").textContent = "";
    if (v.length < 2) return;
    timer = setTimeout(async () => {
      try {
        const r = await api("/api/profile/check-username?username=" + encodeURIComponent(v));
        $("ob-name-msg").textContent = r.available ? "✔ Available" : ("✖ " + (r.reason || "Taken"));
        $("ob-name-msg").className = "small " + (r.available ? "up" : "down");
      } catch (_) { /* offline — server validates on save */ }
    }, 350);
  });
  $("ob-go").addEventListener("click", async () => {
    const v = $("ob-name").value.trim();
    if (v.length < 2) { $("ob-err").textContent = "Pick a username first."; return; }
    try {
      const r = await post("/api/profile/onboarding", { username: v, avatar: choice.value });
      S.user = r.username;
      localStorage.setItem("pf_user", S.user);
      localStorage.removeItem("pf_onboard");
      $("onboard").remove();
      window.location.reload();
    } catch (e) { $("ob-err").textContent = e.message; }
  });
  setTimeout(() => { const i = $("ob-name"); if (i) i.focus(); }, 60);
}

/* ==========================================================================
   Password policy checklist (mirrors server-side password_issues)
   ========================================================================== */
function passwordIssues(pw) {
  const miss = [];
  if (pw.length < 8 || pw.length > 72) miss.push("8–72 characters");
  if (!/[a-z]/.test(pw)) miss.push("a lowercase letter (a–z)");
  if (!/[A-Z]/.test(pw)) miss.push("an UPPERCASE letter (A–Z)");
  if (!/[0-9]/.test(pw)) miss.push("a number (0–9)");
  if (!/[^A-Za-z0-9]/.test(pw)) miss.push("a special character (!@#…)");
  return miss;
}

function passwordRulesHTML() {
  return `<ul class="pw-rules"><li data-rule="len">8+ characters</li>` +
    `<li data-rule="lower">lowercase (a–z)</li><li data-rule="upper">UPPERCASE (A–Z)</li>` +
    `<li data-rule="num">number (0–9)</li><li data-rule="sym">special (!@#…)</li></ul>`;
}

function wirePasswordChecklist(input, box) {
  const update = () => {
    const pw = input.value;
    const ok = { len: pw.length >= 8 && pw.length <= 72, lower: /[a-z]/.test(pw),
                 upper: /[A-Z]/.test(pw), num: /[0-9]/.test(pw), sym: /[^A-Za-z0-9]/.test(pw) };
    box.querySelectorAll("[data-rule]").forEach((li) =>
      li.classList.toggle("ok", !!ok[li.dataset.rule]));
  };
  input.addEventListener("input", update);
  update();
}

/* ==========================================================================
   Nav dropdown menus + light/dark theme
   ========================================================================== */
function closeNavMenus() {
  document.querySelectorAll(".nav-drop.open").forEach((d) => {
    d.classList.remove("open");
    d.querySelector(".nav-menu").classList.add("hidden");
    d.querySelector(".nav-caret").setAttribute("aria-expanded", "false");
  });
}

function applyTheme(t) {
  document.body.classList.toggle("light", t === "light");
  try { localStorage.setItem("pf_theme", t); } catch (_) {}
  const b = $("theme-btn");
  if (b) {
    b.innerHTML = icon(t === "light" ? "sun" : "moon");
    b.title = t === "light" ? "Switch to dark mode" : "Switch to light mode";
  }
}

// Apply saved theme immediately (script runs before first paint) to avoid a flash.
try { if (localStorage.getItem("pf_theme") === "light") document.body.classList.add("light"); } catch (_) {}

/* ==========================================================================
   SVG icon system (professional UI chrome — game content keeps its emoji)
   ========================================================================== */
const ICONS = {
  home: '<path d="M3 11l9-8 9 8"/><path d="M5 9.5V21h14V9.5"/>',
  grid: '<rect x="3" y="3" width="7" height="7" rx="1"/><rect x="14" y="3" width="7" height="7" rx="1"/><rect x="3" y="14" width="7" height="7" rx="1"/><rect x="14" y="14" width="7" height="7" rx="1"/>',
  user: '<circle cx="12" cy="8" r="4"/><path d="M4 21c1.5-4 5-6 8-6s6.5 2 8 6"/>',
  book: '<path d="M12 6c-2-1.5-5-2-8-2v14c3 0 6 .5 8 2 2-1.5 5-2 8-2V4c-3 0-6 .5-8 2z"/><path d="M12 6v14"/>',
  scroll: '<rect x="5" y="4" width="14" height="17" rx="2"/><path d="M9 4a2 2 0 012-2h2a2 2 0 012 2"/><path d="M9 13l2 2 4-5"/>',
  orb: '<circle cx="12" cy="12" r="7"/><path d="M12 2v3M12 19v3M2 12h3M19 12h3"/><path d="M9 12a3 3 0 013-3"/>',
  chart: '<path d="M3 3v18h18"/><path d="M7 15l4-5 3 3 5-7"/><path d="M15 6h4v4"/>',
  calendar: '<rect x="3" y="5" width="18" height="16" rx="2"/><path d="M8 3v4M16 3v4M3 10h18"/>',
  receipt: '<path d="M5 3h14v18l-2.3-1.5-2.3 1.5-2.4-1.5-2.4 1.5L7.3 19.5 5 21V3z"/><path d="M9 8h6M9 12h6"/>',
  trophy: '<path d="M8 21h8M12 17v4M7 4h10v5a5 5 0 01-10 0V4z"/><path d="M7 6H4a2 2 0 002 4h1M17 6h3a2 2 0 01-2 4h-1"/>',
  medal: '<circle cx="12" cy="15" r="5"/><path d="M9 10L7 3h3l2 4 2-4h3l-2 7"/>',
  shield: '<path d="M12 3l7 3v5c0 5-3.5 8-7 9-3.5-1-7-4-7-9V6l7-3z"/>',
  key: '<circle cx="8" cy="15" r="4"/><path d="M11 12l9-9M17 4l3 3M14 7l3 3"/>',
  pencil: '<path d="M16.5 3.5a2.1 2.1 0 013 3L7 19l-4 1 1-4L16.5 3.5z"/>',
  activity: '<path d="M22 12h-4l-3 9L9 3l-3 9H2"/>',
  users: '<circle cx="9" cy="8" r="3.5"/><path d="M2.5 20c1-3.5 3.5-5 6.5-5s5.5 1.5 6.5 5"/><circle cx="17" cy="9" r="2.5"/><path d="M16 15c2.5.3 4.5 1.7 5.5 5"/>',
  map: '<path d="M9 4L3 6v14l6-2 6 2 6-2V4l-6 2-6-2z"/><path d="M9 4v14M15 6v14"/>',
  layers: '<path d="M12 2L2 7l10 5 10-5-10-5z"/><path d="M2 17l10 5 10-5"/><path d="M2 12l10 5 10-5"/>',
  star: '<path d="M12 2l3.1 6.3 6.9 1-5 4.9 1.2 6.8L12 17.8 5.8 21l1.2-6.8-5-4.9 6.9-1L12 2z"/>',
  zap: '<path d="M13 2L3 14h9l-1 8 10-12h-9l1-8z"/>',
  moon: '<path d="M21 12.8A9 9 0 1111.2 3a7 7 0 009.8 9.8z"/>',
  sun: '<circle cx="12" cy="12" r="4"/><path d="M12 2v2M12 20v2M4.9 4.9l1.4 1.4M17.7 17.7l1.4 1.4M2 12h2M20 12h2M4.9 19.1l1.4-1.4M17.7 6.3l1.4-1.4"/>',
  info: '<circle cx="12" cy="12" r="9"/><path d="M12 8h.01M12 11v5"/>',
  folder: '<path d="M22 19a2 2 0 01-2 2H4a2 2 0 01-2-2V5a2 2 0 012-2h5l2 3h9a2 2 0 012 2v11z"/>',
  bars: '<path d="M18 20V10M12 20V4M6 20v-6"/>',
  monitor: '<rect x="2" y="4" width="20" height="13" rx="2"/><path d="M8 21h8M12 17v4"/>',
};

function icon(n, cls = "") {
  return `<svg class="ic ${cls}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${ICONS[n] || ""}</svg>`;
}

/* Tester feedback: bug reports go to the PipFable inbox. Swap this one line
   for a form/URL later — the link target auto-adjusts (new tab for http). */
const FEEDBACK_URL = "mailto:pipfable.bugs@gmail.com?subject=PipFable%20bug%20report&body=What%20went%20wrong%3A%0A%0AWhat%20I%20expected%3A%0A%0APage%20(e.g.%20trade.html)%3A";
const FEEDBACK_TARGET = FEEDBACK_URL.startsWith("http") ? ' target="_blank" rel="noopener"' : "";
