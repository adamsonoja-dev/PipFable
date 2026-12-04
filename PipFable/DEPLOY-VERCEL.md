# PipFable on Vercel

The existing frontend and Python HTTP handler are preserved. The custom entrypoint is configured in `pyproject.toml`. Use Python preset, repository root, and default build settings. No custom start command is needed.

## Production setup

1. In Vercel, open the existing pip-fable project, Storage / Marketplace, and connect a PostgreSQL database (for example Neon). Copy the PostgreSQL connection string (prefer a pooled connection string with SSL) to the project's `DATABASE_URL` environment variable if it is not already set. Enable Production and Preview as appropriate; use a separate database for Preview if possible.
2. Set `PIPFABLE_ADMIN` to a strong unique password. No default admin password is enabled on Vercel.
3. Commit the corrected project files and push to the existing main branch. Vercel will redeploy automatically. The database tables are initialized on the first database-backed request.
4. Visit `/api/health`, the homepage, and `/api/leaderboard`, then register a test user and check login, onboarding and progress. Do not invite users until these tests pass.

Optional: `PIPFABLE_BASE_URL` (the public HTTPS URL); `PIPFABLE_SMTP_USER` and `PIPFABLE_SMTP_PASS` (SMTP credentials), with optional SMTP host/port/from. Email delivery depends on host/provider connectivity and was not tested. Without SMTP, reset emails are not sent. No reset links are logged.

`PIPFABLE_EPHEMERAL_DEMO=1` is an optional temporary demonstration mode using `/tmp` SQLite on Vercel. **Do not use for real users**; data and sessions can disappear or differ across instances. Without this flag or DATABASE_URL, database-backed endpoints deliberately return 503 rather than silently losing data; the homepage and public content can load.

## Local use

`python3 -m backend.server --port 8000` uses local SQLite by default. Python 3.10+ is recommended. For PostgreSQL, install `pip install -r requirements.txt` and set DATABASE_URL. Existing SQLite data is not automatically imported to PostgreSQL. This archive contains no existing user database.

## Verification limits

Local HTTP smoke tests used SQLite: homepage, health, lessons, leaderboard, signup, session authentication, admin login/overview, lesson completion, restart persistence, state, logout and login passed. The PostgreSQL compatibility layer and Vercel production deployment require verification against a provisioned database. External market feeds and SMTP were not verified. Existing application logic is retained; this is not a comprehensive security or concurrency audit.
