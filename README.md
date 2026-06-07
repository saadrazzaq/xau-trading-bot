# XAUUSD Signal Bot — Scalp Pro v7.5

A real-time gold signal bot that analyzes XAUUSD on M1 and sends Telegram
alerts. The decision logic is ported from the Pine v7.5 indicator
(`PineScript`): UT Bot flip + EMA/RSI/MACD filters + scalp scoring + news
suppression + multi-timeframe agreement.

## Architecture
```
data_feed.py    → live M1 OHLC, MT5 or OANDA (config.DATA_SOURCE), closed bars only
indicators.py   → EMA/RSI/ATR/MACD/ADX + UT Bot trailing stop (Wilder-smoothed, ports Pine ta.*)
signal_engine.py→ analyze(): UT Bot flip, session/EMA/RSI/MACD filters, scalp score, news, multi-TF, confidence
formatter.py    → builds the alert (Entry / SL1·SL2 / TP1·TP2 / Conf% / RSI / ADX / TFs / News)
notifier.py     → notify() fan-out to Telegram + WhatsApp (CallMeBot)
state.py        → thread-safe shared state (loop ⇄ dashboard)
runner.py       → shared loop: fetch → analyze → publish state → alert
main.py         → headless entry point (runner.loop)
dashboard.py    → live web dashboard (Flask) + background analysis loop
config.py       → data source, tokens, channels, symbol, risk + filter settings
```

## Quick start
1. `python -m venv venv` then `venv\Scripts\activate` (Win) / `source venv/bin/activate`
2. `pip install -r requirements.txt`
3. In `config.py`: set `DATA_SOURCE` + its credentials, `NOTIFY_CHANNELS`, and the
   channel creds (Telegram token/chat and/or WhatsApp phone/apikey).
4. Test pieces in isolation, then run the bot:
   - `python data_feed.py`     → prints the last 10 closed M1 bars
   - `python indicators.py`    → prints indicator columns
   - `python signal_engine.py` → prints the full live analysis snapshot
   - `python notifier.py`      → sends a test message to every configured channel
   - `python main.py`          → headless live loop (alerts only)
   - `python dashboard.py`     → live web dashboard at http://127.0.0.1:8000

## Deploy to the cloud (mobile access, 24/7)
To run it on an always-on server with a public HTTPS URL you can open on your
phone, see **[DEPLOY.md](DEPLOY.md)** — step-by-step for Render using OANDA live
data, env-var secrets, and HTTP basic-auth. Entry point: `gunicorn wsgi:app`.

## Live dashboard
`python dashboard.py` runs the analysis loop in a background thread and serves a
self-refreshing dark dashboard (`config.DASH_HOST`/`DASH_PORT`, refresh every
`DASH_REFRESH_MS`). It shows live price, RSI/ADX/MACD/EMA/UT-Bot, session,
multi-timeframe trend table, news status, the current BUY/SELL/WAIT call with
confidence/TP-prob/agreement, and a table of fired signals with per-channel
delivery status. Raw data is also exposed as JSON at `/api/state`. Alerts still
fire to your configured channels while the dashboard runs.

## Notifications (`config.NOTIFY_CHANNELS`)
List any of `"telegram"`, `"whatsapp"`. Each fired signal is sent to all of them.
- **Telegram** — see below; set `TELEGRAM_TOKEN` + `TELEGRAM_CHAT`.
- **WhatsApp (CallMeBot, free)** — add the CallMeBot number to your contacts,
  send `I allow callmebot to send me messages` on WhatsApp; it replies with your
  API key. Put your own number (with country code) in `WHATSAPP_PHONE` and the
  key in `WHATSAPP_APIKEY`. Unofficial + rate-limited — fine for personal alerts.

## Preview with no broker (`DATA_SOURCE="DEMO"`)
To see the dashboard working before wiring up a feed, run with the synthetic
backend — `$env:DATA_SOURCE="DEMO"; python dashboard.py` (PowerShell) — then open
http://127.0.0.1:8000 . It generates plausible XAUUSD-like bars that advance each
minute. **Do not trade off DEMO data** — it's random, not the market.

## Data feed choice (`config.DATA_SOURCE`)
- **`"MT5"`** — needs the MetaTrader 5 terminal installed and logged into a
  broker. Set `MT5_SYMBOL` to the exact name in Market Watch (e.g. `XAUUSD`,
  `GOLD`, `XAUUSD.m`). MT5 bar times are in **server time**, not UTC — set
  `MT5_SERVER_UTC_OFFSET` so sessions/news windows line up (many brokers = UTC+2/+3).
- **`"OANDA"`** — free practice or live account. Set `OANDA_TOKEN`,
  `OANDA_ACCOUNT`, `OANDA_ENV`. Symbol is `XAU_USD`. Times are already UTC.

## Telegram bot (free, ~5 min)
1. In Telegram, message **@BotFather** → `/newbot` → copy the **TOKEN**.
2. Message your new bot once, then open
   `https://api.telegram.org/bot<TOKEN>/getUpdates` → copy `"chat":{"id": ...}`.
3. Put both into `config.py`.

## How a signal is decided (ported from Pine v7.5)
- **Trigger:** UT Bot ATR trailing-stop flip (`raw_long` / `raw_short`).
- **Trend path:** in session + H4 trend + EMA50 side + RSI 35–65 + MACD agree.
- **Scalp path:** ≥ 3 of {in session, RSI ok, MACD, EMA9/21 cross, EMA50 side}.
- **News suppression:** candle range > 2.5×ATR (spike), 3-bar move > 3×ATR
  (drift), or a scheduled NFP/CPI/FOMC/ECB window → signal blocked.
- **Confidence:** dashboard quality score (0–5) blended with multi-TF agreement
  across `HIGHER_TFS`. Only alerts at/above `MIN_CONFIDENCE`.
- **Cooldown:** `COOLDOWN_MIN` between signals (replaces Pine's 40-bar gap).

## Notes & honest caveats
- **Alerts only.** `ALERTS_ONLY = True`; no orders are placed. Auto-trade is
  intentionally not implemented yet.
- **SL/TP** in the alert use the fixed pip levels in `config.py`
  (1 pip = $0.10 for gold). The Pine chart also draws ATR-based boxes; switch to
  ATR sizing in `signal_engine.py` if you prefer that.
- **`tp_prob` and `sentiment` are heuristics**, not backtested probabilities —
  derived from ADX and multi-TF bull%. Treat them as a rough gauge.
- Indicators converge to TradingView values once enough history is loaded
  (`HISTORY_BARS = 300`); the first bars after start may differ slightly.
