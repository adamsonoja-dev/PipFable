#!/usr/bin/env python3
"""
PipFable live market data layer — 100% REAL prices, stdlib only.

Sources (all free, no API key required):
  • BTC/USD, ETH/USD, SOL/USD → Binance Vision public market data
  • EUR/USD                    → Kraken public spot API
  • NVDA                       → Yahoo Finance public chart API

Design:
  • Server-side caching with TTLs (quotes 20s, charts 120s, history pools 600s)
    so browser polling never hammers upstream providers.
  • Honest degradation: if a feed is unreachable we keep serving the last REAL
    quote flagged as stale/delayed — we NEVER invent prices. If no real data
    was ever fetched, callers get MarketOffline and the UI says so.
"""

import json
import random
import secrets
import threading
import time
import urllib.request

UA = {"User-Agent": "PipFable/1.0 (educational paper trading)"}

SYMBOLS = {
    "BTC/USD": {"feed": "binance", "pair": "BTCUSDT", "decimals": 1, "name": "Bitcoin", "source": "Binance Vision"},
    "ETH/USD": {"feed": "binance", "pair": "ETHUSDT", "decimals": 2, "name": "Ethereum", "source": "Binance Vision"},
    "SOL/USD": {"feed": "binance", "pair": "SOLUSDT", "decimals": 2, "name": "Solana", "source": "Binance Vision"},
    "EUR/USD": {"feed": "kraken", "pair": "EURUSD", "decimals": 4, "name": "Euro / Dollar", "source": "Kraken"},
    "NVDA": {"feed": "yahoo", "pair": "NVDA", "decimals": 2, "name": "NVDA Corp", "source": "Yahoo Finance"},
}

QUOTE_TTL = 20     # refetch quotes at most this often per symbol
CHART_TTL = 120    # refetch chart candles at most this often per symbol
POOL_TTL = 600     # refetch prophecy history pools at most this often
STALE_AFTER = 120  # quotes older than this are flagged delayed
MAX_TRADE_AGE = 300  # refuse trade execution on data older than this
INTERVAL = "15m"


class MarketOffline(Exception):
    """Raised when no real market data is available for a symbol."""


def _get_json(url, timeout=8):
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.load(r)


class LiveMarket:
    def __init__(self):
        self._lock = threading.Lock()
        self._quotes = {}   # sym -> {price, change_pct, as_of}
        self._charts = {}   # sym -> {candles, as_of}
        self._pools = {}    # sym -> {candles, as_of}
        self._attempt = {}  # (kind, sym) -> last upstream attempt ts
        self.round_store = None
        self._rounds = {}   # prophecy round_id -> {up, candle, symbol, expires}

    # -- internal fetchers (each returns real upstream data) ----------------
    def _fetch_binance_quote(self, pair):
        d = _get_json(f"https://data-api.binance.vision/api/v3/ticker/24hr?symbol={pair}")
        return {"price": float(d["lastPrice"]),
                "change_pct": float(d["priceChangePercent"]),
                "as_of": time.time()}

    def _fetch_binance_klines(self, pair, limit):
        d = _get_json(f"https://data-api.binance.vision/api/v3/klines?symbol={pair}&interval={INTERVAL}&limit={limit}")
        return [{"t": int(k[0] // 1000), "o": float(k[1]), "h": float(k[2]),
                 "l": float(k[3]), "c": float(k[4])} for k in d]

    def _fetch_kraken_quote(self):
        d = _get_json("https://api.kraken.com/0/public/Ticker?pair=EURUSD")
        if d.get("error"):
            raise MarketOffline(f"Kraken error: {d['error']}")
        t = next(iter(d["result"].values()))
        last, op = float(t["c"][0]), float(t["o"])
        return {"price": last, "change_pct": (last - op) / op * 100 if op else 0.0,
                "as_of": time.time()}

    def _fetch_kraken_ohlc(self):
        d = _get_json("https://api.kraken.com/0/public/OHLC?pair=EURUSD&interval=15")
        if d.get("error"):
            raise MarketOffline(f"Kraken error: {d['error']}")
        rows = next(v for k, v in d["result"].items() if k != "last")
        return [{"t": int(r[0]), "o": float(r[1]), "h": float(r[2]),
                 "l": float(r[3]), "c": float(r[4])} for r in rows]

    def _fetch_yahoo_bundle(self):
        """Single call returning both NVDA quote + 15m candles (real)."""
        d = _get_json("https://query1.finance.yahoo.com/v8/finance/chart/NVDA?interval=15m&range=5d")
        res = (d.get("chart", {}).get("result") or [None])[0]
        if not res:
            raise MarketOffline("Yahoo Finance returned no data")
        m = res.get("meta", {})
        quote = {"price": float(m["regularMarketPrice"]),
                 "change_pct": float(m.get("regularMarketChangePercent") or 0.0),
                 "as_of": float(m.get("regularMarketTime") or time.time())}
        ts = res.get("timestamp") or []
        q = (res.get("indicators", {}).get("quote") or [{}])[0]
        candles = []
        for i, t in enumerate(ts):
            try:
                o, h, l, c = q["open"][i], q["high"][i], q["low"][i], q["close"][i]
            except (IndexError, KeyError, TypeError):
                continue
            if None in (o, h, l, c):
                continue
            candles.append({"t": int(t), "o": float(o), "h": float(h),
                            "l": float(l), "c": float(c)})
        return quote, candles

    # -- throttled accessors ------------------------------------------------
    def _should_try(self, kind, sym, ttl):
        now = time.time()
        with self._lock:
            last = self._attempt.get((kind, sym), 0)
            if now - last < ttl:
                return False
            self._attempt[(kind, sym)] = now
            return True

    def get_quote(self, sym):
        """Real quote + 24h change. Returns dict with price/change_pct/as_of/stale."""
        if sym not in SYMBOLS:
            raise MarketOffline(f"Unknown symbol {sym}")
        with self._lock:
            cached = self._quotes.get(sym)
        if self._should_try("q", sym, QUOTE_TTL):
            try:
                cfg = SYMBOLS[sym]
                if cfg["feed"] == "binance":
                    fresh = self._fetch_binance_quote(cfg["pair"])
                elif cfg["feed"] == "kraken":
                    fresh = self._fetch_kraken_quote()
                else:
                    fresh, _bars = self._fetch_yahoo_bundle()
                    with self._lock:  # bonus: refresh NVDA chart cache too
                        self._charts[sym] = {"candles": _bars, "as_of": time.time()}
                with self._lock:
                    self._quotes[sym] = fresh
                cached = fresh
            except Exception:
                pass  # fall through to cache
        if not cached:
            raise MarketOffline(f"Live feed for {sym} is unreachable right now.")
        age = time.time() - cached["as_of"]
        return {**cached, "age": age, "stale": age > STALE_AFTER}

    def get_candles(self, sym, count=60, pool=False):
        """Real OHLC candles (15m). pool=True returns a deep history window."""
        if sym not in SYMBOLS:
            raise MarketOffline(f"Unknown symbol {sym}")
        store = self._pools if pool else self._charts
        ttl = POOL_TTL if pool else CHART_TTL
        with self._lock:
            cached = (store.get(sym) or {}).get("candles", [])
        if self._should_try("pool" if pool else "c", sym, ttl):
            try:
                cfg = SYMBOLS[sym]
                if cfg["feed"] == "binance":
                    bars = self._fetch_binance_klines(cfg["pair"], 250 if pool else 60)
                elif cfg["feed"] == "kraken":
                    bars = self._fetch_kraken_ohlc()
                else:
                    _q, bars = self._fetch_yahoo_bundle()
                    with self._lock:
                        self._quotes[sym] = _q
                with self._lock:
                    store[sym] = {"candles": bars, "as_of": time.time()}
                cached = bars
            except Exception:
                pass
        if not cached:
            raise MarketOffline(f"Live chart for {sym} is unreachable right now.")
        return cached[-max(5, min(count, 250)):]

    # -- composite views ----------------------------------------------------
    def snapshot(self):
        """All live quotes + real sparkline histories for the ticker/dashboard."""
        prices, any_live = {}, False
        for sym, cfg in SYMBOLS.items():
            try:
                q = self.get_quote(sym)
            except MarketOffline:
                continue
            try:
                bars = self.get_candles(sym, 60)
                hist = [b["c"] for b in bars]
            except MarketOffline:
                hist = []
            prices[sym] = {"price": q["price"], "change_pct": round(q["change_pct"], 3),
                           "history": hist, "decimals": cfg["decimals"],
                           "as_of": q["as_of"], "age": round(q["age"], 1),
                           "stale": q["stale"], "source": cfg["source"]}
            any_live = any_live or not q["stale"]
        if not prices:
            raise MarketOffline("All market feeds are unreachable. Check your connection and retry.")
        return {"prices": prices, "live": any_live}

    def chart(self, sym, count=40):
        bars = self.get_candles(sym, count)
        q = self.get_quote(sym)
        cfg = SYMBOLS[sym]
        return {"symbol": sym, "price": q["price"], "candles": bars,
                "interval": INTERVAL, "source": cfg["source"],
                "as_of": q["as_of"], "stale": q["stale"]}

    # -- prophecy: predict a REAL hidden candle from market history ---------
    def new_prophecy_round(self, symbol="BTC/USD"):
        if symbol not in SYMBOLS:
            symbol = "BTC/USD"
        pool = self.get_candles(symbol, 250, pool=True)
        if len(pool) < 30:
            raise MarketOffline("Not enough market history for a prophecy round.")
        i = random.randint(24, len(pool) - 2)
        window, answer = pool[i - 24:i], pool[i]
        rid = secrets.token_hex(8)
        rnd = {"up": answer["c"] >= answer["o"], "candle": answer,
               "symbol": symbol, "expires": time.time() + 600}
        if self.round_store:
            self.round_store(rid, rnd)
        else:
            with self._lock:
                self._purge_rounds()
                self._rounds[rid] = rnd
        return {"round_id": rid, "symbol": symbol, "interval": INTERVAL,
                "source": SYMBOLS[symbol]["source"],
                "window_start": window[0]["t"], "window_end": window[-1]["t"],
                "candles": window}

    def settle_prophecy_round(self, rid, direction_up):
        if self.round_store:
            rnd = self.round_store(rid, None)
        else:
            with self._lock:
                self._purge_rounds()
                rnd = self._rounds.pop(rid, None)
        if not rnd:
            raise KeyError("round expired or unknown")
        won = bool(direction_up) == bool(rnd["up"])
        return {"won": won, "candle": rnd["candle"], "symbol": rnd["symbol"]}

    def _purge_rounds(self):
        now = time.time()
        for rid in [k for k, v in self._rounds.items() if v["expires"] < now]:
            self._rounds.pop(rid, None)


def describe_symbols():
    return [{"symbol": s, "name": c["name"], "decimals": c["decimals"],
             "source": c["source"], "interval": INTERVAL}
            for s, c in SYMBOLS.items()]


market = LiveMarket()


if __name__ == "__main__":  # smoke test: python3 market.py
    print("symbols:", [s["symbol"] for s in describe_symbols()])
    snap = market.snapshot()
    for s, q in snap["prices"].items():
        print(f"{s:8s} {q['price']:>12,.4f}  {q['change_pct']:+.2f}%  hist={len(q['history'])}  stale={q['stale']}  ({q['source']})")
    print("live:", snap["live"])
    r = market.new_prophecy_round("BTC/USD")
    print("prophecy:", r["symbol"], len(r["candles"]), "candles, round", r["round_id"][:8])
    v = market.settle_prophecy_round(r["round_id"], True)
    print("settle:", v["won"], v["candle"])
