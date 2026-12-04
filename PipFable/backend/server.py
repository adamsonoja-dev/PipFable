#!/usr/bin/env python3
"""
PipFable — Gamified Trading Education Platform
================================================
Backend server using ONLY the Python standard library (no dependencies).

  Run:   python3 backend/server.py [--port 8000]
  (from the pipfable folder; or cd backend/ first)
  Visit: http://localhost:8000

Features served by this backend:
  • User accounts + XP / levels / tiers (persistent SQLite storage)
  • REAL live market data via market.py (Binance Vision + Kraken + Yahoo)
  • Virtual $10,000 trading accounts (open/close, P&L, streaks)
  • Trade journal persistence
  • Daily challenges (UTC-day gated) with claim verification
  • Quizzes (Liquidity / BOS / Order Blocks) with server-side grading
  • Lessons with one-time XP rewards
  • Predict-the-candle prophecy on REAL historical candles
  • Achievement engine with auto-unlock + XP bonuses
  • Global leaderboard (real registered traders only)

Storage: SQLite file `pipfable.db` next to this script (file-based,
lightweight, zero-config — ideal for this stack).
"""

import argparse
import datetime
import hashlib
import json
import mimetypes
import os
import re
import secrets
import smtplib
import sqlite3
import time
import urllib.parse
from email.message import EmailMessage
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

if __package__:
    from . import market as livemkt, admin as adminapi
else:
    import market as livemkt
    import admin as adminapi
import threading
import traceback

# ----------------------------------------------------------------------------
# Paths / config
# ----------------------------------------------------------------------------
BACKEND_DIR = os.path.dirname(os.path.abspath(__file__))
FRONTEND_DIR = os.path.normpath(os.path.join(BACKEND_DIR, "..", "frontend"))
DB_PATH = os.environ.get("PIPFABLE_DB_PATH", os.path.join(BACKEND_DIR, "pipfable.db"))
DATABASE_URL = os.environ.get("DATABASE_URL", "")
_schema_ready = False
_schema_lock = threading.Lock()

STARTING_BALANCE = 10_000.0
XP_PER_LEVEL = 200  # cumulative XP for level N = (N-1) * XP_PER_LEVEL
STARTED_AT = time.time()

# ----------------------------------------------------------------------------
# Live market data (real feeds) lives in market.py:
# Binance Vision (crypto) + Kraken (EUR/USD) + Yahoo Finance (NVDA).
# Accessed below as livemkt.market — never simulated, only cached.
# ----------------------------------------------------------------------------

# ----------------------------------------------------------------------------
# Progression helpers
# ----------------------------------------------------------------------------
def level_for_xp(xp):
    xp = max(0, int(xp or 0))
    level = xp // XP_PER_LEVEL + 1
    into = xp % XP_PER_LEVEL
    return {"level": level, "xp": xp, "xp_into_level": into,
            "xp_for_next": XP_PER_LEVEL, "xp_to_next": XP_PER_LEVEL - into,
            "progress": round(into / XP_PER_LEVEL, 4)}


def tier_for_level(level):
    if level >= 20:
        return {"id": "strategist", "name": "Strategist", "icon": "👑", "color": "#ec4899"}
    if level >= 10:
        return {"id": "trader", "name": "Trader", "icon": "⚔️", "color": "#a78bfa"}
    if level >= 5:
        return {"id": "apprentice", "name": "Apprentice", "icon": "🛡️", "color": "#0ea5e9"}
    return {"id": "beginner", "name": "Beginner", "icon": "🌱", "color": "#22c55e"}


def utc_today():
    return datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%d")


def utc_now_iso():
    return datetime.datetime.now(datetime.timezone.utc).isoformat()


# ----------------------------------------------------------------------------
# Static game content: lessons, quizzes, challenges, achievements
# ----------------------------------------------------------------------------
LESSONS = [
    {
        "id": "candles-101", "tier": "Beginner", "xp": 40, "minutes": 5,
        "title": "Chart Basics & Candlesticks",
        "tagline": "Learn to read the battlefield: green vs red, wicks and bodies.",
        "body": [
            "Every candlestick tells the story of a battle between buyers and sellers during one time period. The thick part (the body) shows where price opened and closed. The thin lines (wicks or shadows) show the highest and lowest prices reached.",
            "A GREEN (bullish) candle means buyers won — price closed higher than it opened. A RED (bearish) candle means sellers won. Long wicks signal rejection: price visited a level but couldn't hold there.",
            "Quest rule #1: never trade what you can't read. Before risking a single coin, practice spotting momentum (big bodies), indecision (dojis / small bodies), and rejection (long wicks) on any chart.",
        ],
        "keys": ["Green = buyers won the period", "Red = sellers won the period", "Long wicks = rejection of a price level"],
    },
    {
        "id": "liquidity-101", "tier": "Beginner", "xp": 50, "minutes": 6,
        "title": "What Is Liquidity?",
        "tagline": "Follow the stops: price is drawn to pools of resting orders.",
        "body": [
            "Liquidity is the pool of resting buy and sell orders sitting above swing highs (stop-losses of shorts + breakout buy orders) and below swing lows (stop-losses of longs + breakdown sell orders). Big players need these orders to fill large positions — so price is magnetically drawn toward them.",
            "Equal highs and equal lows are the brightest liquidity beacons on the chart. When price sweeps above an old high, grabs the stops, then snaps back down, that is a liquidity grab — often the real start of a move.",
            "Quest rule #2: don't be the liquidity. Avoid buying the exact top breakout or selling the exact bottom breakdown without confirmation — that is where retail stops get harvested.",
        ],
        "keys": ["Buy-side liquidity rests above highs", "Sell-side liquidity rests below lows", "Sweep + reclaim often precedes the real move"],
    },
    {
        "id": "structure-bos", "tier": "Apprentice", "xp": 60, "minutes": 7,
        "title": "Market Structure: BOS & CHoCH",
        "tagline": "Read the trend like a quest map: breaks, shifts and traps.",
        "body": [
            "Market structure is the trail of swing highs and lows price leaves behind. In an UPTREND you see higher highs and higher lows; in a DOWNTREND, lower lows and lower highs.",
            "A Break of Structure (BOS) is when price breaks the most recent swing in the direction of the trend — a signal the trend is continuing. A Change of Character (CHoCH) is a break against the prior trend — an early warning the tide may be turning.",
            "Quest rule #3: trade WITH the structure. After a bullish BOS, patient hunters wait for price to pull back to a discount zone or order block instead of chasing the breakout candle.",
        ],
        "keys": ["BOS = break with the trend (continuation)", "CHoCH = break against it (possible reversal)", "Uptrend = higher highs + higher lows"],
    },
    {
        "id": "order-blocks", "tier": "Apprentice", "xp": 60, "minutes": 7,
        "title": "Order Blocks & Supply/Demand",
        "tagline": "Find institutional footprints: the last candle before the explosion.",
        "body": [
            "An order block is the last opposite-coloured candle before a strong impulsive move. A bullish order block is the last RED candle before price rockets up — the footprint where institutions loaded long positions.",
            "These zones act as future support/resistance because unfilled institutional orders may still rest there. The classic play: mark the block, wait for price to return (mitigation), then look for confirmation to join.",
            "Quest rule #4: fresh zones hit hardest. The first return to an order block is the highest-probability reaction; every retest weakens the zone as orders get consumed.",
        ],
        "keys": ["Bullish OB = last red candle before the rally", "Bearish OB = last green candle before the drop", "First tap is the cleanest reaction"],
    },
    {
        "id": "risk-management", "tier": "Trader", "xp": 80, "minutes": 8,
        "title": "Risk Management: Position Sizing",
        "tagline": "Survive to fight the next boss: risk 1%, live forever.",
        "body": [
            "Professional traders think in RISK first, profit second. The golden rule: never risk more than 1–2% of your account on a single trade. On a $10,000 account, that is $100–$200 of risk per quest.",
            "Position size = Risk ÷ Stop distance. Tight stop = bigger size allowed; wide stop = smaller size. Your stop-loss goes where your idea is proven wrong (beyond structure), NOT where your pain tolerance ends.",
            "Quest rule #5: a 50% loss needs a 100% gain to recover. Capital preservation is the ultimate achievement — streaks are built by survivors, not gamblers.",
        ],
        "keys": ["Risk 1–2% per trade, always", "Size = Risk ÷ Stop distance", "Stops go beyond structure, not beyond feelings"],
    },
    {
        "id": "trading-plan", "tier": "Trader", "xp": 80, "minutes": 8,
        "title": "Building a Trading Plan",
        "tagline": "Every hero needs a quest log: plan the trade, trade the plan.",
        "body": [
            "A trading plan turns gambling into a repeatable quest: which setups you'll take (e.g., BOS + order-block retest), which sessions you'll trade, your max daily loss, and exactly when you'll walk away.",
            "Journal every trade: screenshot, entry reason, exit reason, emotion (1–10). Your journal is your XP grind — review it weekly and the same mistakes stop respawning.",
            "Quest rule #6: if it's not in the plan, it's not a trade. Boredom trades and revenge trades are the two dungeon traps that wipe out more accounts than any market crash.",
        ],
        "keys": ["Define setups, sessions and max daily loss", "Journal every trade with screenshots", "No plan = no trade"],
    },
]

QUIZZES = [
    {
        "id": "liquidity", "title": "Liquidity Trials", "icon": "💧",
        "desc": "Prove you can see the pools where stops rest.",
        "questions": [
            {"q": "In trading, 'liquidity' most accurately refers to…",
             "options": ["How much cash a trader holds", "Pools of resting buy/sell orders (stops, pending orders) that attract price", "The number of shares a company issued", "How fast your broker executes orders"],
             "answer": 1, "why": "Liquidity = resting orders. Price gravitates toward them because large players need counterparties to fill size."},
            {"q": "Where does buy-side liquidity primarily rest?",
             "options": ["Below swing lows", "Above swing highs and equal highs", "At the daily open price", "Inside consolidation ranges only"],
             "answer": 1, "why": "Shorts place stops above highs and breakout traders buy above highs — both create buy-side liquidity up there."},
            {"q": "What is a 'liquidity grab' (sweep)?",
             "options": ["A broker stealing your funds", "Price spiking beyond a high/low to trigger stops, then reversing", "Buying as much as possible at market", "A sudden news spike with no pullback"],
             "answer": 1, "why": "Sweep the stops, trap the breakout chasers, then reverse — the classic smart-money footprint."},
            {"q": "Equal highs on a chart are significant because…",
             "options": ["They guarantee price will break out", "They mark an obvious pool of stop-losses that price is drawn to", "They mean the trend is over", "They only matter on weekly charts"],
             "answer": 1, "why": "Obvious levels = obvious stops = obvious liquidity targets."},
            {"q": "Price sweeps below the lows and snaps back up with strength. The savviest read is…",
             "options": ["Short immediately, breakdown confirmed", "Sell-side liquidity was raided; watch for upside continuation", "Do nothing ever again", "Liquidity concepts don't apply intraday"],
             "answer": 1, "why": "Sweep + strong reclaim = trap sprung on sellers. The real move often follows the grab."},
        ],
    },
    {
        "id": "bos", "title": "Structure Breaker", "icon": "🔨",
        "desc": "Master BOS and CHoCH — the grammar of trends.",
        "questions": [
            {"q": "BOS stands for…",
             "options": ["Buy Or Sell", "Break of Structure", "Balance of Supply", "Beginning of Session"],
             "answer": 1, "why": "Break of Structure: price breaking a key swing point."},
            {"q": "A bullish BOS is confirmed when price…",
             "options": ["Breaks below the last swing low", "Breaks above the last swing high in an uptrend", "Closes exactly at the open", "Makes a new low after news"],
             "answer": 1, "why": "Higher high = bulls still in charge. That's trend continuation."},
            {"q": "What is the key difference between BOS and CHoCH?",
             "options": ["They are identical terms", "BOS signals continuation with the trend; CHoCH warns of a possible reversal", "CHoCH only works on crypto", "BOS is bearish and CHoCH is bullish"],
             "answer": 1, "why": "BOS = with-trend break (continuation). CHoCH = against-trend break (character change)."},
            {"q": "After a bullish BOS, disciplined traders typically…",
             "options": ["Chase the breakout candle at market", "Wait for a pullback to value (e.g., an order block) before entering", "Immediately reverse short", "Double their risk because trends never fail"],
             "answer": 1, "why": "Breakouts get faded and retested constantly. Patience for the pullback is the edge."},
            {"q": "Price breaks a swing high weakly, then collapses back below it. This is most likely…",
             "options": ["A confirmed BOS to buy", "A false breakout / turtle soup — trapped longs", "Proof structure trading never works", "A guaranteed gap fill"],
             "answer": 1, "why": "Weak break + fast reclaim = bull trap. Context and confirmation filter out fake BOS signals."},
        ],
    },
    {
        "id": "orderblock", "title": "Order Block Hunt", "icon": "🧱",
        "desc": "Track institutional footprints before the impulsive move.",
        "questions": [
            {"q": "A bullish order block is best defined as…",
             "options": ["Any green candle in an uptrend", "The last bearish (red) candle before a strong impulsive rally", "A support line drawn under lows", "The highest-volume candle of the day"],
             "answer": 1, "why": "The last down-candle before the explosion marks where institutional buying overwhelmed sellers."},
            {"q": "Why do order blocks often act as future support/resistance?",
             "options": ["Because retail traders draw rectangles there", "Unfilled institutional orders may still rest at that origin of the move", "Brokers defend those prices", "They are always round numbers"],
             "answer": 1, "why": "Institutions split huge orders; leftovers at the origin can trigger reactions on the first return."},
            {"q": "The classic order-block entry is to…",
             "options": ["Buy the first time price rallies away", "Wait for price to return to the block, then seek confirmation to join", "Short every block you see", "Enter with no stop-loss"],
             "answer": 1, "why": "Mark → wait for mitigation → confirm → execute. Chasing the impulse is how FOMO accounts die."},
            {"q": "A bearish order block forms when…",
             "options": ["A red candle closes below support", "The last green candle appears before a sharp sell-off", "Price consolidates sideways", "Volume dries up completely"],
             "answer": 1, "why": "Mirror image: last up-candle before the dump = where institutional selling began."},
            {"q": "Which return to an order block is usually highest probability?",
             "options": ["The fifth tap — levels get stronger", "The first tap — the zone is freshest", "Only taps during news events", "Taps don't matter, only indicators do"],
             "answer": 1, "why": "Fresh zones hold the most unfilled orders. Each retest consumes liquidity and weakens the level."},
        ],
    },
]

CHALLENGES = [
    {"id": "daily_login", "title": "Daily Tribute", "icon": "🎁", "xp": 25,
     "desc": "Log in and claim your daily reward. Consistency is the real edge."},
    {"id": "quiz_scholar", "title": "Quiz Scholar", "icon": "📜", "xp": 60,
     "desc": "Complete any quiz today (all 5 questions answered)."},
    {"id": "candle_seer", "title": "Candle Seer", "icon": "🔮", "xp": 75,
     "desc": "Win at least one round of Predict-the-Candle today."},
    {"id": "pit_trader", "title": "Pit Trader", "icon": "⚡", "xp": 100,
     "desc": "Close at least one trade in the terminal today."},
]

ACHIEVEMENTS = [
    {"id": "first_trade", "title": "First Trade", "icon": "🚀", "xp": 50, "desc": "Open your very first trade."},
    {"id": "first_win", "title": "First Blood", "icon": "🩸", "xp": 50, "desc": "Close a trade in profit."},
    {"id": "streak_3", "title": "Hat Trick", "icon": "🔥", "xp": 75, "desc": "Reach a 3-win streak."},
    {"id": "streak_5", "title": "Unstoppable", "icon": "🌋", "xp": 150, "desc": "Reach a 5-win streak."},
    {"id": "streak_10", "title": "Living Legend", "icon": "🐉", "xp": 400, "desc": "Reach a 10-win streak."},
    {"id": "tier_apprentice", "title": "Rising Apprentice", "icon": "🛡️", "xp": 100, "desc": "Reach the Apprentice tier (Lv 5)."},
    {"id": "tier_trader", "title": "Seasoned Trader", "icon": "⚔️", "xp": 200, "desc": "Reach the Trader tier (Lv 10)."},
    {"id": "tier_strategist", "title": "Grand Strategist", "icon": "👑", "xp": 500, "desc": "Reach the Strategist tier (Lv 20)."},
    {"id": "liq_master", "title": "Liquidity Master", "icon": "💧", "xp": 120, "desc": "Score 5/5 on the Liquidity Trials quiz."},
    {"id": "bos_master", "title": "Structure Breaker", "icon": "🔨", "xp": 120, "desc": "Score 5/5 on the Structure Breaker quiz."},
    {"id": "ob_master", "title": "Block Hunter", "icon": "🧱", "xp": 120, "desc": "Score 5/5 on the Order Block Hunt quiz."},
    {"id": "scholar", "title": "Lore Scholar", "icon": "🎓", "xp": 200, "desc": "Complete every lesson in the Academy."},
    {"id": "prophet", "title": "Candle Prophet", "icon": "🔮", "xp": 150, "desc": "Win 10 Predict-the-Candle rounds (all time)."},
    {"id": "grinder", "title": "Daily Grinder", "icon": "⛏️", "xp": 150, "desc": "Claim every daily challenge in a single day."},
    {"id": "money_maker", "title": "Money Maker", "icon": "💰", "xp": 200, "desc": "Grow total closed-trade P&L past +$1,000."},
]

# NPC rivals removed — the leaderboard ranks real traders only.

# ----------------------------------------------------------------------------
# Database layer
# ----------------------------------------------------------------------------
class DatabaseConfigurationError(Exception):
    pass


def _connect():
    if DATABASE_URL:
        if __package__:
            from .database import connect
        else:
            from database import connect
        return connect(DATABASE_URL)
    if os.environ.get("VERCEL") and not os.environ.get("PIPFABLE_EPHEMERAL_DEMO") == "1":
        raise DatabaseConfigurationError("Configure DATABASE_URL for persistent storage.")
    path = "/tmp/pipfable.db" if os.environ.get("VERCEL") else DB_PATH
    conn = sqlite3.connect(path, timeout=15)
    conn.row_factory = sqlite3.Row
    return conn


def db():
    init_db()
    return _connect()


def init_db():
    global _schema_ready
    if _schema_ready:
        return
    with _schema_lock:
        if _schema_ready:
            return
        conn = _connect()
        try:
            _init_schema(conn)
            _schema_ready = True
        finally:
            conn.close()


def _init_schema(conn):
    c = conn.cursor()
    if DATABASE_URL:
        c.execute("SELECT pg_advisory_xact_lock(58442026)")
    c.execute("""CREATE TABLE IF NOT EXISTS users (
        username TEXT PRIMARY KEY, xp INTEGER DEFAULT 0,
        balance REAL DEFAULT 10000, streak INTEGER DEFAULT 0,
        best_streak INTEGER DEFAULT 0, total_pnl REAL DEFAULT 0,
        wins INTEGER DEFAULT 0, losses INTEGER DEFAULT 0,
        minigame_wins INTEGER DEFAULT 0, minigame_plays INTEGER DEFAULT 0,
        is_bot INTEGER DEFAULT 0, password_hash TEXT, email TEXT, trader_name TEXT, avatar TEXT, username_set INTEGER DEFAULT 1, created_at TEXT)""")
    c.execute("""CREATE TABLE IF NOT EXISTS trades (
        id INTEGER PRIMARY KEY AUTOINCREMENT, username TEXT,
        symbol TEXT, side TEXT, size REAL, entry_price REAL,
        exit_price REAL, pnl REAL DEFAULT 0, status TEXT DEFAULT 'OPEN',
        opened_at TEXT, closed_at TEXT)""")
    c.execute("""CREATE TABLE IF NOT EXISTS challenge_claims (
        username TEXT, day TEXT, challenge_id TEXT,
        PRIMARY KEY (username, day, challenge_id))""")
    c.execute("""CREATE TABLE IF NOT EXISTS quiz_attempts (
        id INTEGER PRIMARY KEY AUTOINCREMENT, username TEXT, quiz_id TEXT,
        score INTEGER, total INTEGER, xp_earned INTEGER, attempted_at TEXT)""")
    c.execute("""CREATE TABLE IF NOT EXISTS quiz_best (
        username TEXT, quiz_id TEXT, best_score INTEGER,
        PRIMARY KEY (username, quiz_id))""")
    c.execute("""CREATE TABLE IF NOT EXISTS lesson_done (
        username TEXT, lesson_id TEXT, PRIMARY KEY (username, lesson_id))""")
    c.execute("""CREATE TABLE IF NOT EXISTS user_achievements (
        username TEXT, achievement_id TEXT, earned_at TEXT,
        PRIMARY KEY (username, achievement_id))""")
    c.execute("""CREATE TABLE IF NOT EXISTS minigame_plays (
        id INTEGER PRIMARY KEY AUTOINCREMENT, username TEXT, won INTEGER,
        xp_earned INTEGER, played_at TEXT)""")
    c.execute("""CREATE TABLE IF NOT EXISTS daily_xp (
        username TEXT, day TEXT, xp INTEGER,
        PRIMARY KEY (username, day))""")
    c.execute("""CREATE TABLE IF NOT EXISTS password_resets (
        token TEXT PRIMARY KEY, username TEXT, created_at TEXT,
        expires_at TEXT, used INTEGER DEFAULT 0)""")
    # Migrate older local databases; PostgreSQL supports IF NOT EXISTS.
    columns = {"password_hash": "TEXT", "email": "TEXT", "trader_name": "TEXT",
               "avatar": "TEXT", "username_set": "INTEGER DEFAULT 1"}
    if DATABASE_URL:
        for name, kind in columns.items():
            c.execute(f"ALTER TABLE users ADD COLUMN IF NOT EXISTS {name} {kind}")
    else:
        existing = {r[1] for r in c.execute("PRAGMA table_info(users)").fetchall()}
        for name, kind in columns.items():
            if name not in existing:
                c.execute(f"ALTER TABLE users ADD COLUMN {name} {kind}")
    c.execute("CREATE UNIQUE INDEX IF NOT EXISTS idx_users_email ON users(email)")
    c.execute("CREATE TABLE IF NOT EXISTS player_sessions (token TEXT PRIMARY KEY, username TEXT, expiry REAL)")
    c.execute("CREATE TABLE IF NOT EXISTS admin_sessions (token TEXT PRIMARY KEY, expiry REAL)")
    c.execute("CREATE TABLE IF NOT EXISTS prophecy_rounds (token TEXT PRIMARY KEY, payload TEXT, expiry REAL)")
    # Existing heroes chose names under the old flow — no onboarding for them.
    c.execute("UPDATE users SET username_set=1 WHERE username_set IS NULL")
    # Leaderboard ranks real traders only: purge any legacy NPC bot accounts.
    c.execute("DELETE FROM users WHERE is_bot=1")
    conn.commit()


def store_round(token, payload):
    conn = db()
    try:
        conn.execute("DELETE FROM prophecy_rounds WHERE expiry < ?", (time.time(),))
        if payload is not None:
            conn.execute("INSERT INTO prophecy_rounds VALUES (?,?,?)", (token, json.dumps(payload), payload["expires"]))
            conn.commit()
            return None
        row = conn.execute("DELETE FROM prophecy_rounds WHERE token=? AND expiry>? RETURNING payload", (token, time.time())).fetchone()
        conn.commit()
        return json.loads(row["payload"]) if row else None
    finally:
        conn.close()


livemkt.market.round_store = store_round


def get_user(conn, username):
    row = conn.execute("SELECT * FROM users WHERE username=?", (username,)).fetchone()
    return dict(row) if row else None


EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def get_user_by_email(conn, email):
    row = conn.execute("SELECT * FROM users WHERE email=?", (email,)).fetchone()
    return dict(row) if row else None


def password_issues(pw):
    """Realm password policy: 8+ chars, mixed case, digit, special. Returns what's missing."""
    issues = []
    if not (8 <= len(pw) <= 72):
        issues.append("8–72 characters")
    if not any(ch.islower() for ch in pw):
        issues.append("a lowercase letter (a–z)")
    if not any(ch.isupper() for ch in pw):
        issues.append("an UPPERCASE letter (A–Z)")
    if not any(ch.isdigit() for ch in pw):
        issues.append("a number (0–9)")
    if not any(not ch.isalnum() for ch in pw):
        issues.append("a special character (!@#…)")
    return issues


def password_error(pw):
    issues = password_issues(pw)
    return ("Password needs: " + ", ".join(issues) + ".") if issues else ""


AVATARS = ("bull", "bear", "whale", "rocket", "robot", "wizard",
           "astronaut", "diamond", "samurai", "king")
MAX_AVATAR_LEN = 300_000  # ~225 KB data-URL uploads

TABLES_WITH_USER = ("users", "trades", "challenge_claims", "quiz_attempts", "quiz_best",
                    "lesson_done", "user_achievements", "minigame_plays", "daily_xp", "password_resets", "player_sessions")


def valid_avatar(value):
    if value in AVATARS:
        return True
    if not isinstance(value, str) or len(value) > MAX_AVATAR_LEN:
        return False
    return value.startswith("data:image/") and ";base64," in value


def rename_user(conn, old, new):
    """Move an account (and all its history + live sessions) to a new username."""
    for table in TABLES_WITH_USER:
        conn.execute(f"UPDATE {table} SET username=? WHERE username=?", (new, old))


def temp_username(conn):
    for _ in range(20):
        name = "hero_" + secrets.token_hex(3)
        if not get_user(conn, name):
            return name
    raise RuntimeError("could not mint username")


def add_xp(conn, username, amount):
    """Award XP; returns (new_total, leveled_up, old_level, new_level)."""
    u = get_user(conn, username)
    if not u or amount <= 0:
        return (u["xp"] if u else 0, False, 0, 0)
    old_level = level_for_xp(u["xp"])["level"]
    new_total = u["xp"] + int(amount)
    conn.execute("UPDATE users SET xp=? WHERE username=?", (new_total, username))
    day = utc_today()
    conn.execute("INSERT INTO daily_xp (username, day, xp) VALUES (?,?,?) "
                 "ON CONFLICT(username, day) DO UPDATE SET xp=daily_xp.xp+?",
                 (username, day, int(amount), int(amount)))
    new_level = level_for_xp(new_total)["level"]
    return (new_total, new_level > old_level, old_level, new_level)


def grant_achievement(conn, username, ach_id):
    row = conn.execute("SELECT 1 FROM user_achievements WHERE username=? AND achievement_id=?",
                       (username, ach_id)).fetchone()
    if row:
        return None
    conn.execute("INSERT INTO user_achievements (username, achievement_id, earned_at) VALUES (?,?,?)",
                 (username, ach_id, utc_now_iso()))
    meta = next((a for a in ACHIEVEMENTS if a["id"] == ach_id), None)
    bonus = 0
    if meta:
        bonus = meta["xp"]
        add_xp(conn, username, bonus)
    return {"id": ach_id, "title": meta["title"] if meta else ach_id,
            "icon": meta["icon"] if meta else "🏆",
            "desc": meta["desc"] if meta else "", "bonus_xp": bonus}


def check_achievements(conn, username, _depth=0):
    """Evaluate all achievement conditions; returns list of newly unlocked."""
    u = get_user(conn, username)
    if not u or u.get("is_bot"):
        return []
    unlocked = []
    level = level_for_xp(u["xp"])["level"]
    trades_opened = conn.execute("SELECT COUNT(*) n FROM trades WHERE username=?", (username,)).fetchone()["n"]
    wins = u["wins"] or 0
    best = u["best_streak"] or 0

    def maybe(cond, ach_id):
        if cond:
            g = grant_achievement(conn, username, ach_id)
            if g:
                unlocked.append(g)

    maybe(trades_opened >= 1, "first_trade")
    maybe(wins >= 1, "first_win")
    maybe(best >= 3, "streak_3")
    maybe(best >= 5, "streak_5")
    maybe(best >= 10, "streak_10")
    maybe(level >= 5, "tier_apprentice")
    maybe(level >= 10, "tier_trader")
    maybe(level >= 20, "tier_strategist")
    for quiz_id, ach in (("liquidity", "liq_master"), ("bos", "bos_master"), ("orderblock", "ob_master")):
        b = conn.execute("SELECT best_score FROM quiz_best WHERE username=? AND quiz_id=?", (username, quiz_id)).fetchone()
        maybe(b and b["best_score"] >= 5, ach)
    n_lessons = conn.execute("SELECT COUNT(*) n FROM lesson_done WHERE username=?", (username,)).fetchone()["n"]
    maybe(n_lessons >= len(LESSONS), "scholar")
    maybe((u["minigame_wins"] or 0) >= 10, "prophet")
    n_claims = conn.execute("SELECT COUNT(*) n FROM challenge_claims WHERE username=? AND day=?", (username, utc_today())).fetchone()["n"]
    maybe(n_claims >= len(CHALLENGES), "grinder")
    maybe((u["total_pnl"] or 0) >= 1000, "money_maker")
    if unlocked and _depth < 3:
        # Bonus XP from unlocks may itself cross a tier threshold — re-scan.
        unlocked += check_achievements(conn, username, _depth + 1)
    return unlocked


def challenge_status(conn, username):
    """Return today's challenges with live completion state for a user."""
    day = utc_today()
    claimed = {r["challenge_id"] for r in
               conn.execute("SELECT challenge_id FROM challenge_claims WHERE username=? AND day=?", (username, day))}
    has_quiz = conn.execute(
        "SELECT 1 FROM quiz_attempts WHERE username=? AND substr(attempted_at,1,10)=? LIMIT 1", (username, day)).fetchone()
    has_seer = conn.execute(
        "SELECT 1 FROM minigame_plays WHERE username=? AND won=1 AND substr(played_at,1,10)=? LIMIT 1", (username, day)).fetchone()
    has_trade = conn.execute(
        "SELECT 1 FROM trades WHERE username=? AND status='CLOSED' AND substr(closed_at,1,10)=? LIMIT 1", (username, day)).fetchone()
    done_map = {"daily_login": True, "quiz_scholar": bool(has_quiz),
                "candle_seer": bool(has_seer), "pit_trader": bool(has_trade)}
    out = []
    for ch in CHALLENGES:
        cid = ch["id"]
        state = "claimed" if cid in claimed else ("claimable" if done_map.get(cid) else "locked")
        out.append({**ch, "state": state, "day": day})
    return out


def live_quote_or_none(symbol):
    """Best-effort live quote (used for display paths that must never 500)."""
    try:
        return livemkt.market.get_quote(symbol)
    except livemkt.MarketOffline:
        return None


# ----------------------------------------------------------------------------
# Player sessions (signup / login). Tokens are stored in the configured database.
# ----------------------------------------------------------------------------
SESSION_TTL = 30 * 24 * 3600  # 30 days


def hash_password(pw):
    salt = secrets.token_hex(16)
    dk = hashlib.pbkdf2_hmac("sha256", pw.encode(), salt.encode(), 200_000).hex()
    return f"{salt}${dk}"


def verify_password(pw, stored):
    try:
        salt, want = (stored or "").split("$", 1)
        got = hashlib.pbkdf2_hmac("sha256", pw.encode(), salt.encode(), 200_000).hex()
        return secrets.compare_digest(got, want)
    except Exception:
        return False


def new_session(username, conn=None):
    own = conn is None
    conn = conn or db()
    try:
        tok = secrets.token_hex(24)
        conn.execute("DELETE FROM player_sessions WHERE expiry < ?", (time.time(),))
        conn.execute("INSERT INTO player_sessions VALUES (?,?,?)", (tok, username, time.time() + SESSION_TTL))
        conn.commit()
        return tok
    finally:
        if own:
            conn.close()


def session_user(token):
    if not token:
        return None
    conn = db()
    try:
        row = conn.execute("SELECT username FROM player_sessions WHERE token=? AND expiry>?", (token, time.time())).fetchone()
        return row["username"] if row else None
    finally:
        conn.close()


# ----------------------------------------------------------------------------
# Password reset (forgot-password flow). Email via stdlib smtplib — no new deps.
# Configure with env: PIPFABLE_SMTP_USER + PIPFABLE_SMTP_PASS (Gmail app
# password), optional PIPFABLE_SMTP_HOST/PORT/FROM and PIPFABLE_BASE_URL.
# Without SMTP configured, reset links print to the server console (dev mode).
# ----------------------------------------------------------------------------
RESET_TTL = 30 * 60  # reset links live 30 minutes, single use
RESET_MAX_PER_HOUR = 3  # per account, anti-spam (silently capped)


def _smtp_config():
    user = os.environ.get("PIPFABLE_SMTP_USER", "")
    pw = os.environ.get("PIPFABLE_SMTP_PASS", "")
    if not user or not pw:
        return None
    return {"host": os.environ.get("PIPFABLE_SMTP_HOST", "smtp.gmail.com"),
            "port": int(os.environ.get("PIPFABLE_SMTP_PORT", "587") or 587),
            "user": user, "password": pw,
            "from": os.environ.get("PIPFABLE_FROM", user)}


def send_reset_email(to_email, trader_name, link):
    """Send the reset link. Returns (sent, note). Never raises."""
    cfg = _smtp_config()
    if not cfg:
        print("[reset] SMTP not configured", flush=True)
        return False, "dev-link-printed"
    try:
        msg = EmailMessage()
        msg["From"] = f"PipFable <{cfg['from']}>"
        msg["To"] = to_email
        msg["Subject"] = "Reset your PipFable password"
        msg.set_content(
            f"Hi {trader_name},\n\nSomeone (hopefully you) asked to reset your PipFable password.\n"
            f"Pick a new one here — this link expires in 30 minutes and works once:\n\n{link}\n\n"
            "Didn't ask for this? Ignore this email — your password stays as it is.\n\n— The PipFable realm")
        with smtplib.SMTP(cfg["host"], cfg["port"], timeout=20) as s:
            s.starttls()
            s.login(cfg["user"], cfg["password"])
            s.send_message(msg)
        return True, "sent"
    except Exception as e:
        print(f"[reset] SMTP send failed for {to_email}: {e}", flush=True)
        return False, "smtp-failed"


# ----------------------------------------------------------------------------
# HTTP handler
# ----------------------------------------------------------------------------
class Handler(BaseHTTPRequestHandler):
    server_version = "PipFable/1.1"

    # -- helpers ------------------------------------------------------------
    def _json(self, obj, status=200):
        body = json.dumps(obj).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Access-Control-Allow-Origin", "*")
        self.end_headers()
        self.wfile.write(body)

    def _ok(self, **kw):
        self._json({"ok": True, **kw})

    def _err(self, msg, status=400):
        self._json({"ok": False, "error": msg}, status=status)

    def _body(self):
        try:
            length = int(self.headers.get("Content-Length", 0) or 0)
        except ValueError:
            length = 0
        if length <= 0:
            return {}
        try:
            return json.loads(self.rfile.read(length).decode() or "{}")
        except Exception:
            return {}

    def log_message(self, fmt, *args):  # quieter logs
        print(f"[{datetime.datetime.now().strftime('%H:%M:%S')}] {self.command} {self.path}")

    # -- routing ------------------------------------------------------------
    def do_GET(self):
        parsed = urllib.parse.urlparse(self.path)
        path = parsed.path
        qs = urllib.parse.parse_qs(parsed.query)
        try:
            if path == "/api/health":
                return self._ok(status="online", time=utc_now_iso(), version=VERSION)
            if path == "/api/symbols":
                return self._ok(symbols=livemkt.describe_symbols())
            if path == "/api/prices":
                try:
                    snap = livemkt.market.snapshot()
                except livemkt.MarketOffline as e:
                    return self._err(str(e), status=503)
                return self._ok(prices=snap["prices"], live=snap["live"],
                                server_time=utc_now_iso())
            if path == "/api/candles":
                symbol = qs.get("symbol", ["BTC/USD"])[0]
                try:
                    count = int(qs.get("count", ["40"])[0] or 40)
                except ValueError:
                    count = 40
                if symbol not in livemkt.SYMBOLS:
                    symbol = "BTC/USD"
                try:
                    return self._ok(**livemkt.market.chart(symbol, count))
                except livemkt.MarketOffline as e:
                    return self._err(str(e), status=503)
            if path == "/api/prophecy/new":
                try:
                    return self._ok(**livemkt.market.new_prophecy_round(
                        qs.get("symbol", ["BTC/USD"])[0]))
                except livemkt.MarketOffline as e:
                    return self._err(str(e), status=503)
            if path == "/api/lessons":
                return self._ok(lessons=LESSONS)
            if path == "/api/quizzes":
                public = [{k: v for k, v in q.items() if k != "questions"} |
                          {"count": len(q["questions"]),
                           "questions": [{"q": x["q"], "options": x["options"]} for x in q["questions"]]}
                          for q in QUIZZES]
                return self._ok(quizzes=public)
            if path == "/api/achievements":
                return self._ok(achievements=ACHIEVEMENTS)
            if path == "/api/auth/me":
                return self.api_auth_me()
            if path == "/api/profile":
                return self.api_profile_get()
            if path == "/api/profile/check-username":
                return self.api_profile_check_username(qs.get("username", [""])[0])
            if path == "/api/state":
                return self.api_state()
            if path == "/api/trades":
                return self.api_trades()
            if path == "/api/journal":
                return self.api_trades(closed_only=True,
                                       limit=int(qs.get("limit", ["100"])[0] or 100))
            if path == "/api/challenges":
                return self.api_challenges()
            if path == "/api/leaderboard":
                return self.api_leaderboard()
            if path.startswith("/api/admin/"):
                adminapi.handle(self, "GET", path, qs, None)
                return
            return self.serve_static(path)
        except Exception as e:  # never leak a stack trace to the client
            traceback.print_exc()
            return self._err(str(e) if isinstance(e, DatabaseConfigurationError) else "Internal server error.", status=503 if isinstance(e, DatabaseConfigurationError) else 500)

    def do_POST(self):
        parsed = urllib.parse.urlparse(self.path)
        path = parsed.path
        data = self._body()
        try:
            if path == "/api/auth/signup":
                return self.api_auth_signup(data)
            if path == "/api/auth/login":
                return self.api_auth_login(data)
            if path == "/api/auth/logout":
                return self.api_auth_logout()
            if path == "/api/auth/forgot":
                return self.api_auth_forgot(data)
            if path == "/api/auth/reset":
                return self.api_auth_reset(data)
            if path == "/api/profile/onboarding":
                return self.api_profile_onboarding(data)
            if path == "/api/profile/update":
                return self.api_profile_update(data)
            if path == "/api/profile/password":
                return self.api_profile_password(data)
            if path == "/api/lesson/complete":
                return self.api_lesson_complete(data)
            if path == "/api/quiz/submit":
                return self.api_quiz_submit(data)
            if path == "/api/minigame":
                return self.api_minigame(data)
            if path == "/api/prophecy/guess":
                return self.api_prophecy_guess(data)
            if path == "/api/trade/open":
                return self.api_trade_open(data)
            if path == "/api/trade/close":
                return self.api_trade_close(data)
            if path == "/api/challenges/claim":
                return self.api_challenge_claim(data)
            if path.startswith("/api/admin/"):
                adminapi.handle(self, "POST", path, {}, data)
                return
            return self._err("Unknown endpoint", status=404)
        except Exception as e:
            traceback.print_exc()
            return self._err(str(e) if isinstance(e, DatabaseConfigurationError) else "Internal server error.", status=503 if isinstance(e, DatabaseConfigurationError) else 500)

    def do_OPTIONS(self):
        self.send_response(204)
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")
        self.end_headers()

    # -- static files -------------------------------------------------------
    def serve_static(self, path):
        if path in ("/", "/index.html"):
            fpath = os.path.join(FRONTEND_DIR, "index.html")
        else:
            rel = urllib.parse.unquote(path.lstrip("/"))
            fpath = os.path.normpath(os.path.join(FRONTEND_DIR, rel))
            if os.path.commonpath([FRONTEND_DIR, fpath]) != FRONTEND_DIR or not os.path.isfile(fpath):
                fpath = os.path.join(FRONTEND_DIR, "index.html")
        ctype, _ = mimetypes.guess_type(fpath)
        try:
            with open(fpath, "rb") as f:
                body = f.read()
        except FileNotFoundError:
            return self._err("Not found", status=404)
        self.send_response(200)
        self.send_header("Content-Type", ctype or "application/octet-stream")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    # -- API: account / state ----------------------------------------------
    def _authed_username(self):
        return session_user(self.headers.get("X-Session-Token", ""))

    @staticmethod
    def _valid_username(username):
        return (2 <= len(username) <= 16) and username.replace("_", "").replace("-", "").isalnum()

    @staticmethod
    def _valid_trader_name(name):
        return (2 <= len(name) <= 40 and sum(ch.isalpha() for ch in name) >= 2
                and all(ch.isalpha() or ch in " '-." for ch in name))

    def api_auth_signup(self, data):
        trader_name = (data.get("trader_name") or data.get("username") or "").strip()
        email = (data.get("email") or "").strip().lower()
        password = data.get("password") or ""
        if not self._valid_trader_name(trader_name):
            return self._err("Enter your real name (letters, 2–40 chars).")
        if len(email) > 254 or not EMAIL_RE.match(email):
            return self._err("Enter a valid email address.")
        pw_err = password_error(password)
        if pw_err:
            return self._err(pw_err)
        conn = db()
        try:
            if get_user_by_email(conn, email):
                return self._err("That email is already registered — try logging in instead.")
            username = temp_username(conn)
            conn.execute("INSERT INTO users (username, trader_name, email, xp, balance, password_hash, username_set, created_at) VALUES (?,?,?,?,?,?,?,?)",
                         (username, trader_name, email, 0, STARTING_BALANCE, hash_password(password), 0, utc_now_iso()))
            conn.commit()
            return self._ok(username=username, trader_name=trader_name, token=new_session(username, conn),
                            fresh=True, need_onboarding=True)
        finally:
            conn.close()

    def api_auth_login(self, data):
        ident = (data.get("username") or "").strip()
        password = data.get("password") or ""
        conn = db()
        try:
            u = get_user(conn, ident) or get_user_by_email(conn, ident.lower())
            if not u or u.get("is_bot"):
                return self._err("No trader found with that name or email. Sign up to join the realm!", status=404)
            username = u["username"]
            if not u.get("password_hash"):
                # Legacy account from before passwords: first login claims it.
                pw_err = password_error(password)
                if pw_err:
                    return self._err("This name predates passwords — " + pw_err[0].lower() + pw_err[1:])
                conn.execute("UPDATE users SET password_hash=? WHERE username=?",
                             (hash_password(password), username))
                conn.commit()
            elif not verify_password(password, u["password_hash"]):
                return self._err("Wrong password.", status=403)
            return self._ok(username=username, trader_name=u.get("trader_name") or username,
                            token=new_session(username, conn), fresh=False,
                            need_onboarding=not u.get("username_set"))
        finally:
            conn.close()

    def api_auth_forgot(self, data):
        """Request a reset link. Always ok:true — never reveal if email exists."""
        email = (data.get("email") or "").strip().lower()
        conn = db()
        try:
            u = get_user_by_email(conn, email) if email else None
            if u and not u.get("is_bot"):
                now = time.time()
                hour_ago = datetime.datetime.fromtimestamp(
                    now - 3600, datetime.timezone.utc).isoformat()
                recent = conn.execute(
                    "SELECT COUNT(*) FROM password_resets WHERE username=? AND created_at>?",
                    (u["username"], hour_ago)).fetchone()[0]
                if recent < RESET_MAX_PER_HOUR:
                    token = secrets.token_urlsafe(32)
                    exp = datetime.datetime.fromtimestamp(
                        now + RESET_TTL, datetime.timezone.utc).isoformat()
                    conn.execute(
                        "INSERT INTO password_resets (token, username, created_at, expires_at)"
                        " VALUES (?,?,?,?)", (token, u["username"], utc_now_iso(), exp))
                    conn.commit()
                    base = os.environ.get("PIPFABLE_BASE_URL", "https://" + os.environ["VERCEL_PROJECT_PRODUCTION_URL"] if os.environ.get("VERCEL_PROJECT_PRODUCTION_URL") else "http://localhost:8000").rstrip("/")
                    send_reset_email(email, u.get("trader_name") or u["username"],
                                     f"{base}/reset.html?token={token}")
            conn.execute("DELETE FROM password_resets WHERE expires_at < ?", (utc_now_iso(),))
            conn.commit()
        finally:
            conn.close()
        return self._ok()

    def api_auth_reset(self, data):
        token = (data.get("token") or "").strip()
        new = data.get("new_password") or ""
        err = password_error(new)
        if err:
            return self._err(err)
        conn = db()
        try:
            row = conn.execute(
                "SELECT username, expires_at, used FROM password_resets WHERE token=?",
                (token,)).fetchone()
            if not row or row["used"] or (row["expires_at"] or "") < utc_now_iso():
                return self._err("This reset link is invalid, expired, or already used. "
                                 "Request a fresh one.", status=403)
            conn.execute("UPDATE users SET password_hash=? WHERE username=?",
                         (hash_password(new), row["username"]))
            conn.execute("UPDATE password_resets SET used=1 WHERE token=?", (token,))
            conn.commit()
            conn.execute("DELETE FROM player_sessions WHERE username=?", (row["username"],))
            conn.commit()
            return self._ok()
        finally:
            conn.close()

    def api_auth_logout(self):
        conn = db()
        try:
            conn.execute("DELETE FROM player_sessions WHERE token=?", (self.headers.get("X-Session-Token", ""),))
            conn.commit()
            return self._ok()
        finally:
            conn.close()

    def api_auth_me(self):
        username = self._authed_username()
        if not username:
            return self._err("Not logged in.", status=401)
        conn = db()
        try:
            u = get_user(conn, username)
        finally:
            conn.close()
        if not u:
            return self._err("Unknown user.", status=404)
        return self._ok(username=username, need_onboarding=not u.get("username_set"))

    # -- API: profile -------------------------------------------------------
    def api_profile_check_username(self, username):
        me = self._authed_username()
        if not me:
            return self._err("Session expired — please log in again.", status=401)
        username = (username or "").strip()
        if not self._valid_username(username):
            return self._ok(available=False, reason="2–16 chars: letters, numbers, _ or -.")
        conn = db()
        try:
            taken = get_user(conn, username) is not None and username != me
        finally:
            conn.close()
        return self._ok(available=not taken, reason="That username is taken." if taken else "")

    def api_profile_get(self):
        username = self._authed_username()
        if not username:
            return self._err("Session expired — please log in again.", status=401)
        conn = db()
        try:
            u = get_user(conn, username)
            if not u:
                return self._err("Unknown user.", status=404)
            lvl = level_for_xp(u["xp"])
            return self._ok(profile={
                "username": u["username"], "trader_name": u.get("trader_name") or u["username"],
                "email": u.get("email") or "", "avatar": u.get("avatar") or "bull",
                "need_onboarding": not u.get("username_set"),
                "level": lvl, "tier": tier_for_level(lvl["level"]),
                "xp": u["xp"], "created_at": u["created_at"],
            })
        finally:
            conn.close()

    def api_profile_onboarding(self, data):
        me = self._authed_username()
        if not me:
            return self._err("Session expired — please log in again.", status=401)
        username = (data.get("username") or "").strip()
        avatar = data.get("avatar") or "bull"
        if not self._valid_username(username):
            return self._err("Username must be 2–16 chars: letters, numbers, _ or -.")
        if not valid_avatar(avatar):
            return self._err("Invalid avatar choice.")
        conn = db()
        try:
            u = get_user(conn, me)
            if not u:
                return self._err("Unknown user.", status=404)
            if u.get("username_set"):
                return self._ok(username=me, already=True)  # idempotent: never trap anyone
            if username != me and get_user(conn, username):
                return self._err("That username is taken — try another.")
            if username != me:
                rename_user(conn, me, username)
            conn.execute("UPDATE users SET username_set=1, avatar=? WHERE username=?", (avatar, username))
            conn.commit()
            return self._ok(username=username)
        finally:
            conn.close()

    def api_profile_update(self, data):
        me = self._authed_username()
        if not me:
            return self._err("Session expired — please log in again.", status=401)
        conn = db()
        try:
            u = get_user(conn, me)
            if not u:
                return self._err("Unknown user.", status=404)
            username = me
            if "username" in data and (data.get("username") or "").strip() != me:
                new_name = (data.get("username") or "").strip()
                if not self._valid_username(new_name):
                    return self._err("Username must be 2–16 chars: letters, numbers, _ or -.")
                if get_user(conn, new_name):
                    return self._err("That username is taken — try another.")
                rename_user(conn, me, new_name)
                username = new_name
            sets, args = [], []
            if "trader_name" in data:
                tn = (data.get("trader_name") or "").strip()
                if not self._valid_trader_name(tn):
                    return self._err("Enter your real name (letters, 2–40 chars).")
                sets.append("trader_name=?")
                args.append(tn)
            if "email" in data:
                em = (data.get("email") or "").strip().lower()
                if len(em) > 254 or not EMAIL_RE.match(em):
                    return self._err("Enter a valid email address.")
                other = get_user_by_email(conn, em)
                if other and other["username"] != username:
                    return self._err("That email belongs to another hero.")
                sets.append("email=?")
                args.append(em)
            if "avatar" in data:
                av = data.get("avatar") or "bull"
                if not valid_avatar(av):
                    return self._err("Invalid avatar choice.")
                sets.append("avatar=?")
                args.append(av)
            if sets:
                conn.execute("UPDATE users SET %s WHERE username=?" % ", ".join(sets), (*args, username))
            conn.commit()
            return self._ok(username=username)
        finally:
            conn.close()

    def api_profile_password(self, data):
        me = self._authed_username()
        if not me:
            return self._err("Session expired — please log in again.", status=401)
        current = data.get("current") or ""
        new = data.get("new") or ""
        pw_err = password_error(new)
        if pw_err:
            return self._err(pw_err)
        conn = db()
        try:
            u = get_user(conn, me)
            if not u:
                return self._err("Unknown user.", status=404)
            if u.get("password_hash") and not verify_password(current, u["password_hash"]):
                return self._err("Current password is wrong.", status=403)
            conn.execute("UPDATE users SET password_hash=? WHERE username=?", (hash_password(new), me))
            conn.commit()
            return self._ok()
        finally:
            conn.close()

    def api_state(self):
        username = self._authed_username()
        if not username:
            return self._err("Session expired — please log in again.", status=401)
        conn = db()
        try:
            u = get_user(conn, username)
            if not u:
                return self._err("Unknown user. Please re-register.", status=404)
            lvl = level_for_xp(u["xp"])
            tier = tier_for_level(lvl["level"])
            open_tr = [dict(r) for r in conn.execute(
                "SELECT * FROM trades WHERE username=? AND status='OPEN' ORDER BY opened_at DESC", (username,))]
            for t in open_tr:
                q = live_quote_or_none(t["symbol"])
                live = q["price"] if q else t["entry_price"]
                d = 1 if t["side"] == "LONG" else -1
                t["live_price"] = live
                t["stale"] = (not q) or q.get("stale", False)
                t["unrealized"] = round((live - t["entry_price"]) / t["entry_price"] * t["size"] * d, 2)
            closed = [dict(r) for r in conn.execute(
                "SELECT * FROM trades WHERE username=? AND status='CLOSED' ORDER BY closed_at DESC LIMIT 8", (username,))]
            ach = [r["achievement_id"] for r in conn.execute(
                "SELECT achievement_id FROM user_achievements WHERE username=?", (username,))]
            lessons = [r["lesson_id"] for r in conn.execute(
                "SELECT lesson_id FROM lesson_done WHERE username=?", (username,))]
            best = {r["quiz_id"]: r["best_score"] for r in conn.execute(
                "SELECT quiz_id, best_score FROM quiz_best WHERE username=?", (username,))}
            day_row = conn.execute("SELECT xp FROM daily_xp WHERE username=? AND day=?", (username, utc_today())).fetchone()
            return self._ok(user={
                "username": u["username"], "trader_name": u.get("trader_name") or u["username"], "avatar": u.get("avatar") or "bull", "xp": u["xp"], "balance": round(u["balance"], 2),
                "streak": u["streak"], "best_streak": u["best_streak"],
                "total_pnl": round(u["total_pnl"] or 0, 2), "wins": u["wins"], "losses": u["losses"],
                "minigame_wins": u["minigame_wins"], "minigame_plays": u["minigame_plays"],
                "level": lvl, "tier": tier, "xp_today": (day_row["xp"] if day_row else 0),
                "open_trades": open_tr, "recent_closed": closed,
                "achievements": ach, "lessons_done": lessons, "quiz_best": best,
                "challenges": challenge_status(conn, username),
            })
        finally:
            conn.close()

    # -- API: lessons / quizzes / minigame ----------------------------------
    def api_lesson_complete(self, data):
        username = self._authed_username()
        if not username:
            return self._err("Session expired — please log in again.", status=401)
        lesson_id = data.get("lesson_id", "")
        lesson = next((l for l in LESSONS if l["id"] == lesson_id), None)
        if not lesson:
            return self._err("Unknown lesson.")
        conn = db()
        try:
            if not get_user(conn, username):
                return self._err("Unknown user.", status=404)
            exists = conn.execute("SELECT 1 FROM lesson_done WHERE username=? AND lesson_id=?",
                                  (username, lesson_id)).fetchone()
            if exists:
                return self._ok(already=True, xp_earned=0, achievements=[])
            conn.execute("INSERT INTO lesson_done VALUES (?,?)", (username, lesson_id))
            _, leveled, old_l, new_l = add_xp(conn, username, lesson["xp"])
            new_ach = check_achievements(conn, username)
            conn.commit()
            return self._ok(xp_earned=lesson["xp"], leveled_up=leveled,
                            old_level=old_l, new_level=new_l, achievements=new_ach)
        finally:
            conn.close()

    def api_quiz_submit(self, data):
        username = self._authed_username()
        if not username:
            return self._err("Session expired — please log in again.", status=401)
        quiz_id = data.get("quiz_id", "")
        answers = data.get("answers") or []
        quiz = next((q for q in QUIZZES if q["id"] == quiz_id), None)
        if not quiz:
            return self._err("Unknown quiz.")
        total = len(quiz["questions"])
        if len(answers) != total:
            return self._err(f"Answer all {total} questions.")
        detail, score = [], 0
        for i, qq in enumerate(quiz["questions"]):
            try:
                picked = int(answers[i])
            except (ValueError, TypeError):
                picked = -1
            correct = picked == qq["answer"]
            score += 1 if correct else 0
            detail.append({"picked": picked, "correct": qq["answer"],
                           "is_correct": correct, "why": qq["why"]})
        if data.get("preview"):
            # Dry-run grading for instant per-question feedback: no DB writes, no XP.
            return self._ok(score=score, total=total, detail=detail, preview=True)
        conn = db()
        try:
            if not get_user(conn, username):
                return self._err("Unknown user.", status=404)
            prev = conn.execute("SELECT best_score FROM quiz_best WHERE username=? AND quiz_id=?",
                                (username, quiz_id)).fetchone()
            prev_best = prev["best_score"] if prev else -1
            # Full XP while improving; small grind reward on mastered replays.
            if prev_best >= total:
                xp_gain = score * 2
            elif score > prev_best:
                xp_gain = score * 20 + (50 if score == total else 0)
            else:
                xp_gain = score * 5
            conn.execute("INSERT INTO quiz_attempts (username, quiz_id, score, total, xp_earned, attempted_at) VALUES (?,?,?,?,?,?)",
                         (username, quiz_id, score, total, xp_gain, utc_now_iso()))
            if score > prev_best:
                conn.execute("INSERT INTO quiz_best VALUES (?,?,?) ON CONFLICT(username, quiz_id) DO UPDATE SET best_score=?",
                             (username, quiz_id, score, score))
            _, leveled, old_l, new_l = add_xp(conn, username, xp_gain)
            new_ach = check_achievements(conn, username)
            conn.commit()
            return self._ok(score=score, total=total, detail=detail, xp_earned=xp_gain,
                            leveled_up=leveled, old_level=old_l, new_level=new_l,
                            achievements=new_ach, best=max(score, prev_best if prev_best >= 0 else score))
        finally:
            conn.close()

    def _record_minigame(self, conn, username, won):
        """Shared scorer for prophecy rounds. Returns reward dict."""
        xp_gain = 30 if won else 5
        conn.execute("INSERT INTO minigame_plays (username, won, xp_earned, played_at) VALUES (?,?,?,?)",
                     (username, 1 if won else 0, xp_gain, utc_now_iso()))
        conn.execute("UPDATE users SET minigame_plays=minigame_plays+1, minigame_wins=minigame_wins+? WHERE username=?",
                     (1 if won else 0, username))
        _, leveled, old_l, new_l = add_xp(conn, username, xp_gain)
        new_ach = check_achievements(conn, username)
        return {"won": won, "xp_earned": xp_gain, "leveled_up": leveled,
                "old_level": old_l, "new_level": new_l, "achievements": new_ach}

    def api_minigame(self, data):
        username = self._authed_username()
        if not username:
            return self._err("Session expired — please log in again.", status=401)
        won = bool(data.get("won"))
        conn = db()
        try:
            if not get_user(conn, username):
                return self._err("Unknown user.", status=404)
            result = self._record_minigame(conn, username, won)
            conn.commit()
            return self._ok(**result)
        finally:
            conn.close()

    def api_prophecy_guess(self, data):
        """Settle a prophecy round against the REAL hidden candle (server-side)."""
        username = self._authed_username()
        if not username:
            return self._err("Session expired — please log in again.", status=401)
        direction = (data.get("direction") or "").upper()
        if direction not in ("UP", "DOWN"):
            return self._err("Direction must be UP or DOWN.")
        try:
            verdict = livemkt.market.settle_prophecy_round(data.get("round_id", ""), direction == "UP")
        except KeyError:
            return self._err("Round expired — the spirits demand a fresh prophecy!")
        conn = db()
        try:
            if not get_user(conn, username):
                return self._err("Unknown user.", status=404)
            result = self._record_minigame(conn, username, verdict["won"])
            conn.commit()
            return self._ok(candle=verdict["candle"], symbol=verdict["symbol"], **result)
        finally:
            conn.close()

    # -- API: trading --------------------------------------------------------
    def _live_execution_price(self, symbol):
        """Real executable price, or (None, reason) if trading must be refused."""
        try:
            q = livemkt.market.get_quote(symbol)
        except livemkt.MarketOffline:
            return None, "Live market feed is unreachable — order rejected. Retry in a moment."
        if q["age"] > livemkt.MAX_TRADE_AGE:
            return None, f"Market data for {symbol} is delayed — order rejected to protect you. Retry shortly."
        return q["price"], None

    def api_trade_open(self, data):
        username = self._authed_username()
        if not username:
            return self._err("Session expired — please log in again.", status=401)
        symbol, side = data.get("symbol", ""), (data.get("side") or "").upper()
        try:
            size = float(data.get("size") or 0)
        except (ValueError, TypeError):
            size = 0
        if symbol not in livemkt.SYMBOLS:
            return self._err("Unknown symbol.")
        if side not in ("LONG", "SHORT"):
            return self._err("Side must be LONG or SHORT.")
        conn = db()
        try:
            u = get_user(conn, username)
            if not u:
                return self._err("Unknown user.", status=404)
            if size < 10:
                return self._err("Minimum position size is $10.")
            if size > u["balance"]:
                return self._err(f"Position (${size:,.0f}) exceeds balance (${u['balance']:,.0f}).")
            n_open = conn.execute("SELECT COUNT(*) n FROM trades WHERE username=? AND status='OPEN'", (username,)).fetchone()["n"]
            if n_open >= 10:
                return self._err("Max 10 open positions. Close one first.")
            entry, reason = self._live_execution_price(symbol)
            if entry is None:
                return self._err(reason, status=503)
            cur = conn.execute("INSERT INTO trades (username, symbol, side, size, entry_price, status, opened_at) VALUES (?,?,?,?,?,'OPEN',?)",
                               (username, symbol, side, size, entry, utc_now_iso()))
            new_ach = check_achievements(conn, username)
            conn.commit()
            return self._ok(trade_id=cur.lastrowid, symbol=symbol, side=side,
                            size=size, entry_price=entry, achievements=new_ach)
        finally:
            conn.close()

    def api_trade_close(self, data):
        username = self._authed_username()
        if not username:
            return self._err("Session expired — please log in again.", status=401)
        try:
            trade_id = int(data.get("trade_id") or 0)
        except (ValueError, TypeError):
            return self._err("Invalid trade id.")
        conn = db()
        try:
            u = get_user(conn, username)
            if not u:
                return self._err("Unknown user.", status=404)
            t = conn.execute("SELECT * FROM trades WHERE id=? AND username=?", (trade_id, username)).fetchone()
            if not t:
                return self._err("Trade not found.", status=404)
            if t["status"] != "OPEN":
                return self._err("Trade already closed.")
            exit_price, reason = self._live_execution_price(t["symbol"])
            if exit_price is None:
                return self._err(reason, status=503)
            d = 1 if t["side"] == "LONG" else -1
            pnl = round((exit_price - t["entry_price"]) / t["entry_price"] * t["size"] * d, 2)
            won = pnl > 0
            new_streak = (u["streak"] + 1) if won else 0
            new_best = max(u["best_streak"] or 0, new_streak)
            conn.execute("UPDATE trades SET status='CLOSED', exit_price=?, pnl=?, closed_at=? WHERE id=?",
                         (exit_price, pnl, utc_now_iso(), trade_id))
            conn.execute("UPDATE users SET balance=balance+?, total_pnl=total_pnl+?, streak=?, best_streak=?, wins=wins+?, losses=losses+? WHERE username=?",
                         (pnl, pnl, new_streak, new_best, 1 if won else 0, 0 if won else 1, username))
            xp_gain = 25 if won else 15
            _, leveled, old_l, new_l = add_xp(conn, username, xp_gain)
            new_ach = check_achievements(conn, username)
            conn.commit()
            return self._ok(trade_id=trade_id, exit_price=exit_price, pnl=pnl, won=won,
                            streak=new_streak, xp_earned=xp_gain, leveled_up=leveled,
                            old_level=old_l, new_level=new_l, achievements=new_ach)
        finally:
            conn.close()

    def api_trades(self, closed_only=False, limit=100):
        username = self._authed_username()
        if not username:
            return self._err("Session expired — please log in again.", status=401)
        conn = db()
        try:
            if closed_only:
                rows = conn.execute("SELECT * FROM trades WHERE username=? AND status='CLOSED' ORDER BY closed_at DESC LIMIT ?",
                                    (username, max(1, min(limit, 500)))).fetchall()
                return self._ok(trades=[dict(r) for r in rows])
            open_rows = conn.execute("SELECT * FROM trades WHERE username=? AND status='OPEN' ORDER BY opened_at DESC", (username,)).fetchall()
            shut_rows = conn.execute("SELECT * FROM trades WHERE username=? AND status='CLOSED' ORDER BY closed_at DESC LIMIT 50", (username,)).fetchall()
            opens = []
            for r in open_rows:
                t = dict(r)
                q = live_quote_or_none(t["symbol"])
                live = q["price"] if q else t["entry_price"]
                d = 1 if t["side"] == "LONG" else -1
                t["live_price"] = live
                t["stale"] = (not q) or q.get("stale", False)
                t["unrealized"] = round((live - t["entry_price"]) / t["entry_price"] * t["size"] * d, 2)
                opens.append(t)
            return self._ok(open=opens, closed=[dict(r) for r in shut_rows])
        finally:
            conn.close()

    # -- API: challenges / leaderboard ---------------------------------------
    def api_challenges(self):
        username = self._authed_username()
        if not username:
            return self._err("Session expired — please log in again.", status=401)
        conn = db()
        try:
            if not get_user(conn, username):
                return self._err("Unknown user.", status=404)
            return self._ok(day=utc_today(), challenges=challenge_status(conn, username))
        finally:
            conn.close()

    def api_challenge_claim(self, data):
        username = self._authed_username()
        if not username:
            return self._err("Session expired — please log in again.", status=401)
        cid = data.get("challenge_id", "")
        ch = next((c for c in CHALLENGES if c["id"] == cid), None)
        if not ch:
            return self._err("Unknown challenge.")
        conn = db()
        try:
            if not get_user(conn, username):
                return self._err("Unknown user.", status=404)
            status = {c["id"]: c["state"] for c in challenge_status(conn, username)}
            if status.get(cid) == "claimed":
                return self._err("Already claimed today.")
            if status.get(cid) != "claimable":
                return self._err("Challenge not completed yet. Finish the task first!")
            conn.execute("INSERT INTO challenge_claims VALUES (?,?,?)", (username, utc_today(), cid))
            _, leveled, old_l, new_l = add_xp(conn, username, ch["xp"])
            new_ach = check_achievements(conn, username)
            conn.commit()
            return self._ok(xp_earned=ch["xp"], leveled_up=leveled, old_level=old_l,
                            new_level=new_l, achievements=new_ach,
                            challenges=challenge_status(conn, username))
        finally:
            conn.close()

    def api_leaderboard(self):
        conn = db()
        try:
            # Real registered traders only — no bots, no fake XP.
            total = conn.execute("SELECT COUNT(*) n FROM users WHERE is_bot=0").fetchone()["n"]
            rows = conn.execute("SELECT username, xp, best_streak FROM users WHERE is_bot=0 ORDER BY xp DESC LIMIT 10").fetchall()
            board = []
            for i, r in enumerate(rows, 1):
                lvl = level_for_xp(r["xp"])
                board.append({"rank": i, "username": r["username"], "xp": r["xp"],
                              "level": lvl["level"], "tier": tier_for_level(lvl["level"])["name"],
                              "best_streak": r["best_streak"]})
            return self._ok(leaderboard=board, total_traders=total)
        finally:
            conn.close()


# ----------------------------------------------------------------------------
# Entrypoint
# ----------------------------------------------------------------------------
VERSION = "1.6.0"


def main():
    ap = argparse.ArgumentParser(description="PipFable server (stdlib only, no dependencies)")
    ap.add_argument("--port", type=int, default=int(os.environ.get("PORT", 8000)))
    ap.add_argument("--host", default="0.0.0.0")
    args = ap.parse_args()
    init_db()
    srv = ThreadingHTTPServer((args.host, args.port), Handler)
    print("=" * 60)
    print("  ⚔️  PipFable is live — with REAL market data!")
    print(f"  🌐  Open:  http://localhost:{args.port}")
    print(f"  💾  Data:  {DB_PATH}")
    print("  📡  Feeds:  Binance Vision · Kraken · Yahoo Finance")
    print("  🛑  Stop:  Ctrl+C")
    print("=" * 60)
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        print("\nGG! Server shutting down.")


if __name__ == "__main__":
    main()
