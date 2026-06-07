import os as _os

# Settings below read from environment variables first (so secrets live in the
# cloud host's config, never in git), falling back to the literal defaults here
# for local runs. e.g. set OANDA_TOKEN / TELEGRAM_TOKEN / DASH_PASSWORD on Render.
def _env(key, default):
    v = _os.getenv(key)
    return v if v not in (None, "") else default


# ── Bot Configuration ──
SYMBOL          = "XAUUSD"
TIMEFRAME       = _env("TIMEFRAME", "M5")      # 5-minute (env override: TIMEFRAME=M1)
HIGHER_TFS      = ["M15", "H1", "H4", "D1"]    # for multi-TF agreement

# ── Data source ──────────────────────────────────────────────
# "MT5"   = MetaTrader5 terminal (Windows, must be installed + logged in)
# "OANDA" = OANDA v20 REST API   (cross-platform, needs account + token)
# "DEMO"  = synthetic random-walk bars (no broker) — to preview the dashboard.
# Can be overridden without editing this file:  set DATA_SOURCE=DEMO  (PowerShell:
#   $env:DATA_SOURCE="DEMO") before launching.  On the cloud host set it to OANDA.
DATA_SOURCE     = _env("DATA_SOURCE", "MT5")

# MT5 settings
MT5_SYMBOL      = "XAUUSD"      # exact symbol name in your broker's Market Watch
# MT5 bar timestamps are in the broker's server time, not UTC. Set this to the
# offset (hours) of your broker server from UTC so sessions/news windows line up.
# e.g. many brokers run UTC+2 (UTC+3 in DST) -> set 2 or 3.
MT5_SERVER_UTC_OFFSET = 0

# OANDA settings (set OANDA_TOKEN / OANDA_ACCOUNT as env vars on the cloud host)
OANDA_SYMBOL    = _env("OANDA_SYMBOL", "XAU_USD")
OANDA_TOKEN     = _env("OANDA_TOKEN", "PASTE_YOUR_OANDA_TOKEN_HERE")
OANDA_ACCOUNT   = _env("OANDA_ACCOUNT", "PASTE_YOUR_OANDA_ACCOUNT_ID_HERE")
OANDA_ENV       = _env("OANDA_ENV", "practice")   # "practice" or "live"

# ── Notifications ──
# Channels to send alerts to. Any of: "telegram", "whatsapp".
# Env override: NOTIFY_CHANNELS="telegram,whatsapp"
NOTIFY_CHANNELS = [c.strip() for c in _env("NOTIFY_CHANNELS", "whatsapp").split(",") if c.strip()]

# Telegram
TELEGRAM_TOKEN  = _env("TELEGRAM_TOKEN", "PASTE_YOUR_BOT_TOKEN_HERE")
TELEGRAM_CHAT   = _env("TELEGRAM_CHAT", "PASTE_YOUR_CHAT_ID_HERE")

# WhatsApp via CallMeBot (free, unofficial).
# Setup: add +34 644 53 86 92 (or current CallMeBot number) to contacts, send
# "I allow callmebot to send me messages" on WhatsApp, then it replies with your
# API key. Put your own number (with country code) + that key here.
WHATSAPP_PHONE  = _env("WHATSAPP_PHONE", "PASTE_YOUR_NUMBER_WITH_COUNTRY_CODE")  # set via env on the host
WHATSAPP_APIKEY = _env("WHATSAPP_APIKEY", "PASTE_YOUR_CALLMEBOT_APIKEY")

# ── Signal settings (mirrors Pine v7.5) ──
RSI_PERIOD      = 14
ATR_PERIOD      = 14
ADX_PERIOD      = 14
EMA_FAST        = 9
EMA_MED         = 21
EMA_SLOW        = 50
EMA_TREND_D     = 200           # daily trend EMA
UT_ATR_PERIOD   = 10            # UT Bot ATR period
UT_KEY          = 3.0           # UT Bot key (ATR multiplier)
RR_RATIO        = 3.0
SL_ATR_MULT     = 1.0

RSI_OK_LOW      = 35            # rsi_ok band (Pine: 35..65)
RSI_OK_HIGH     = 65
DISP_ATR        = 0.8          # min displacement ATR (unused in alerts, kept for parity)
NEWS_SPIKE_ATR  = 2.5          # candle range > atr * this  -> news spike
NEWS_DRIFT_ATR  = 3.0          # 3-bar move   > atr * this  -> news drift

# Bars of history to pull on the signal timeframe (need >= 200 for EMA200 etc.)
HISTORY_BARS    = 300

# TP/SL levels (pips; gold 1 pip = $0.10, so 100 pips = $10)
TP1_PIPS        = 100
TP2_PIPS        = 272
SL1_PIPS        = 50
SL2_PIPS        = 136
PIP_VALUE       = 0.10          # $ per pip for XAUUSD

# ── Filters ──
MIN_CONFIDENCE  = 70            # only alert if confidence >= this %
SESSION_ONLY    = True          # London + NY only
COOLDOWN_MIN    = 30            # minutes between signals

# ── Loop ──
POLL_SECONDS    = int(_env("POLL_SECONDS", "10"))   # poll cadence (M5 candle = 300s)

# ── Dashboard (web UI) ──
# Cloud hosts inject the port via $PORT and need binding on 0.0.0.0.
DASH_HOST       = _env("DASH_HOST", "127.0.0.1")
DASH_PORT       = int(_env("PORT", _env("DASH_PORT", "8000")))
DASH_REFRESH_MS = int(_env("DASH_REFRESH_MS", "3000"))   # browser auto-refresh

# Public access protection. If DASH_PASSWORD is set, the dashboard requires HTTP
# basic auth (user = DASH_USER). Leave empty for no auth (local only — DO set a
# password before exposing it to the internet).
DASH_USER       = _env("DASH_USER", "admin")
DASH_PASSWORD   = _env("DASH_PASSWORD", "")

# ── Mode ──
ALERTS_ONLY     = True          # True = notify only, False = also auto-trade
