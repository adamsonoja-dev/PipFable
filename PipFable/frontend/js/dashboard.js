/* PipFable — Dashboard page (index.html) */
"use strict";

function renderDashboard() {
  const u = S.data; if (!u) return;
  $("dash-greet").textContent = `Welcome back, ${u.username} ⚔️`;
  $("dash-level").textContent = `Level ${u.level.level}`;
  $("dash-tier").textContent = `${u.tier.icon} ${u.tier.name}`;
  $("dash-tier").style.color = u.tier.color;
  $("dash-xpfill").style.width = (u.level.progress * 100).toFixed(1) + "%";
  $("dash-xptext").textContent = `${u.xp} XP total · ${u.level.xp_to_next} to Lv ${u.level.level + 1}`;
  $("stat-balance").textContent = fmt$(u.balance, 0);
  $("stat-streak").textContent = `${u.streak} 🔥`;
  const pnl = $("stat-pnl");
  pnl.textContent = signed(u.total_pnl, 0);
  pnl.className = u.total_pnl >= 0 ? "up" : "down";
  $("stat-xptoday").textContent = u.xp_today;
  renderHeroPath(u);

  $("dash-challenges").innerHTML = u.challenges.map((c) => `
    <div class="rowline"><span>${c.icon} ${esc(c.title)}</span>
    <span class="pill ${c.state === "claimed" ? "green" : c.state === "claimable" ? "gold" : ""}">${
      c.state === "claimed" ? "✓ claimed" : c.state === "claimable" ? `claim +${c.xp}` : `+${c.xp} XP`}</span></div>`).join("");

  renderDashMarkets();
  api("/api/leaderboard").then((r) => {
    S.leaders = r.leaderboard;
    $("dash-leaders").innerHTML = r.leaderboard.slice(0, 5).map((t, i) =>
      `<div class="rowline"><span>${["🥇","🥈","🥉","4.","5."][i]} ${esc(t.username)} ${t.username === S.user ? "(you)" : ""}</span><b style="color:var(--gold2)">${t.xp} XP</b></div>`).join("")
      || `<div class="muted">No legends yet — <a href="leaderboard.html">climb the ranks</a> and be the first.</div>`;
  }).catch(() => {});
  api("/api/lessons").then((r) => {
    S.lessons = r.lessons;
    const done = new Set(u.lessons_done);
    const next = r.lessons.filter((l) => !done.has(l.id)).slice(0, 3);
    $("dash-lessons").innerHTML = (next.length ? next : r.lessons.slice(0, 3)).map((l) => `
      <div class="rowline"><span>📖 ${esc(l.title)}</span>
      <span class="pill ${done.has(l.id) ? "green" : "gold"}">${done.has(l.id) ? "✓ done" : `+${l.xp} XP`}</span></div>`).join("");
  }).catch(() => {});
  const trades = [...u.open_trades.map((t) => ({...t, open: true})), ...u.recent_closed.slice(0, 4)];
  $("dash-trades").innerHTML = trades.length ? trades.slice(0, 5).map((t) => {
    const v = t.open ? t.unrealized : t.pnl;
    return `<div class="rowline"><span><b class="${t.side === "LONG" ? "up" : "down"}">${t.side}</b> ${esc(t.symbol)} <span class="muted">${fmt$(t.size, 0)}</span></span>
      <span class="${v >= 0 ? "up" : "down"}"><b>${signed(v)}</b> ${t.open ? '<span class="pill">open</span>' : ""}</span></div>`;
  }).join("") : `<div class="muted">No trades yet — <a href="trade.html">open your first position</a> in the terminal.</div>`;
}

function renderDashMarkets() {
  if (!S.data) return;
  const syms = Object.entries(S.prices);
  $("dash-markets").innerHTML = syms.length ? syms.map(([s, p]) => {
    const up = p.change_pct >= 0;
    return `<div class="rowline" title="${esc(p.source || "")} · updated ${ageStr(p.age)}"><span><span class="dot" style="background:${up ? "var(--green)" : "var(--red)"}"></span>${esc(s)}${p.stale ? ' <span class="pill">delayed</span>' : ""}</span>
      <span><b>${fmtPx(p.price, p.decimals)}</b> <span class="${up ? "up" : "down"}">${p.change_pct.toFixed(2)}%</span></span></div>`;
  }).join("") : `<div class="muted">Market feed unreachable — retrying…</div>`;
}

window.initPage = function () { renderDashboard(); };
window.pageTick = function () { renderDashMarkets(); };
window.pageRefresh = function () { renderDashboard(); };

/* New-hero path: derived from live state, no storage needed. */
function renderHeroPath(u) {
  const steps = [
    { done: (u.lessons_done || []).length > 0, label: "Complete your first Academy lesson", href: "learn.html" },
    { done: Object.keys(u.quiz_best || {}).length > 0, label: "Pass a trial quiz", href: "quizzes.html" },
    { done: (u.open_trades || []).length + (u.recent_closed || []).length > 0, label: "Open your first trade", href: "trade.html" },
    { done: (u.challenges || []).some((c) => c.state === "claimed"), label: "Claim a daily challenge", href: "challenges.html" },
  ];
  const n = steps.filter((s) => s.done).length;
  $("hero-path").innerHTML = steps.map((s) =>
    `<div class="rowline"><span>${s.done ? '<b class="up">✓</b>' : '<b class="muted">○</b>'} ${esc(s.label)}</span>` +
    (s.done ? '<span class="pill green">done</span>' : `<a class="btn ghost sm" href="${s.href}">Go →</a>`) + `</div>`).join("") +
    (n === steps.length
      ? `<p class="up"><b>Path complete — the realm is yours. ⚔️</b></p>`
      : `<p class="muted small">${n}/${steps.length} complete — finish the path to find your footing.</p>`);
}
