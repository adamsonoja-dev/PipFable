/* PipFable — Paper trading terminal page (trade.html). Live market data. */
"use strict";

async function renderTerminal(tickOnly) {
  const tabs = $("sym-tabs");
  if (!tabs.children.length || !tickOnly) {
    tabs.innerHTML = S.symbols.map((s) =>
      `<button data-sym="${esc(s.symbol)}" class="${s.symbol === S.termSymbol ? "active" : ""}">${esc(s.symbol)}</button>`).join("");
    tabs.querySelectorAll("button").forEach((b) =>
      b.addEventListener("click", async () => {
        S.termSymbol = b.dataset.sym; sfx.click();
        tabs.querySelectorAll("button").forEach((x) => x.classList.toggle("active", x === b));
        await loadTermCandles(); renderTerminal(false);
      }));
  }
  const p = S.prices[S.termSymbol];
  const meta = S.symbols.find((s) => s.symbol === S.termSymbol) || {};
  const dec = meta.decimals ?? 2;
  const feedEl = $("term-feed"), offEl = $("term-offline"), orderBtn = $("place-order");
  if (p) {
    $("term-sym").textContent = S.termSymbol;
    $("term-price").textContent = fmtPx(p.price, dec);
    const chg = $("term-chg");
    chg.textContent = `${p.change_pct >= 0 ? "▲" : "▼"} ${p.change_pct.toFixed(2)}%`;
    chg.className = p.change_pct >= 0 ? "up" : "down";
    $("order-entry").textContent = fmtPx(p.price, dec);
    feedEl.innerHTML = p.stale
      ? `<span class="feed delayed">● DELAYED · updated ${ageStr(p.age)} · ${esc(p.source || "")}</span>`
      : `<span class="feed live">● LIVE · ${esc(p.source || "")}</span>`;
    const tooOld = (p.age ?? 0) > 300;
    offEl.classList.toggle("hidden", !tooOld);
    if (tooOld) offEl.textContent = `⚠️ ${S.termSymbol} data is delayed (${ageStr(p.age)} old). Orders are paused until the live feed resumes — no trading on stale prices.`;
    orderBtn.disabled = tooOld;
    const cs = S.termCandles;
    if (cs.length) { cs[cs.length - 1].c = p.price; cs[cs.length - 1].h = Math.max(cs[cs.length - 1].h, p.price); cs[cs.length - 1].l = Math.min(cs[cs.length - 1].l, p.price); }
  } else {
    feedEl.innerHTML = `<span class="feed off">● OFFLINE</span>`;
    offEl.classList.remove("hidden");
    offEl.textContent = "⚠️ Market feed unreachable. Check your connection — trading is paused.";
    orderBtn.disabled = true;
  }
  if (!tickOnly || !S.termCandles.length) await loadTermCandles();
  const markers = (S.data?.open_trades || []).filter((t) => t.symbol === S.termSymbol)
    .map((t) => ({price: t.entry_price, side: t.side}));
  if (S.termCandles.length) drawCandles($("term-chart"), S.termCandles, {decimals: dec, markers});
  orderBtn.textContent = `Place ${S.termSide} Order`;
  $("order-bp").textContent = S.data ? fmt$(S.data.balance, 0) : "—";
  renderOpenPositions();
}

async function loadTermCandles() {
  try {
    const r = await api(`/api/candles?symbol=${encodeURIComponent(S.termSymbol)}&count=40`);
    S.termCandles = r.candles; S.termMeta = r;
  } catch (_) {
    if (!S.termCandles.length) drawMessage($("term-chart"), "Live chart unreachable", "Retrying automatically…");
  }
}

function renderOpenPositions() {
  const list = $("open-list"), u = S.data;
  const open = u?.open_trades || [];
  $("open-count").textContent = open.length;
  list.innerHTML = open.length ? open.map((t) => {
    const live = S.prices[t.symbol];
    const d = t.side === "LONG" ? 1 : -1;
    const px = live ? live.price : t.live_price;
    const un = live ? (px - t.entry_price) / t.entry_price * t.size * d : t.unrealized;
    const dec = S.symbols.find((s) => s.symbol === t.symbol)?.decimals ?? 2;
    return `<div class="rowline pos ${t.side}"><span><b class="${t.side === "LONG" ? "up" : "down"}">${t.side}</b> ${esc(t.symbol)} <span class="muted">${fmt$(t.size, 0)} @ ${fmtPx(t.entry_price, dec)}</span>${t.stale ? ' <span class="pill">delayed</span>' : ""}</span>
      <span><b class="${un >= 0 ? "up" : "down"}">${signed(un)}</b>
      <button class="btn sm ${un >= 0 ? "long" : "short"}" data-close="${t.id}">Close</button></span></div>`;
  }).join("") : `<div class="muted">No open positions yet — place your first order above.</div>`;
  list.querySelectorAll("[data-close]").forEach((b) =>
    b.addEventListener("click", () => closeTrade(parseInt(b.dataset.close))));
}

async function closeTrade(id) {
  try {
    const r = await post("/api/trade/close", {trade_id: id});
    r.won ? sfx.win() : sfx.lose();
    toast(r.won ? `💰 Trade closed: <b class="up">${signed(r.pnl)}</b> · streak 🔥 ${r.streak}` : `📉 Trade closed: <b class="down">${signed(r.pnl)}</b> · streak reset`,
      r.won ? "green" : "red");
    handleRewards(r);
    await refreshCommon(); renderTerminal(false);
  } catch (e) { toast("⚠️ " + esc(e.message), "red"); }
}

function setSide(side) {
  S.termSide = side;
  $("side-long").classList.toggle("active", side === "LONG");
  $("side-short").classList.toggle("active", side === "SHORT");
  $("place-order").textContent = `Place ${side} Order`;
  sfx.click();
}

$("side-long").addEventListener("click", () => setSide("LONG"));
$("side-short").addEventListener("click", () => setSide("SHORT"));
document.querySelectorAll("[data-size]").forEach((b) =>
  b.addEventListener("click", () => { $("order-size").value = b.dataset.size; sfx.click(); }));
$("place-order").addEventListener("click", async () => {
  try {
    const r = await post("/api/trade/open", {symbol: S.termSymbol, side: S.termSide, size: parseFloat($("order-size").value)});
    sfx.win();
    toast(`🚀 <b>${r.side} ${fmt$(r.size, 0)}</b> ${esc(r.symbol)} @ ${fmtPx(r.entry_price, 4)} <span class="muted">(live price)</span>`, "green");
    toastAchievements(r.achievements);
    await refreshCommon(); renderTerminal(false);
  } catch (e) { toast("⚠️ " + esc(e.message), "red"); sfx.lose(); }
});

window.initPage = function () { renderTerminal(false); };
window.pageTick = function () { renderTerminal(true); };
window.pageRefresh = function () { renderTerminal(false); };
