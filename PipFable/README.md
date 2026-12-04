# ⚔️ PipFable — Gamified Trading Education Platform

> 🚧 **Status: in active development** — features are still being built; expect breaking changes.

PipFable turns learning to trade into an RPG: earn **XP**, climb from **Beginner → Apprentice → Trader → Strategist**, conquer daily challenges, predict candles, smash quizzes, paper-trade a **$10,000** virtual account, build win streaks, unlock **15 achievements**, and climb the **global leaderboard**.

**Every market number is 100% real** — live prices, 24h changes, charts, and even the mini-game run on genuine market data. Nothing is simulated or faked.

## 📡 Live data sources (free, no API key)

| Symbol | Feed | What's real |
|---|---|---|
| BTC/USD, ETH/USD, SOL/USD | Binance Vision public API | Live price, 24h change, 15-min candles |
| EUR/USD | Kraken public spot API | Live price, 24h change, 15-min candles |
| NVDA | Yahoo Finance chart API | Live/last price, daily change, 15-min candles |

- **Paper trading** executes at the actual live price — your P&L mirrors what the real market would have done.
- **Predict-the-Candle** serves 24 real historical candles with the true next candle sealed server-side until you guess (one-shot rounds, replay-proof).
- **Leaderboard** ranks real registered traders only — no bots, no fake XP.
- **Honest degradation:** if a feed is unreachable, the UI badges data as `DELAYED`/`OFFLINE` (hover any price for its source + age) and refuses orders on stale data. Real numbers or nothing.

## ✨ Features

| System | Details |
|---|---|
| 🧬 Progression | XP-based levels (200 XP/level) + 4 tiers: Beginner (Lv 1–4), Apprentice (5–9), Trader (10–19), Strategist (20+) |
| 🗓️ Daily challenges | 4 quests resetting daily at 00:00 UTC, server-verified before claiming |
| 🔮 Mini-game | "Predict the Next Candle" — real historical BTC/ETH/SOL/EUR candles |
| 📜 Quizzes | 15 questions across Liquidity, BOS, Order Blocks with instant server-graded feedback |
| 📈 Virtual trading | $10,000 paper account, 5 symbols, LONG/SHORT at live prices, real P&L math |
| 🧾 Trade journal | Every closed trade with entry/exit/P&L/timestamp + aggregate stats |
| 🔥 Win streaks | Consecutive-profitable-trade counter + best-streak records |
| 🎖️ Achievements | 15 badges with XP bonuses, auto-unlocked |
| 🏆 Leaderboard | Top 10 by XP — real traders only |
| 🔑 Password reset | Forgot-password flow: one-time email link (30 min, single use) · all devices logged out on reset |
| 🌙 Theme + nav | Dark/light mode toggle (saved per browser) · Quizzes, Predict & Challenges live under the Academy ▾ dropdown |

## 🛠️ Tech stack

- **Backend:** Python 3, standard library only (`http.server`, `sqlite3`, `urllib`) — zero dependencies
- **Frontend:** Hand-written HTML + CSS + vanilla JavaScript (no frameworks)
- **Storage:** SQLite file `pipfable.db` (auto-created next to the server)

## 🚀 Setup guide

**Requirements:** Python 3.8+ (check with `python3 --version`) and internet access for live prices. Nothing to install.

```bash
# 1. Enter the project
cd pipfable

# 2. Start the server (default port 8000)
python3 backend/server.py
# ...or a custom port:
python3 backend/server.py --port 8080
# ...or via env var:
PORT=8080 python3 backend/server.py

# 3. Play — open in your desktop browser:
http://localhost:8000
```

Open the landing page and hit **Sign Up Free** (or Login) — your account (XP, balance, trades, badges) persists in `pipfable.db` across restarts. Stop with `Ctrl+C`.

> Reset all progress: stop the server, delete `backend/pipfable.db`, restart.

### 📧 Email setup (password reset — optional in dev)

Without email configured, the server prints reset links to its own console (fine for local testing).
To send real reset emails via Gmail:

1. In the project's Gmail account: **Google Account → Security → 2-Step Verification** (turn on) → **App passwords** → create one named `PipFable` → copy the 16-letter code.
2. Start the server with it:
```bash
PIPFABLE_SMTP_USER=pipfable.bugs@gmail.com PIPFABLE_SMTP_PASS=xxxxxxxxyyyyyyyy python3 backend/server.py
```
3. On Render (or any host), set the same two as environment variables, plus `PIPFABLE_BASE_URL=https://your-app.onrender.com` so reset links point at your live site.

## 🗂️ Project layout

```
pipfable/
├── backend/                  # Python — game API + live data (stdlib only)
│   ├── server.py             # HTTP API: accounts, XP, trading, quizzes…
│   ├── admin.py              # Admin API: owner dashboard backend
│   ├── market.py             # Live market data (Binance Vision · Kraken · Yahoo)
│   ├── seed_demo.py          # 🌱 Demo-hero seeder (optional)
│   └── pipfable.db         # SQLite data (auto-created on first run)
├── frontend/                 # One HTML page per screen, no frameworks
│   ├── index.html            # ⌂ Landing (public)│  learn.html   # 📚 Academy
│   ├── dashboard.html        # 🏠 Dashboard      │  login.html   # 🔐 Login/signup
│   ├── profile.html          # 👤 Hero profile    │  img/avatars/ # 🖼️ 10 avatars
│   ├── quizzes.html          # 📜 Quizzes       │  predict.html  # 🔮 Predict
│   ├── trade.html            # 📈 Terminal      │  challenges.html # 🗓️ Challenges
│   ├── journal.html          # 🧾 Journal       │  leaderboard.html # 🏆 Ranks
│   ├── achievements.html     # 🎖️ Badges       │  admin.html    # 🛠️ Admin (hidden)
│   ├── reset.html            # 🔑 Password reset (public)
│   ├── css/
│   │   └── styles.css        # Shared RPG theme
│   └── js/
│       ├── common.js         # Shell (nav/ticker/auth) + shared helpers
│       ├── index.js · login.js · dashboard.js  # …one script per page…
│       ├── learn.js · quizzes.js · predict.js · trade.js
│       ├── challenges.js · journal.js · leaderboard.js
│       ├── achievements.js · reset.js
│       └── admin.js          # Admin console
└── README.md                 # This guide
```

## 🔐 Accounts & login

Every hero has a real account: **Sign up** with your real name + email + a strong password (8+ chars: UPPER + lower + number + special), then a popup asks you to pick a **username + avatar** (10 trading characters or your own upload). **Login** with username **or** email afterwards; edit everything later on the **Profile** page. Sessions last 30 days and end on logout or server restart.

- Every game endpoint requires your session token — nobody can spoof another trader's name anymore.
- Had a name from before passwords existed? Just log in and set a password to claim it (first come, first served).
- **Forgot your password?** Hit "Forgot password?" on the login screen — a one-time link goes to your account email (30 minutes, single use). Using it logs out all devices.
- The **Admin console is hidden**: players see no menu tab. Owners get in via the tiny `owner?` link in the footer (or "Admin login" on the welcome screen) with the admin password — only then does the 🛠️ tab appear.

## 🛠️ Admin console

The console is **hidden from players** — reach it via the tiny `owner?` footer link or "Admin login" on the welcome screen. Default password: **`questmaster`** — change it with:

```bash
PIPFABLE_ADMIN='your-strong-password' python3 backend/server.py
```

The console gives you 6 tabs: **📊 Overview** (users, XP, DAU, volume, P&L, recent signups), **👥 Users** (search + manage: adjust XP, set balance, reset, delete), **📈 Trades** (all/open/closed across every trader), **📜 Quizzes** (attempts, avg score, perfect runs per quiz), **⚡ Activity** (live realm feed), and **🖥️ System** (feed health per symbol, uptime, DB size). Admin sessions use random bearer tokens (12h, per-tab).

> If you expose PipFable to the internet, set a strong `PIPFABLE_ADMIN` and serve it behind HTTPS.

## 🗺️ Where things live (bug-hunting guide)

| Symptom | Look in |
|---|---|
| A page looks broken / element missing | `frontend/<page>.html` + `frontend/js/<page>.js` (same name) |
| Nav, ticker, login box, toasts, sounds | `frontend/js/common.js` (the shared shell) |
| Wrong XP / trade / quiz / challenge logic | `backend/server.py` |
| Prices wrong / feed down | `backend/market.py` |
| Admin console issue | `frontend/js/admin.js` + `backend/admin.py` |
| Login / signup broken | `frontend/login.html` + `frontend/js/login.js` |

Pages share one layout: each HTML file holds only its own content, and `common.js` injects the ticker, nav, footer, and login overlay around it — so a nav bug is fixed in exactly one place.

## 🔌 API reference (JSON)

| Method & path | Purpose |
|---|---|
| `POST /api/auth/signup` | Create hero `{username, password}` → session token |
| `POST /api/auth/login` | Login (claims legacy names by setting a password) |
| `POST /api/auth/logout` · `GET /api/auth/me` | End session · who am I |
| `GET /api/state?user=` | Full profile: level, tier, balance, streaks, trades, challenges… |
| `GET /api/prices` | Live quotes + real 24h change + sparkline history + freshness flags |
| `GET /api/candles?symbol=&count=` | Real 15-min OHLC candles + source + staleness |
| `GET /api/prophecy/new?symbol=` | 24 real historical candles + one-shot `round_id` (answer sealed) |
| `POST /api/prophecy/guess` | Settle `{round_id, direction}` vs the real candle → XP |
| `POST /api/lesson/complete` | Claim one-time lesson XP |
| `GET /api/quizzes` / `POST /api/quiz/submit` | Quiz sheets / server-side grading (+ `preview` dry-run) |
| `POST /api/trade/open` / `/api/trade/close` | Paper-trade execution at live prices (refused if stale) |
| `GET /api/journal?user=` | Closed-trade history |
| `GET /api/challenges?user=` / `POST /api/challenges/claim` | Daily quests |
| `GET /api/leaderboard` / `GET /api/achievements` | Real-trader ranks / badge definitions |
| `POST /api/admin/login` | Owner login → bearer token (`X-Admin-Token` header after) |
| `GET /api/admin/overview` · `/users` · `/user` · `/trades` · `/activity` · `/quizzes` · `/system` | Dashboard data |
| `POST /api/admin/user/xp` · `/balance` · `/reset` · `/delete` | Trader management |

## 🎮 Progression math

- **Level:** `level = XP ÷ 200 + 1` (200 XP per level)
- **Quiz:** 20 XP/correct + 50 XP perfect bonus (reduced XP on mastered replays)
- **Prophecy:** 30 XP win / 5 XP play · **Trade close:** 25 XP win / 15 XP loss
- **Lessons:** 40–80 XP each (one-time) · **Challenges:** 25–100 XP daily
- **Achievements:** 50–500 XP bonuses

*Paper trading is simulated for education only — not financial advice. But the prices? Those are very real. GG! ⚔️*

## 🌍 Put it online (free test link)

The project is deploy-ready: stdlib-only Python, honors the `$PORT` env var, binds `0.0.0.0`.

**From a computer (10 min, recommended):**
1. `cd pipfable && git init && git add -A && git commit -m "PipFable"`
2. Create a repo on GitHub and push it (`gh repo create pipfable --public --source=. --push`, or push manually).
3. On [render.com](https://render.com): **New → Web Service** → pick the repo (`render.yaml` fills everything) → type an owner password when asked → **Deploy**.
4. You get `https://pipfable-xxxx.onrender.com` — send it to testers.

**From a phone only (~25 min):** download `pipfable.zip` → extract with your Files app → on github.com create a repo and use **Add file → Upload files** folder-by-folder (`frontend/`, `frontend/css`, `frontend/js`, `frontend/img/avatars`, `backend/`, plus root files) → then the same Render steps in your mobile browser.

⚠️ Free-tier quirks (testing only): the server sleeps after ~15 min idle (first visitor waits ~1 min while it wakes), and the SQLite database wipes on redeploys — warn testers that progress may reset. A persistent disk or Postgres fixes that when you go live for real.
