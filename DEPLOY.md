# Deploying the dashboard to the cloud (mobile access, live data)

This puts the bot + dashboard on an always-on Linux host with a public HTTPS URL
you can open on your phone. Live data comes from **OANDA** (MT5 can't run on Linux
cloud hosts — see the README's data-feed section).

We'll use **Render** (simplest free/cheap option). Railway and Fly.io work the same
way using the same `Procfile`.

---

## 1. Get an OANDA API token (live data source)
1. Create an account at <https://www.oanda.com> (a **practice/demo** account is free
   and gives real market prices — perfect to start).
2. Log in → **Manage API Access** (fxTrade → "My Account" → API) → **Generate** a
   personal access token. Copy it.
3. Note your **account ID** (looks like `101-004-1234567-001`), shown in your account
   list / fxTrade.
4. Gold's instrument on OANDA is `XAU_USD` (already the default).

> Practice vs live: keep `OANDA_ENV=practice` to start. Switch to `live` (and use a
> live token/account) only when you're ready. Prices are real on both; practice just
> can't place real orders — and this bot is alerts-only anyway.

## 2. Put the code on GitHub
Render deploys from a Git repo.
```bash
cd "d:\Personal Work\xauusd-signal-bot"
git init
git add .
git commit -m "XAUUSD signal bot + dashboard"
# create an empty repo on github.com, then:
git remote add origin https://github.com/<you>/xauusd-signal-bot.git
git branch -M main
git push -u origin main
```
`.gitignore` already excludes `venv/`, `.env`, and logs, so no secrets are pushed.

## 3. Create the Render service
**Option A — Blueprint (uses `render.yaml`, easiest):**
1. <https://dashboard.render.com> → **New +** → **Blueprint**.
2. Connect your GitHub repo. Render reads `render.yaml` and pre-fills everything.
3. Fill in the secret env vars when prompted (next section), then **Apply**.

**Option B — Manual web service:**
1. **New +** → **Web Service** → connect the repo.
2. Build command: `pip install -r requirements.txt`
3. Start command: `gunicorn wsgi:app --workers 1 --threads 4 --timeout 120`
4. Health check path: `/healthz`
5. Add the env vars below.

## 4. Set environment variables (in the Render dashboard → Environment)
| Variable | Value | Notes |
|---|---|---|
| `DATA_SOURCE` | `OANDA` | live data on Linux |
| `OANDA_TOKEN` | *(your token)* | secret |
| `OANDA_ACCOUNT` | *(your account id)* | secret |
| `OANDA_ENV` | `practice` | or `live` |
| `NOTIFY_CHANNELS` | `whatsapp` | or `telegram,whatsapp` |
| `WHATSAPP_PHONE` | *(your number, e.g. +447911123456)* | with country code |
| `WHATSAPP_APIKEY` | *(CallMeBot key)* | secret |
| `TELEGRAM_TOKEN` / `TELEGRAM_CHAT` | *(if using Telegram)* | secret |
| `DASH_USER` | `admin` | login user |
| `DASH_PASSWORD` | *(a strong password)* | **required** — protects your URL |

Every secret is read by `config.py` via environment variables, so nothing sensitive
is in the code.

## 5. Open it on your phone
After the deploy finishes, Render gives you a URL like
`https://xauusd-signal-bot.onrender.com`. Open it on your phone → browser prompts for
the **username/password** you set → you see the live dashboard. Add it to your home
screen for an app-like shortcut.

The alerting loop runs server-side, so Telegram/WhatsApp alerts fire 24/7 regardless
of whether the dashboard tab is open.

---

## Important caveats (read these)
- **Free tier sleeps.** Render's *free* web service spins down after ~15 min of no
  web traffic — while asleep, **the analysis loop is paused and no alerts are sent**.
  For a real 24/7 alert bot use the **`starter` plan (~$7/mo)** (already set in
  `render.yaml`), or ping `/healthz` with an uptime monitor (this only helps a little
  and isn't reliable for alerts).
- **Keep `--workers 1`.** The analysis loop is a single background thread. Multiple
  workers = multiple loops = duplicate alerts.
- **OANDA rate limits.** The higher-timeframe trends are cached 60s; default polling
  is fine. Don't drop `POLL_SECONDS` too low.
- **Security.** Always set `DASH_PASSWORD` before exposing the URL. Without it the
  dashboard is open to anyone with the link. The `/healthz` endpoint is intentionally
  unauthenticated (no sensitive data).
- **This is alerts-only.** No orders are placed. `OANDA_ENV=live` only changes which
  price feed/account is read.
- **Not financial advice / accuracy.** `confidence`, `tp_prob`, and `sentiment` are
  heuristics; signals are mechanical. Verify before acting.

## Test locally before deploying
Simulate the cloud setup on your machine (PowerShell):
```powershell
$env:DATA_SOURCE="OANDA"
$env:OANDA_TOKEN="your-token"; $env:OANDA_ACCOUNT="your-account"
$env:DASH_PASSWORD="test123"
.\venv\Scripts\python.exe wsgi.py      # serves on http://0.0.0.0:8000
```
Open <http://127.0.0.1:8000> — it should prompt for login (admin / test123) and show
live OANDA data.
