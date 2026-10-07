/* PipFable — Trade journal page (journal.html) */
"use strict";

async function renderJournal() {
  if (!S.data) return;
  try {
    const r = await api("/api/journal?limit=100");
    const ts = r.trades;
    const wins = ts.filter((t) => t.pnl > 0), tot = ts.reduce((a, t) => a + (t.pnl || 0), 0);
    $("journal-stats").innerHTML = [
      [ts.length, "Closed trades"], [wins.length, "Winners"],
      [ts.length ? Math.round(wins.length / ts.length * 100) + "%" : "—", "Win rate"],
      [signed(tot), "Net P&L"], [`${S.data.streak} 🔥 (best ${S.data.best_streak})`, "Streak"],
    ].map(([b, s]) => `<div><b>${b}</b><span>${s}</span></div>`).join("");
    $("journal-body").innerHTML = ts.length ? ts.map((t) => `
      <tr><td>#${t.id}</td><td>${esc(t.symbol)}</td>
      <td><b class="${t.side === "LONG" ? "up" : "down"}">${t.side}</b></td>
      <td>${fmt$(t.size, 0)}</td><td>${fmtPx(t.entry_price, 4)}</td><td>${fmtPx(t.exit_price, 4)}</td>
      <td><b class="${t.pnl >= 0 ? "up" : "down"}">${signed(t.pnl)}</b></td>
      <td class="muted">${timeAgo(t.closed_at)}</td></tr>`).join("")
      : `<tr><td colspan="8" class="muted">No closed trades yet — your saga awaits in the <a href="trade.html">terminal</a>.</td></tr>`;
  } catch (e) { toast("⚠️ " + esc(e.message), "red"); }
}

window.initPage = function () { renderJournal(); };
window.pageRefresh = function () { renderJournal(); };
