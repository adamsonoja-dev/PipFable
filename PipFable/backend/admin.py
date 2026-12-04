#!/usr/bin/env python3
"""
PipFable admin API — owner dashboard backend (stdlib only).

Auth: password login (env PIPFABLE_ADMIN, default "questmaster") returns a
random bearer token (12h, in-memory). All other /api/admin/* endpoints require
it via the X-Admin-Token header.

NOTE: fine for local / trusted-network use. If you expose PipFable to the
internet, put it behind HTTPS and set a strong PIPFABLE_ADMIN password.
"""

import os
import secrets
import time

if __package__:
    from . import market as livemkt
else:
    import market as livemkt

ADMIN_PASSWORD = os.environ.get("PIPFABLE_ADMIN", "" if os.environ.get("VERCEL") else "questmaster")
TTL = 12 * 3600


def _srv():
    """Access the running server module's shared helpers (db, xp, tiers...)."""
    import sys
    main = sys.modules.get("__main__")
    if main is not None and hasattr(main, "db") and hasattr(main, "level_for_xp"):
        return main
    if __package__:
        from . import server
    else:
        import server
    return server


def _authed(handler):
    tok = handler.headers.get("X-Admin-Token", "")
    if not tok:
        return False
    conn = _srv().db()
    try:
        return bool(conn.execute("SELECT token FROM admin_sessions WHERE token=? AND expiry>?", (tok, time.time())).fetchone())
    finally:
        conn.close()


def handle(handler, method, path, qs, data):
    """Route an /api/admin/* request. Always sends exactly one response."""
    if path == "/api/admin/login" and method == "POST":
        return _login(handler, data or {})
    if not _authed(handler):
        return handler._err("Admin authentication required.", status=401)
    if method == "GET":
        if path == "/api/admin/overview":
            return _overview(handler)
        if path == "/api/admin/users":
            return _users(handler, qs)
        if path == "/api/admin/user":
            return _user_detail(handler, qs)
        if path == "/api/admin/trades":
            return _trades(handler, qs)
        if path == "/api/admin/activity":
            return _activity(handler, qs)
        if path == "/api/admin/quizzes":
            return _quizzes(handler)
        if path == "/api/admin/system":
            return _system(handler)
    else:
        if path == "/api/admin/logout":
            conn = _srv().db()
            try:
                conn.execute("DELETE FROM admin_sessions WHERE token=?", (handler.headers.get("X-Admin-Token", ""),))
                conn.commit()
                return handler._ok()
            finally:
                conn.close()
        if path == "/api/admin/user/xp":
            return _adjust_xp(handler, data or {})
        if path == "/api/admin/user/balance":
            return _set_balance(handler, data or {})
        if path == "/api/admin/user/reset":
            return _reset_user(handler, data or {})
        if path == "/api/admin/user/delete":
            return _delete_user(handler, data or {})
        if path == "/api/admin/user/password":
            return _set_password(handler, data or {})
    return handler._err("Unknown admin endpoint", status=404)


# ---------------------------------------------------------------- auth
def _login(handler, data):
    if ADMIN_PASSWORD and (data.get("password") or "") == ADMIN_PASSWORD:
        now = time.time()
        token = secrets.token_hex(24)
        conn = _srv().db()
        try:
            conn.execute("DELETE FROM admin_sessions WHERE expiry < ?", (now,))
            conn.execute("INSERT INTO admin_sessions VALUES (?,?)", (token, now + TTL))
            conn.commit()
        finally:
            conn.close()
        return handler._ok(token=token, expires_in=TTL)
    return handler._err("Wrong password.", status=403)


# ---------------------------------------------------------------- overview
def _overview(handler):
    S = _srv()
    conn = S.db()
    try:
        one = lambda sql, args=(): conn.execute(sql, args).fetchone()
        today = S.utc_today()
        dau = one("""SELECT COUNT(DISTINCT username) n FROM (
            SELECT username FROM quiz_attempts WHERE substr(attempted_at,1,10)=?
            UNION SELECT username FROM minigame_plays WHERE substr(played_at,1,10)=?
            UNION SELECT username FROM trades WHERE substr(opened_at,1,10)=? OR substr(closed_at,1,10)=?
            UNION SELECT username FROM challenge_claims WHERE day=?)""",
            (today, today, today, today, today))["n"]
        mg = one("SELECT COUNT(*) n, COALESCE(SUM(won),0) w FROM minigame_plays")
        stats = {
            "users": one("SELECT COUNT(*) n FROM users WHERE is_bot=0")["n"],
            "total_xp": one("SELECT COALESCE(SUM(xp),0) s FROM users WHERE is_bot=0")["s"],
            "new_today": one("SELECT COUNT(*) n FROM users WHERE is_bot=0 AND substr(created_at,1,10)=?", (today,))["n"],
            "active_today": dau,
            "trades": one("SELECT COUNT(*) n FROM trades")["n"],
            "open_trades": one("SELECT COUNT(*) n FROM trades WHERE status='OPEN'")["n"],
            "volume": one("SELECT COALESCE(SUM(size),0) s FROM trades")["s"],
            "net_pnl": round(one("SELECT COALESCE(SUM(pnl),0) s FROM trades WHERE status='CLOSED'")["s"], 2),
            "quiz_attempts": one("SELECT COUNT(*) n FROM quiz_attempts")["n"],
            "prophecies": mg["n"], "prophecy_wins": mg["w"],
            "lessons_done": one("SELECT COUNT(*) n FROM lesson_done")["n"],
            "achievements": one("SELECT COUNT(*) n FROM user_achievements")["n"],
            "claims_today": one("SELECT COUNT(*) n FROM challenge_claims WHERE day=?", (today,))["n"],
        }
        signups = [dict(r) for r in conn.execute(
            "SELECT username, xp, created_at FROM users WHERE is_bot=0 ORDER BY created_at DESC LIMIT 5")]
        return handler._ok(stats=stats, recent_signups=signups)
    finally:
        conn.close()


# ---------------------------------------------------------------- users
def _users(handler, qs):
    S = _srv()
    search = ((qs.get("search") or [""])[0] or "").strip()
    try:
        limit = max(1, min(int((qs.get("limit") or ["50"])[0] or 50), 200))
        offset = max(0, int((qs.get("offset") or ["0"])[0] or 0))
    except ValueError:
        limit, offset = 50, 0
    conn = S.db()
    try:
        where, args = "is_bot=0", []
        if search:
            where += " AND username LIKE ?"
            args.append(f"%{search}%")
        total = conn.execute(f"SELECT COUNT(*) n FROM users WHERE {where}", args).fetchone()["n"]
        rows = conn.execute(f"SELECT * FROM users WHERE {where} ORDER BY xp DESC LIMIT ? OFFSET ?",
                            (*args, limit, offset)).fetchall()
        out = []
        for r in rows:
            u = dict(r)
            lvl = S.level_for_xp(u["xp"])
            out.append({"username": u["username"], "xp": u["xp"], "level": lvl["level"],
                        "tier": S.tier_for_level(lvl["level"])["name"],
                        "balance": round(u["balance"], 2), "streak": u["streak"],
                        "best_streak": u["best_streak"], "wins": u["wins"],
                        "losses": u["losses"], "total_pnl": round(u["total_pnl"] or 0, 2),
                        "created_at": u["created_at"], "email": u.get("email") or "", "trader_name": u.get("trader_name") or ""})
        return handler._ok(total=total, users=out)
    finally:
        conn.close()


def _user_detail(handler, qs):
    S = _srv()
    username = ((qs.get("username") or [""])[0] or "").strip()
    conn = S.db()
    try:
        u = S.get_user(conn, username)
        if not u or u.get("is_bot"):
            return handler._err("User not found.", status=404)
        lvl = S.level_for_xp(u["xp"])
        trades = [dict(r) for r in conn.execute(
            "SELECT * FROM trades WHERE username=? ORDER BY opened_at DESC LIMIT 20", (username,))]
        quizzes = [dict(r) for r in conn.execute(
            "SELECT * FROM quiz_attempts WHERE username=? ORDER BY attempted_at DESC LIMIT 20", (username,))]
        best = {r["quiz_id"]: r["best_score"] for r in conn.execute(
            "SELECT quiz_id, best_score FROM quiz_best WHERE username=?", (username,))}
        ach = [r["achievement_id"] for r in conn.execute(
            "SELECT achievement_id FROM user_achievements WHERE username=?", (username,))]
        lessons = [r["lesson_id"] for r in conn.execute(
            "SELECT lesson_id FROM lesson_done WHERE username=?", (username,))]
        claims = [dict(r) for r in conn.execute(
            "SELECT day, challenge_id FROM challenge_claims WHERE username=? ORDER BY day DESC LIMIT 20", (username,))]
        profile = {k: u[k] for k in ("username", "xp", "balance", "streak", "best_streak",
                                     "total_pnl", "wins", "losses", "minigame_wins",
                                     "minigame_plays", "created_at")}
        profile["level"] = lvl
        profile["tier"] = S.tier_for_level(lvl["level"])
        return handler._ok(profile=profile, trades=trades, quizzes=quizzes,
                           quiz_best=best, achievements=ach, lessons=lessons, claims=claims)
    finally:
        conn.close()


def _adjust_xp(handler, data):
    S = _srv()
    username = (data.get("username") or "").strip()
    try:
        amount = int(data.get("amount") or 0)
    except (ValueError, TypeError):
        return handler._err("Amount must be a whole number.")
    if amount == 0 or abs(amount) > 100_000:
        return handler._err("Amount must be between ±100,000 and non-zero.")
    conn = S.db()
    try:
        u = S.get_user(conn, username)
        if not u or u.get("is_bot"):
            return handler._err("User not found.", status=404)
        new_total = max(0, u["xp"] + amount)
        conn.execute("UPDATE users SET xp=? WHERE username=?", (new_total, username))
        unlocks = S.check_achievements(conn, username) if amount > 0 else []
        conn.commit()
        lvl = S.level_for_xp(new_total)
        return handler._ok(username=username, xp=new_total, level=lvl["level"],
                           tier=S.tier_for_level(lvl["level"])["name"], achievements=unlocks)
    finally:
        conn.close()


def _set_balance(handler, data):
    S = _srv()
    username = (data.get("username") or "").strip()
    try:
        balance = float(data.get("balance") or 0)
    except (ValueError, TypeError):
        return handler._err("Balance must be a number.")
    if balance < 0 or balance > 1_000_000_000:
        return handler._err("Balance must be between 0 and 1,000,000,000.")
    conn = S.db()
    try:
        if not S.get_user(conn, username):
            return handler._err("User not found.", status=404)
        conn.execute("UPDATE users SET balance=? WHERE username=?", (round(balance, 2), username))
        conn.commit()
        return handler._ok(username=username, balance=round(balance, 2))
    finally:
        conn.close()


_USER_TABLES = ("trades", "quiz_attempts", "quiz_best", "lesson_done",
                "user_achievements", "minigame_plays", "challenge_claims", "daily_xp", "password_resets", "player_sessions")


def _reset_user(handler, data):
    S = _srv()
    username = (data.get("username") or "").strip()
    conn = S.db()
    try:
        if not S.get_user(conn, username):
            return handler._err("User not found.", status=404)
        for t in _USER_TABLES:
            conn.execute(f"DELETE FROM {t} WHERE username=?", (username,))
        conn.execute("""UPDATE users SET xp=0, balance=10000, streak=0, best_streak=0,
                        total_pnl=0, wins=0, losses=0, minigame_wins=0, minigame_plays=0
                        WHERE username=?""", (username,))
        conn.commit()
        return handler._ok(username=username, reset=True)
    finally:
        conn.close()


def _delete_user(handler, data):
    S = _srv()
    username = (data.get("username") or "").strip()
    conn = S.db()
    try:
        if not S.get_user(conn, username):
            return handler._err("User not found.", status=404)
        for t in _USER_TABLES:
            conn.execute(f"DELETE FROM {t} WHERE username=?", (username,))
        conn.execute("DELETE FROM users WHERE username=?", (username,))
        conn.commit()
        return handler._ok(username=username, deleted=True)
    finally:
        conn.close()


# ---------------------------------------------------------------- trades
def _trades(handler, qs):
    S = _srv()
    status = ((qs.get("status") or ["all"])[0] or "all").lower()
    try:
        limit = max(1, min(int((qs.get("limit") or ["50"])[0] or 50), 200))
    except ValueError:
        limit = 50
    conn = S.db()
    try:
        if status == "open":
            rows = conn.execute("SELECT * FROM trades WHERE status='OPEN' ORDER BY opened_at DESC LIMIT ?", (limit,))
        elif status == "closed":
            rows = conn.execute("SELECT * FROM trades WHERE status='CLOSED' ORDER BY closed_at DESC LIMIT ?", (limit,))
        else:
            rows = conn.execute("SELECT * FROM trades ORDER BY opened_at DESC LIMIT ?", (limit,))
        return handler._ok(trades=[dict(r) for r in rows])
    finally:
        conn.close()


# ---------------------------------------------------------------- activity
def _activity(handler, qs):
    S = _srv()
    try:
        limit = max(1, min(int((qs.get("limit") or ["40"])[0] or 40), 200))
    except ValueError:
        limit = 40
    conn = S.db()
    try:
        events = []
        for r in conn.execute("SELECT username, created_at FROM users WHERE is_bot=0 ORDER BY created_at DESC LIMIT 30"):
            events.append({"ts": r["created_at"] or "", "user": r["username"],
                           "kind": "signup", "icon": "🗡️", "text": "joined the realm"})
        for r in conn.execute("SELECT username, symbol, side, size, opened_at FROM trades ORDER BY opened_at DESC LIMIT 30"):
            events.append({"ts": r["opened_at"] or "", "user": r["username"], "kind": "trade_open",
                           "icon": "🚀", "text": f"opened {r['side']} {r['size']:,.0f} {r['symbol']}"})
        for r in conn.execute("SELECT username, symbol, pnl, closed_at FROM trades WHERE status='CLOSED' ORDER BY closed_at DESC LIMIT 30"):
            events.append({"ts": r["closed_at"] or "", "user": r["username"], "kind": "trade_close",
                           "icon": "💰" if (r["pnl"] or 0) > 0 else "📉",
                           "text": f"closed {r['symbol']} {r['pnl']:+,.2f}"})
        for r in conn.execute("SELECT username, quiz_id, score, total, attempted_at FROM quiz_attempts ORDER BY attempted_at DESC LIMIT 30"):
            events.append({"ts": r["attempted_at"] or "", "user": r["username"], "kind": "quiz",
                           "icon": "📜", "text": f"scored {r['score']}/{r['total']} on {r['quiz_id']}"})
        for r in conn.execute("SELECT username, won, played_at FROM minigame_plays ORDER BY played_at DESC LIMIT 30"):
            events.append({"ts": r["played_at"] or "", "user": r["username"], "kind": "prophecy",
                           "icon": "🔮", "text": "won a prophecy" if r["won"] else "played a prophecy"})
        for r in conn.execute("SELECT username, challenge_id, day FROM challenge_claims ORDER BY day DESC LIMIT 30"):
            events.append({"ts": (r["day"] or "") + "T23:59:59", "user": r["username"], "kind": "challenge",
                           "icon": "🎁", "text": f"claimed {r['challenge_id']}"})
        events.sort(key=lambda e: e["ts"] or "", reverse=True)
        return handler._ok(activity=events[:limit])
    finally:
        conn.close()


# ---------------------------------------------------------------- quizzes
def _quizzes(handler):
    S = _srv()
    conn = S.db()
    try:
        rows = conn.execute("""SELECT quiz_id, COUNT(*) n, COUNT(DISTINCT username) takers,
            AVG(score*1.0) avg_score,
            SUM(CASE WHEN score=total THEN 1 ELSE 0 END) perfects
            FROM quiz_attempts GROUP BY quiz_id""").fetchall()
        return handler._ok(quizzes=[{"quiz_id": r["quiz_id"], "attempts": r["n"],
                                     "takers": r["takers"], "avg_score": round(r["avg_score"] or 0, 2),
                                     "perfects": r["perfects"]} for r in rows])
    finally:
        conn.close()


# ---------------------------------------------------------------- system
def _system(handler):
    S = _srv()
    feeds = {}
    for sym, cfg in livemkt.SYMBOLS.items():
        try:
            q = livemkt.market.get_quote(sym)
            feeds[sym] = {"status": "delayed" if q["stale"] else "live",
                          "price": q["price"], "change_pct": round(q["change_pct"], 3),
                          "age": round(q["age"], 1), "source": cfg["source"]}
        except livemkt.MarketOffline:
            feeds[sym] = {"status": "offline", "source": cfg["source"]}
    try:
        db_bytes = os.path.getsize(S.DB_PATH)
    except OSError:
        db_bytes = 0
    conn = S.db()
    try:
        one = lambda sql: conn.execute(sql).fetchone()[0]
        counts = {"users": one("SELECT COUNT(*) FROM users WHERE is_bot=0"),
                  "trades": one("SELECT COUNT(*) FROM trades"),
                  "quiz_attempts": one("SELECT COUNT(*) FROM quiz_attempts"),
                  "prophecies": one("SELECT COUNT(*) FROM minigame_plays")}
    finally:
        conn.close()
    return handler._ok(feeds=feeds, db_bytes=db_bytes,
                       uptime_sec=int(time.time() - S.STARTED_AT),
                       server_time=S.utc_now_iso(), counts=counts)


def _set_password(handler, data):
    """Owner rescue: set a new password for a locked-out hero (policy enforced)."""
    S = _srv()
    username = (data.get("username") or "").strip()
    new = data.get("new_password") or ""
    err = S.password_error(new)
    if err:
        return handler._err(err)
    conn = S.db()
    try:
        u = S.get_user(conn, username)
        if not u or u.get("is_bot"):
            return handler._err("No such trader.", status=404)
        conn.execute("UPDATE users SET password_hash=? WHERE username=?", (S.hash_password(new), username))
        conn.commit()
        return handler._ok(username=username)
    finally:
        conn.close()
