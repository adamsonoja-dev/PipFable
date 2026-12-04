#!/usr/bin/env python3
"""Seed a demo hero so testers see a lived-in realm (idempotent — safe to re-run).

Creates/refreshes user ``DemoHero`` (password ``DemoQuest1!``):
  Level 5 Apprentice · 3 lessons done · 2 quizzes passed · 2 closed wins +
  1 open trade · 2 challenges claimed · 3 badges.

Usage:
    python3 backend/seed_demo.py            # seed into backend/pipfable.db
    python3 backend/seed_demo.py --wipe     # remove DemoHero instead
"""
import os
import sqlite3
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from server import hash_password, utc_now_iso, utc_today  # noqa: E402

DB = os.path.join(os.path.dirname(os.path.abspath(__file__)), "pipfable.db")
HERO, PASSWORD = "DemoHero", "DemoQuest1!"
NOW, TODAY = utc_now_iso(), utc_today()

TABLES = ["user_achievements", "minigame_plays", "lesson_done", "quiz_best",
          "quiz_attempts", "challenge_claims", "daily_xp", "trades", "users"]


def wipe(conn):
    for t in TABLES:
        conn.execute(f"DELETE FROM {t} WHERE username=?", (HERO,))


def seed(conn):
    wipe(conn)
    conn.execute(
        "INSERT INTO users (username, xp, balance, streak, best_streak, total_pnl,"
        " wins, losses, minigame_wins, minigame_plays, password_hash, created_at)"
        " VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
        (HERO, 860, 10136.38, 2, 3, 136.38, 2, 0, 1, 2,
         hash_password(PASSWORD), NOW))
    conn.executemany(
        "INSERT INTO trades (username, symbol, side, size, entry_price, exit_price,"
        " pnl, status, opened_at, closed_at) VALUES (?,?,?,?,?,?,?,?,?,?)",
        [(HERO, "BTCUSDT", "LONG", 0.05, 67234.5, 68912.0, 83.88, "CLOSED", NOW, NOW),
         (HERO, "NVDA", "SHORT", 10, 187.40, 182.15, 52.50, "CLOSED", NOW, NOW),
         (HERO, "EURUSD", "LONG", 5000, 1.0852, None, 0, "OPEN", NOW, None)])
    conn.executemany("INSERT INTO lesson_done (username, lesson_id) VALUES (?,?)",
                     [(HERO, "candles-101"), (HERO, "liquidity-101"), (HERO, "structure-bos")])
    conn.executemany(
        "INSERT INTO quiz_best (username, quiz_id, best_score) VALUES (?,?,?)",
        [(HERO, "liquidity", 5), (HERO, "bos", 3)])
    conn.executemany(
        "INSERT INTO quiz_attempts (username, quiz_id, score, total, xp_earned, attempted_at)"
        " VALUES (?,?,?,?,?,?)",
        [(HERO, "liquidity", 5, 5, 150, NOW), (HERO, "bos", 3, 5, 60, NOW)])
    conn.executemany("INSERT INTO challenge_claims (username, day, challenge_id) VALUES (?,?,?)",
                     [(HERO, TODAY, "daily_login"), (HERO, TODAY, "quiz_scholar")])
    conn.executemany(
        "INSERT INTO user_achievements (username, achievement_id, earned_at) VALUES (?,?,?)",
        [(HERO, "first_trade", NOW), (HERO, "first_win", NOW), (HERO, "streak_3", NOW)])
    conn.execute("INSERT INTO minigame_plays (username, won, xp_earned, played_at)"
                 " VALUES (?,?,?,?)", (HERO, 1, 30, NOW))
    conn.execute("INSERT INTO daily_xp (username, day, xp) VALUES (?,?,?)", (HERO, TODAY, 120))


def main():
    conn = sqlite3.connect(DB)
    try:
        if "--wipe" in sys.argv:
            wipe(conn)
            print(f"{HERO} wiped from {DB}")
        else:
            seed(conn)
            print(f"{HERO} seeded into {DB}  (password: {PASSWORD})")
        conn.commit()
    finally:
        conn.close()


if __name__ == "__main__":
    main()
