/* PipFable — Leaderboard page (leaderboard.html). Real traders only. */
"use strict";

async function renderLeaders() {
  try {
    const r = await api("/api/leaderboard");
    S.leaders = r.leaderboard;
    $("leader-sub").innerHTML = r.total_traders
      ? `<b>${r.total_traders}</b> registered trader${r.total_traders === 1 ? "" : "s"} — every rank earned by a real hero. Climb it. ⚔️`
      : `No legends yet — check back soon.`;
    const medals = ["🥇", "🥈", "🥉"];
    $("leader-list").innerHTML = r.leaderboard.length ? r.leaderboard.map((t) => `
      <div class="leader ${t.username === S.user ? "me" : ""}">
        <div class="rank">${medals[t.rank - 1] || "#" + t.rank}</div>
        <div class="who"><b>${esc(t.username)}</b> ${t.username === S.user ? '<span class="pill gold">YOU</span>' : ""}
          <div class="muted small">Lv ${t.level} · ${esc(t.tier)} · best 🔥 ${t.best_streak}</div></div>
        <div class="xp">${t.xp.toLocaleString()} XP</div>
      </div>`).join("") : `<div class="muted">No ranked traders yet — <a href="learn.html">earn XP</a> and claim the throne.</div>`;
  } catch (e) { toast("⚠️ " + esc(e.message), "red"); }
}

window.initPage = function () { renderLeaders(); };
window.pageRefresh = function () { renderLeaders(); };
