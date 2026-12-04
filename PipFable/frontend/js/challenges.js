/* PipFable — Daily challenges page (challenges.html) */
"use strict";

async function renderChallenges() {
  if (!S.data) return;
  tickResetCountdown();
  let chs = S.data.challenges;
  try { chs = (await api("/api/challenges")).challenges; S.data.challenges = chs; } catch (_) {}
  $("challenge-list").innerHTML = chs.map((c) => `
    <div class="card ch-card ${c.state}">
      <div class="ch-icon">${c.icon}</div>
      <div class="ch-body"><h3>${esc(c.title)}</h3><p class="muted">${esc(c.desc)}</p>
        <span class="ch-state ${c.state === "claimed" ? "up" : c.state === "claimable" ? "" : "muted"}" style="${c.state === "claimable" ? "color:var(--gold2)" : ""}">${
          c.state === "claimed" ? "✓ Claimed" : c.state === "claimable" ? "★ Ready to claim!" : "🔒 Complete the task"}</span></div>
      <div><div class="pill gold">+${c.xp} XP</div>
        <button class="btn ${c.state === "claimable" ? "primary" : "ghost"} sm" style="margin-top:8px" data-claim="${c.id}" ${c.state !== "claimable" ? "disabled" : ""}>${c.state === "claimed" ? "Claimed" : "Claim"}</button></div>
    </div>`).join("");
  document.querySelectorAll("[data-claim]").forEach((b) =>
    b.addEventListener("click", async () => {
      try {
        const r = await post("/api/challenges/claim", {challenge_id: b.dataset.claim});
        sfx.gold(); handleRewards(r);
        S.data.challenges = r.challenges;
        await refreshCommon(); renderChallenges();
      } catch (e) { toast("⚠️ " + esc(e.message), "red"); }
    }));
}

window.initPage = function () { renderChallenges(); };
window.pageRefresh = function () { renderChallenges(); };
