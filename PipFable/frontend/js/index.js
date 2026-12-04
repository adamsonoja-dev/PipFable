/* PipFable — Landing page (index.html). Fully public, no login required. */
"use strict";

function renderCTA() {
  const el = $("land-cta");
  if (S.user) {
    el.innerHTML = `<a class="btn primary big" style="max-width:320px" href="dashboard.html">Enter Dashboard, ${esc(S.user)}</a>`;
  } else {
    el.innerHTML = `<a class="btn primary big" style="max-width:220px" href="login.html?mode=signup">Sign Up Free</a>
      <a class="btn ghost big" style="max-width:220px" href="login.html">Login</a>`;
  }
}

async function loadMarkets() {
  try {
    const px = await api("/api/prices");
    $("land-markets").innerHTML = Object.entries(px.prices).map(([s, p]) => {
      const up = p.change_pct >= 0;
      return `<div class="land-mkt"><span class="muted small">${esc(s)}</span><b>${fmtPx(p.price, p.decimals)}</b>
        <span class="${up ? "up" : "down"}">${up ? "▲" : "▼"} ${p.change_pct.toFixed(2)}%</span></div>`;
    }).join("");
  } catch (_) {
    $("land-markets").innerHTML = `<div class="muted">Markets waking up…</div>`;
  }
}

async function loadRealm() {
  try {
    const r = await api("/api/leaderboard");
    const medals = ["🥇", "🥈", "🥉"];
    $("land-stats").innerHTML = [
      [r.total_traders, "Heroes questing"], ["5", "Live markets"], ["15", "Badges to forge"],
    ].map(([b, s]) => `<div><b>${b}</b><span>${s}</span></div>`).join("");
    $("land-top").innerHTML = r.leaderboard.slice(0, 3).map((t, i) =>
      `<div class="rowline"><span>${medals[i]} <b>${esc(t.username)}</b> <span class="muted">Lv ${t.level}</span></span><b style="color:var(--gold2)">${t.xp.toLocaleString()} XP</b></div>`).join("")
      || `<div class="muted">No legends yet — <a href="login.html?mode=signup">yours could be the first name here</a>.</div>`;
  } catch (_) {
    $("land-stats").innerHTML = `<div class="muted">Realm stats waking up…</div>`;
  }
}

window.initPage = function () { renderCTA(); loadMarkets(); loadRealm(); };
window.pageTick = function () { loadMarkets(); };
