/* PipFable — Predict-the-candle page (predict.html).
   REAL historical candles, hidden outcome, server-side verdict. */
"use strict";

async function mgStart() {
  const M = S.mg;
  M.locked = true; M.candles = []; M.roundId = null;
  $("mg-round").textContent = M.round;
  $("mg-result").classList.add("hidden");
  $("mg-next").classList.add("hidden");
  $("mg-up").disabled = $("mg-down").disabled = true;
  $("mg-window").textContent = "Consulting the market spirits…";
  drawMessage($("mg-chart"), "Loading real market history…", "Binance · Kraken · Yahoo Finance");
  try {
    const r = await api("/api/prophecy/new?symbol=" + encodeURIComponent(M.symbol));
    M.candles = r.candles; M.roundId = r.round_id; M.meta = r; M.locked = false;
    const dec = S.symbols.find((s) => s.symbol === r.symbol)?.decimals ?? 2;
    M.decimals = dec;
    const d0 = new Date(r.window_start * 1000).toLocaleString();
    const d1 = new Date(r.window_end * 1000).toLocaleString();
    $("mg-window").innerHTML = `📜 Real <b>${esc(r.symbol)}</b> ${esc(r.interval)} history · ${esc(r.source)}<br><span class="muted small">${esc(d0)} → ${esc(d1)}</span>`;
    $("mg-up").disabled = $("mg-down").disabled = false;
    drawCandles($("mg-chart"), M.candles, {decimals: dec});
  } catch (e) {
    $("mg-window").textContent = "Market history unreachable.";
    drawMessage($("mg-chart"), "⚠️ Market history unreachable", "Check connection — then press Next Round");
    $("mg-next").classList.remove("hidden");
  }
}

async function mgGuess(dirUp) {
  const M = S.mg; if (M.locked || !M.roundId) return; M.locked = true;
  $("mg-up").disabled = $("mg-down").disabled = true;
  try {
    const r = await post("/api/prophecy/guess", {round_id: M.roundId, direction: dirUp ? "UP" : "DOWN"});
    M.roundId = null; // one-shot round
    const next = r.candle;
    const up = next.c >= next.o;
    M.candles.push({...next, ghost: true});
    drawCandles($("mg-chart"), M.candles, {decimals: M.decimals ?? 2});
    await new Promise((res) => setTimeout(res, 350));
    M.candles[M.candles.length - 1].ghost = false;
    drawCandles($("mg-chart"), M.candles, {decimals: M.decimals ?? 2});
    r.won ? (M.w++, sfx.win()) : (M.l++, sfx.lose());
    $("mg-score").textContent = `${M.w}W / ${M.l}L`;
    const t = new Date(next.t * 1000).toLocaleString();
    const box = $("mg-result");
    box.className = "mg-result " + (r.won ? "win" : "lose");
    box.innerHTML = r.won
      ? `🎯 CORRECT! The real candle closed <b class="${up ? "up" : "down"}">${up ? "UP 📈" : "DOWN 📉"}</b> · ✨ +${r.xp_earned} XP<br><span class="muted small">${esc(r.symbol)} · ${esc(t)}</span>`
      : `💥 Wrong — the real candle closed <b class="${up ? "up" : "down"}">${up ? "UP 📈" : "DOWN 📉"}</b> · +${r.xp_earned} XP for playing<br><span class="muted small">${esc(r.symbol)} · ${esc(t)}</span>`;
    $("mg-next").classList.remove("hidden");
    handleRewards(r);
    await refreshCommon(); renderPredictMeta();
  } catch (e) { toast("⚠️ " + esc(e.message), "red"); mgStart(); }
}

function renderPredictMeta() {
  const u = S.data; if (!u) return;
  $("mg-wins").textContent = S.mg.w;
  $("mg-total-w").textContent = u.minigame_wins;
  $("mg-total-p").textContent = u.minigame_plays;
  $("mg-winrate").textContent = u.minigame_plays ? Math.round(u.minigame_wins / u.minigame_plays * 100) + "%" : "—";
}

$("mg-up").addEventListener("click", () => mgGuess(true));
$("mg-down").addEventListener("click", () => mgGuess(false));
$("mg-next").addEventListener("click", () => { S.mg.round++; sfx.click(); mgStart(); });
document.querySelectorAll("[data-mgsym]").forEach((b) =>
  b.addEventListener("click", () => {
    S.mg.symbol = b.dataset.mgsym; S.mg.round = 1;
    document.querySelectorAll("[data-mgsym]").forEach((x) => x.classList.toggle("active", x === b));
    sfx.click(); mgStart();
  }));

window.initPage = function () { renderPredictMeta(); mgStart(); };
