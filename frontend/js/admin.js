/* ==========================================================================
   PipFable — Admin console page (admin.html, loads after js/common.js)
   Uses globals from common.js: $, esc, fmt$, fmtPx, signed, timeAgo, toast,
   sfx, post, S (state), updateAdminNav.
   ========================================================================== */
"use strict";

S.admin = {token: sessionStorage.getItem("pf_admin") || "", tab: "overview",
           usersQ: "", tradesFilter: "all"};

async function apiAdmin(path, opts = {}) {
  const res = await fetch(path, {headers: {"Content-Type": "application/json", "X-Admin-Token": S.admin.token}, ...opts});
  const data = await res.json().catch(() => ({ok: false, error: "Bad server response"}));
  if (res.status === 401 || (!data.ok && /authentication/i.test(data.error || ""))) {
    S.admin.token = ""; sessionStorage.removeItem("pf_admin"); updateAdminNav();
    renderAdmin();
    throw new Error("Admin session expired — please log in again.");
  }
  if (!data.ok) throw new Error(data.error || "Request failed");
  return data;
}
const postAdmin = (path, body) => apiAdmin(path, {method: "POST", body: JSON.stringify(body || {})});

/* ---------------- shell ---------------- */
const ADMIN_TABS = [
  ["overview", "bars", "Overview"], ["users", "users", "Users"], ["trades", "chart", "Trades"],
  ["quizzes", "scroll", "Quizzes"], ["activity", "zap", "Activity"], ["system", "monitor", "System"],
];

function renderAdmin() {
  const root = $("admin-root");
  if (!S.admin.token) {
    root.innerHTML = `
      <div class="card admin-login">
        <div style="font-size:3em">${icon("key")}</div>
        <h3>Owner Login</h3>
        <p class="muted">Enter the admin password to manage the realm.<br>
        <span class="small">Default: <code>questmaster</code> · change via <code>PIPFABLE_ADMIN</code> env var (see README).</span></p>
        <input id="admin-pass" type="password" placeholder="Admin password" autocomplete="off" style="max-width:320px;margin:10px auto">
        <button id="admin-go" class="btn primary">Unlock Console</button>
        <p id="admin-err" class="err"></p>
      </div>`;
    const go = async () => {
      try {
        const r = await post("/api/admin/login", {password: $("admin-pass").value});
        S.admin.token = r.token;
        sessionStorage.setItem("pf_admin", r.token);
        sfx.gold(); toast("🛠️ Welcome back, Quest Master.", "gold"); updateAdminNav();
        renderAdmin();
      } catch (e) { $("admin-err").textContent = e.message; }
    };
    $("admin-go").addEventListener("click", go);
    $("admin-pass").addEventListener("keydown", (e) => { if (e.key === "Enter") go(); });
    $("admin-pass").focus();
    return;
  }
  root.innerHTML = `
    <div class="admin-bar">
      <div class="tabs">${ADMIN_TABS.map(([id, ic, label]) =>
        `<button data-atab="${id}" class="${S.admin.tab === id ? "active" : ""}">${icon(ic)}<span>${label}</span></button>`).join("")}</div>
      <button id="admin-out" class="btn ghost sm">Log out</button>
    </div>
    <div id="admin-body"><div class="card muted">Loading…</div></div>`;
  root.querySelectorAll("[data-atab]").forEach((b) =>
    b.addEventListener("click", () => { S.admin.tab = b.dataset.atab; sfx.click(); renderAdmin(); }));
  $("admin-out").addEventListener("click", async () => {
    try { await postAdmin("/api/admin/logout"); } catch (_) {}
    S.admin.token = ""; sessionStorage.removeItem("pf_admin"); updateAdminNav();
    renderAdmin();
  });
  ({overview: tabOverview, users: tabUsers, trades: tabTrades,
    quizzes: tabQuizzes, activity: tabActivity, system: tabSystem})[S.admin.tab]();
}

const adminBody = (html) => { $("admin-body").innerHTML = html; };
const statCards = (pairs) =>
  `<div class="admin-stats">${pairs.map(([b, s, cls]) => `<div><b class="${cls || ""}">${b}</b><span>${s}</span></div>`).join("")}</div>`;

/* ---------------- overview ---------------- */
async function tabOverview() {
  try {
    const r = await apiAdmin("/api/admin/overview");
    const s = r.stats;
    adminBody(statCards([
      [s.users, "Registered traders"], [s.total_xp.toLocaleString(), "Total XP"],
      [s.active_today, "Active today"], [s.new_today, "Signups today"],
      [s.trades, "All-time trades"], [s.open_trades, "Open now"],
      [fmt$(s.volume, 0), "Volume traded"], [signed(s.net_pnl), "Net P&L", s.net_pnl >= 0 ? "up" : "down"],
      [s.quiz_attempts, "Quiz attempts"], [`${s.prophecies} (${s.prophecies ? Math.round(s.prophecy_wins / s.prophecies * 100) : 0}% won)`, "Prophecies"],
      [s.lessons_done, "Lessons done"], [s.achievements, "Badges earned"],
    ]) + `
    <div class="card" style="margin-top:14px"><h3>🆕 Recent signups</h3>
      <div class="stack">${r.recent_signups.map((u) =>
        `<div class="rowline"><span>🗡️ <b>${esc(u.username)}</b></span><span class="muted">${timeAgo(u.created_at)} · ${u.xp} XP</span></div>`).join("") || `<div class="muted">No traders yet.</div>`}</div>
    </div>`);
  } catch (e) { adminBody(`<div class="card err">⚠️ ${esc(e.message)}</div>`); }
}

/* ---------------- users ---------------- */
async function tabUsers() {
  adminBody(`
    <div class="card">
      <div class="admin-search"><input id="au-q" placeholder="Search traders…" value="${esc(S.admin.usersQ)}">
      <button id="au-go" class="btn primary sm">Search</button></div>
      <div id="au-list" class="muted">Loading…</div>
    </div>`);
  const load = async () => {
    S.admin.usersQ = $("au-q").value.trim();
    try {
      const r = await apiAdmin("/api/admin/users?search=" + encodeURIComponent(S.admin.usersQ) + "&limit=100");
      $("au-list").innerHTML = `
        <p class="muted small">${r.total} trader${r.total === 1 ? "" : "s"} found</p>
        <div class="table-wrap"><table><thead><tr><th>Trader</th><th>Email</th><th>Lv</th><th>Tier</th><th>XP</th><th>Balance</th><th>Streak</th><th>W/L</th><th>P&amp;L</th><th></th></tr></thead>
        <tbody>${r.users.map((u) => `<tr>
          <td><b>${esc(u.username)}</b>${u.trader_name ? `<br><span class="muted small">${esc(u.trader_name)}</span>` : ""}</td><td class="muted small">${esc(u.email || "—")}</td><td>${u.level}</td><td>${esc(u.tier)}</td>
          <td style="color:var(--gold2)"><b>${u.xp.toLocaleString()}</b></td>
          <td>${fmt$(u.balance, 0)}</td><td>🔥 ${u.streak} <span class="muted">(best ${u.best_streak})</span></td>
          <td>${u.wins}/${u.losses}</td>
          <td><b class="${u.total_pnl >= 0 ? "up" : "down"}">${signed(u.total_pnl)}</b></td>
          <td><button class="btn ghost sm" data-view="${esc(u.username)}">Manage</button></td></tr>`).join("")
          || `<tr><td colspan="10" class="muted">No traders match that search.</td></tr>`}</tbody></table></div>`;
      document.querySelectorAll("[data-view]").forEach((b) =>
        b.addEventListener("click", () => openUserModal(b.dataset.view)));
    } catch (e) { $("au-list").innerHTML = `<p class="err">⚠️ ${esc(e.message)}</p>`; }
  };
  $("au-go").addEventListener("click", load);
  $("au-q").addEventListener("keydown", (e) => { if (e.key === "Enter") load(); });
  load();
}

async function openUserModal(username) {
  let r;
  try {
    r = await apiAdmin("/api/admin/user?username=" + encodeURIComponent(username));
  } catch (e) { toast("⚠️ " + esc(e.message), "red"); return; }
  const p = r.profile;
  const old = $("admin-modal"); if (old) old.remove();
  const ov = document.createElement("div");
  ov.className = "overlay"; ov.id = "admin-modal";
  ov.innerHTML = `
    <div class="modal admin-modal">
      <h2>🗡️ ${esc(p.username)} <span class="tier-pill">${p.tier.icon} ${esc(p.tier.name)}</span></h2>
      <p class="muted">Lv ${p.level.level} · <b style="color:var(--gold2)">${p.xp} XP</b> · 💰 ${fmt$(p.balance)} · 🔥 ${p.streak} (best ${p.best_streak}) · W${p.wins}/L${p.losses} · P&L ${signed(p.total_pnl)} · 🔮 ${p.minigame_wins}/${p.minigame_plays}</p>
      <p class="muted small">Joined ${timeAgo(p.created_at)} · Badges: ${r.achievements.length} · Lessons: ${r.lessons.length}/6 · Quizzes best: ${["liquidity", "bos", "orderblock"].map((q) => `${q.slice(0, 3)}:${r.quiz_best[q] ?? "–"}`).join(" ")}</p>
      <div class="admin-ops">
        <div><label>Adjust XP (±)</label><div class="row"><input id="am-xp" type="number" value="100"><button id="am-xpgo" class="btn primary sm">Apply</button></div></div>
        <div><label>Set balance ($)</label><div class="row"><input id="am-bal" type="number" value="${Math.round(p.balance)}"><button id="am-balgo" class="btn primary sm">Apply</button></div></div>
      </div>
      <div class="admin-ops">
        <div><label>Set new password (rescue locked-out heroes)</label><div class="row"><input id="am-pw" type="password" placeholder="8+ chars, mixed case, number, symbol" autocomplete="new-password" style="width:220px"><button id="am-pwgo" class="btn primary sm">Set</button></div></div>
      </div>
      <div class="admin-ops">
        <button id="am-reset" class="btn ghost sm">Reset progress</button>
        <button id="am-del" class="btn short sm">Delete trader</button>
        <button id="am-close" class="btn ghost sm">Close</button>
      </div>
      <h3>Recent trades</h3>
      <div class="table-wrap"><table><thead><tr><th>#</th><th>Side</th><th>Symbol</th><th>Size</th><th>P&amp;L</th><th>Status</th></tr></thead>
      <tbody>${r.trades.slice(0, 8).map((t) => `<tr><td>#${t.id}</td><td><b class="${t.side === "LONG" ? "up" : "down"}">${t.side}</b></td><td>${esc(t.symbol)}</td><td>${fmt$(t.size, 0)}</td><td><b class="${(t.pnl || 0) >= 0 ? "up" : "down"}">${t.status === "OPEN" ? "—" : signed(t.pnl)}</b></td><td>${t.status}</td></tr>`).join("") || `<tr><td colspan="6" class="muted">No trades yet — they'll appear here once this hero starts trading.</td></tr>`}</tbody></table></div>
    </div>`;
  document.body.appendChild(ov);
  const close = () => ov.remove();
  ov.addEventListener("click", (e) => { if (e.target === ov) close(); });
  $("am-close").addEventListener("click", close);
  $("am-pwgo").addEventListener("click", async () => {
    try {
      await postAdmin("/api/admin/user/password", {username, new_password: $("am-pw").value});
      toast(`Password reset for <b>${esc(username)}</b> — tell them the new one in person.`, "gold");
      $("am-pw").value = "";
    } catch (e) { toast("⚠️ " + esc(e.message), "red"); }
  });
  $("am-xpgo").addEventListener("click", async () => {
    try {
      const x = await postAdmin("/api/admin/user/xp", {username, amount: parseInt($("am-xp").value)});
      toast(`✨ ${esc(username)} → <b>${x.xp} XP</b> (Lv ${x.level})`, "gold");
      if (x.achievements.length) toast(`🎖️ Auto-unlocked: ${x.achievements.map((a) => esc(a.title)).join(", ")}`, "gold");
      close(); tabUsers();
    } catch (e) { toast("⚠️ " + esc(e.message), "red"); }
  });
  $("am-balgo").addEventListener("click", async () => {
    try {
      const b = await postAdmin("/api/admin/user/balance", {username, balance: parseFloat($("am-bal").value)});
      toast(`💰 ${esc(username)} balance → <b>${fmt$(b.balance)}</b>`, "green");
      close(); tabUsers();
    } catch (e) { toast("⚠️ " + esc(e.message), "red"); }
  });
  $("am-reset").addEventListener("click", async () => {
    if (!confirm(`Reset ALL progress for ${username}? (Trades, XP, badges wiped. Cannot undo.)`)) return;
    try { await postAdmin("/api/admin/user/reset", {username}); toast(`♻️ ${esc(username)} reset to a fresh hero.`, "gold"); close(); tabUsers(); }
    catch (e) { toast("⚠️ " + esc(e.message), "red"); }
  });
  $("am-del").addEventListener("click", async () => {
    if (!confirm(`DELETE ${username} and every trace of them? Cannot undo!`)) return;
    try { await postAdmin("/api/admin/user/delete", {username}); toast(`🗑️ ${esc(username)} has been banished.`, "red"); close(); tabUsers(); }
    catch (e) { toast("⚠️ " + esc(e.message), "red"); }
  });
}

/* ---------------- trades ---------------- */
async function tabTrades() {
  adminBody(`
    <div class="card">
      <div class="tabs" style="margin-bottom:12px">
        ${["all", "open", "closed"].map((f) => `<button data-tf="${f}" class="${S.admin.tradesFilter === f ? "active" : ""}">${f[0].toUpperCase() + f.slice(1)}</button>`).join("")}
      </div>
      <div id="at-list" class="muted">Loading…</div>
    </div>`);
  document.querySelectorAll("[data-tf]").forEach((b) =>
    b.addEventListener("click", () => { S.admin.tradesFilter = b.dataset.tf; tabTrades(); }));
  try {
    const r = await apiAdmin(`/api/admin/trades?status=${S.admin.tradesFilter}&limit=100`);
    $("at-list").innerHTML = `
      <div class="table-wrap"><table><thead><tr><th>#</th><th>Trader</th><th>Side</th><th>Symbol</th><th>Size</th><th>Entry</th><th>Exit</th><th>P&amp;L</th><th>Status</th><th>When</th></tr></thead>
      <tbody>${r.trades.map((t) => `<tr><td>#${t.id}</td><td><b>${esc(t.username)}</b></td>
        <td><b class="${t.side === "LONG" ? "up" : "down"}">${t.side}</b></td><td>${esc(t.symbol)}</td><td>${fmt$(t.size, 0)}</td>
        <td>${fmtPx(t.entry_price, 4)}</td><td>${t.exit_price ? fmtPx(t.exit_price, 4) : "—"}</td>
        <td>${t.status === "OPEN" ? '<span class="pill">open</span>' : `<b class="${t.pnl >= 0 ? "up" : "down"}">${signed(t.pnl)}</b>`}</td>
        <td>${t.status}</td><td class="muted">${timeAgo(t.closed_at || t.opened_at)}</td></tr>`).join("")
        || `<tr><td colspan="10" class="muted">No trades yet — trades appear here once heroes start trading.</td></tr>`}</tbody></table></div>`;
  } catch (e) { $("at-list").innerHTML = `<p class="err">⚠️ ${esc(e.message)}</p>`; }
}

/* ---------------- quizzes ---------------- */
async function tabQuizzes() {
  try {
    const r = await apiAdmin("/api/admin/quizzes");
    const names = {liquidity: "💧 Liquidity Trials", bos: "🔨 Structure Breaker", orderblock: "🧱 Order Block Hunt"};
    adminBody(`<div class="grid-3">` + ["liquidity", "bos", "orderblock"].map((q) => {
      const d = r.quizzes.find((x) => x.quiz_id === q) || {attempts: 0, takers: 0, avg_score: 0, perfects: 0};
      return `<div class="card quiz-card"><div class="qicon">${(names[q] || "").split(" ")[0]}</div>
        <h3>${esc(names[q] || q)}</h3>
        <div class="hero-stats" style="grid-template-columns:repeat(2,1fr)">
          <div><b>${d.attempts}</b><span>Attempts</span></div><div><b>${d.takers}</b><span>Takers</span></div>
          <div><b>${d.avg_score}/5</b><span>Avg score</span></div><div><b>${d.perfects}</b><span>Perfect 5/5</span></div>
        </div></div>`;
    }).join("") + `</div>`);
  } catch (e) { adminBody(`<div class="card err">⚠️ ${esc(e.message)}</div>`); }
}

/* ---------------- activity ---------------- */
async function tabActivity() {
  try {
    const r = await apiAdmin("/api/admin/activity?limit=60");
    const kindTag = {signup: "NEW HERO", trade_open: "TRADE", trade_close: "CLOSE", quiz: "QUIZ", prophecy: "PROPHET", challenge: "QUEST"};
    adminBody(`<div class="card"><div class="stack">` + (r.activity.map((e) => `
      <div class="rowline"><span>${e.icon} <b>${esc(e.user)}</b> <span class="muted">${esc(e.text)}</span></span>
      <span><span class="pill">${kindTag[e.kind] || e.kind}</span> <span class="muted small">${timeAgo(e.ts)}</span></span></div>`).join("")
      || `<div class="muted">No activity yet — signups, trades and claims will stream in here.</div>`) + `</div></div>`);
  } catch (e) { adminBody(`<div class="card err">⚠️ ${esc(e.message)}</div>`); }
}

/* ---------------- system ---------------- */
async function tabSystem() {
  try {
    const r = await apiAdmin("/api/admin/system");
    const up = r.uptime_sec, h = Math.floor(up / 3600), m = Math.floor(up % 3600 / 60);
    const kb = r.db_bytes > 1048576 ? (r.db_bytes / 1048576).toFixed(2) + " MB" : Math.max(1, Math.round(r.db_bytes / 1024)) + " KB";
    adminBody(statCards([
      [`${h}h ${m}m`, "Server uptime"], [kb, "Database size"],
      [r.counts.users, "Traders"], [r.counts.trades, "Trades"],
      [r.counts.quiz_attempts, "Quiz attempts"], [r.counts.prophecies, "Prophecies"],
    ]) + `
    <div class="card" style="margin-top:14px"><h3>${icon("activity")} Market feeds</h3><div class="stack">
      ${Object.entries(r.feeds).map(([s, f]) => `<div class="rowline"><span><span class="dot" style="background:${f.status === "live" ? "var(--green)" : f.status === "delayed" ? "var(--gold)" : "var(--red)"}"></span><b>${esc(s)}</b> <span class="muted">${esc(f.source || "")}</span></span>
      <span>${f.status === "offline" ? '<span class="pill red">OFFLINE</span>' : `<b>${fmtPx(f.price, 4)}</b> <span class="${f.change_pct >= 0 ? "up" : "down"}">${f.change_pct.toFixed(2)}%</span> <span class="pill ${f.status === "live" ? "green" : "gold"}">${f.status.toUpperCase()} · ${Math.round(f.age)}s</span>`}</span></div>`).join("")}
    </div><p class="muted small">Server time: ${esc(r.server_time)}</p></div>`);
  } catch (e) { adminBody(`<div class="card err">⚠️ ${esc(e.message)}</div>`); }
}

window.initPage = function () { renderAdmin(); };
