/* PipFable — Achievements page (achievements.html) */
"use strict";

async function renderAchievements() {
  if (!S.data) return;
  if (!S.achDefs.length) S.achDefs = (await api("/api/achievements")).achievements;
  const mine = new Set(S.data.achievements);
  $("ach-progress").innerHTML = `You have unlocked <b>${mine.size} / ${S.achDefs.length}</b> badges.`;
  $("ach-grid").innerHTML = S.achDefs.map((a) => `
    <div class="ach ${mine.has(a.id) ? "unlocked" : "locked"}">
      <div class="aicon">${mine.has(a.id) ? a.icon : "🔒"}</div>
      <b>${esc(a.title)}</b><p>${esc(a.desc)}</p>
      <span class="pill ${mine.has(a.id) ? "gold" : ""}">${mine.has(a.id) ? "✓ Unlocked" : `+${a.xp} XP`}</span>
    </div>`).join("");
}

window.initPage = function () { renderAchievements(); };
window.pageRefresh = function () { renderAchievements(); };
