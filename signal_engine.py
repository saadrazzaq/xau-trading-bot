"""
Signal engine — direct port of the decision logic in Scalp Pro XAUUSD v7.5.

Pine -> Python mapping:
  • UT Bot flip            -> raw_long / raw_short
  • Session + EMA + RSI + MACD filters
  • Trend-following path    (long_ok_trend / short_ok_trend)
  • Scalp scoring path      (>= 3 of 5 conditions)
  • News spike / drift + scheduled-news windows  -> suppression
  • Multi-TF agreement      (trend_d / trend_4h / trend_1h, extended to HIGHER_TFS)
  • Dashboard quality score -> confidence %

`analyze(ind)` evaluates the latest CLOSED bar and ALWAYS returns a rich live
snapshot (every field shown on the dashboard). When a tradeable signal fires it
also fills `snapshot["signal"]` with a ready-to-format dict; otherwise None.

This function is STATELESS — cooldown / per-bar dedup is enforced by the runner.
`check(ind)` is kept as a thin wrapper returning just the fired signal.
"""
from __future__ import annotations

import time

import numpy as np

import config
import data_feed

_htf_cache = {"t": 0.0, "data": None}   # higher-TF trend cache (wall-clock TTL)


# ── Sessions (UTC hours, mirrors Pine) ─────────────────────────────────────
def _sessions(hour: int):
    in_london = 7 <= hour < 12
    in_newyork = 12 <= hour < 20
    in_session = in_london or in_newyork
    name = "LONDON" if in_london else "NEW YORK" if in_newyork else "ASIAN"
    return in_session, name


# ── Scheduled news windows (Pine in_news_w1/2/3) ────────────────────────────
def _scheduled_news(hour: int, minute: int) -> bool:
    w1 = hour == 12 and 25 <= minute <= 45          # NFP / CPI
    w2 = hour == 18 or (hour == 19 and minute <= 30)  # FOMC
    w3 = hour == 8 and 25 <= minute <= 35           # ECB / BOE
    return w1 or w2 or w3


# ── Multi-timeframe trend (trend_d / trend_4h / trend_1h, + M15) ────────────
def _tf_trend(timeframe: str) -> int:
    """+1 if price is above its trend EMA on this timeframe, else -1.

    Daily uses EMA200 (Pine trend_d); intraday TFs use EMA50 (Pine trend_4h/1h)."""
    import indicators
    if timeframe == "D1":
        need, length = config.EMA_TREND_D + 20, config.EMA_TREND_D
    else:
        need, length = 120, config.EMA_SLOW
    bars = data_feed.get_bars(timeframe, need)
    trend_ema = indicators.ema(bars["close"], length)
    return 1 if bars["close"].iloc[-1] > trend_ema.iloc[-1] else -1


def _higher_tf_trends() -> dict:
    """Trend per HIGHER_TFS timeframe, cached for 60s to avoid hammering the feed."""
    now = time.time()
    if _htf_cache["data"] is not None and now - _htf_cache["t"] < 60:
        return _htf_cache["data"]
    trends = {tf: _tf_trend(tf) for tf in config.HIGHER_TFS}
    _htf_cache.update(t=now, data=trends)
    return trends


# ── Prediction (next-bar normalised drift from a short linear fit) ──────────
def _prediction(closes: np.ndarray, n: int = 10) -> float:
    seg = closes[-n:]
    if len(seg) < 2:
        return 0.0
    x = np.arange(len(seg))
    slope = np.polyfit(x, seg, 1)[0]      # price change per bar
    return float(slope / seg[-1])         # normalised (≈ fractional return/bar)


# ── Main entry point ────────────────────────────────────────────────────────
def analyze(ind):
    """Evaluate the latest closed bar. Returns the live snapshot dict (always)."""
    if len(ind) < 50:
        return {"ok": False, "error": "warming up (need >= 50 bars)"}

    cur = ind.iloc[-1]
    prev = ind.iloc[-2]
    ts = ind.index[-1]
    hour, minute = ts.hour, ts.minute

    close = float(cur["close"])
    rsi_val = float(cur["rsi"])
    adx_val = float(cur["adx"])
    atr14 = float(cur["atr14"])
    macd_bull = bool(cur["macd_bull"])

    # ── UT Bot flip ──
    raw_long = bool(cur["ut_buy"] and not prev["ut_buy"])
    raw_short = bool((not cur["ut_buy"]) and prev["ut_buy"])

    # ── Filters ──
    ema_bull = close > cur["ema50"]
    ema_bear = close < cur["ema50"]
    rsi_ok = config.RSI_OK_LOW <= rsi_val <= config.RSI_OK_HIGH
    ema_cross_bull = cur["ema9"] > cur["ema21"]
    ema_cross_bear = cur["ema9"] < cur["ema21"]

    in_session, sess_name = _sessions(hour)

    # ── Multi-TF trends ──
    trends = _higher_tf_trends()
    trend_4h = trends.get("H4", 0)
    total_tf = len(trends)
    bull_cnt = sum(1 for v in trends.values() if v > 0)
    bull_pct = round(bull_cnt / total_tf * 100) if total_tf else 50

    # ── Trend + scalp eligibility (no cooldown — runner owns that) ──
    long_ok_trend = in_session and trend_4h > 0 and ema_bull and rsi_ok and macd_bull
    short_ok_trend = in_session and trend_4h < 0 and ema_bear and rsi_ok and not macd_bull
    scalp_bull = int(in_session) + int(rsi_ok) + int(macd_bull) + int(ema_cross_bull) + int(ema_bull)
    scalp_bear = int(in_session) + int(rsi_ok) + int(not macd_bull) + int(ema_cross_bear) + int(ema_bear)
    long_ok = long_ok_trend or scalp_bull >= 3
    short_ok = short_ok_trend or scalp_bear >= 3

    # ── News suppression ──
    candle_range = float(cur["high"] - cur["low"])
    move_3bar = abs(close - float(ind["close"].iloc[-4])) if len(ind) >= 4 else 0.0
    is_spike = candle_range > atr14 * config.NEWS_SPIKE_ATR
    is_drift = move_3bar > atr14 * config.NEWS_DRIFT_ATR
    news_event = is_spike or is_drift
    in_sched_news = _scheduled_news(hour, minute)
    if news_event:
        news_status = "SPIKE — do not trade" if is_spike else "DRIFT — wait for calm"
    elif in_sched_news:
        news_status = "Scheduled window — caution"
    else:
        news_status = "Clear"

    session_block = config.SESSION_ONLY and not in_session

    long_sig = raw_long and long_ok and not news_event and not in_sched_news and not session_block
    short_sig = raw_short and short_ok and not news_event and not in_sched_news and not session_block

    # ── Quality score / confidence (Pine dashboard) ──
    q_bull = int(in_session) + int(trend_4h > 0) + int(ema_bull) + int(rsi_ok) + int(macd_bull)
    q_bear = int(in_session) + int(trend_4h < 0) + int(ema_bear) + int(rsi_ok) + int(not macd_bull)

    if long_sig:
        signal_status, q = "BUY", q_bull
    elif short_sig:
        signal_status, q = "SELL", q_bear
    else:
        signal_status, q = "WAIT", max(q_bull, q_bear)

    want = 1 if signal_status == "BUY" else -1 if signal_status == "SELL" else (1 if bull_pct >= 50 else -1)
    agree = sum(1 for v in trends.values() if v == want)
    confidence = round((q / 5) * 60 + (agree / max(total_tf, 1)) * 40)
    tp_prob = int(max(15, min(80, round(40 + (adx_val - 20)))))

    if bull_pct >= 65:
        sentiment = f"Bullish ({bull_pct})"
    elif bull_pct <= 35:
        sentiment = f"Bearish ({bull_pct})"
    else:
        sentiment = f"Neutral ({bull_pct})"

    # ── Live snapshot (JSON-safe; for the dashboard) ──
    snap = {
        "ok": True,
        "symbol": config.SYMBOL,
        "source": config.DATA_SOURCE,
        "updated": ts.strftime("%Y-%m-%d %H:%M:%S UTC"),
        "price": round(close, 3),
        "rsi": round(rsi_val, 1),
        "adx": round(adx_val, 1),
        "atr": round(atr14, 2),
        "macd": "BULL" if macd_bull else "BEAR",
        "ema_cross": "BULL" if ema_cross_bull else "BEAR",
        "ema50_side": "ABOVE" if ema_bull else "BELOW",
        "ut_bot": "BULL" if bool(cur["ut_buy"]) else "BEAR",
        "session": sess_name,
        "in_session": in_session,
        "trends": trends,
        "bull_pct": bull_pct,
        "tf_agree": f"{agree}/{total_tf}",
        "news": news_status,
        "news_event": news_event,
        "signal_status": signal_status,
        "confidence": confidence,
        "tp_prob": tp_prob,
        "sentiment": sentiment,
        "scalp_bull": scalp_bull,
        "scalp_bear": scalp_bear,
        "signal": None,
    }

    # ── Build the fired-signal dict (if any) ──
    if long_sig or short_sig:
        pip = config.PIP_VALUE
        sign = 1 if long_sig else -1
        snap["signal"] = {
            "symbol": config.SYMBOL,
            "direction": "BUY" if long_sig else "SELL",
            "time": ts,
            "entry": close,
            "sl1": close - sign * config.SL1_PIPS * pip, "sl1_pips": -config.SL1_PIPS,
            "sl2": close - sign * config.SL2_PIPS * pip, "sl2_pips": -config.SL2_PIPS,
            "tp1": close + sign * config.TP1_PIPS * pip, "tp1_pips": config.TP1_PIPS,
            "tp2": close + sign * config.TP2_PIPS * pip, "tp2_pips": config.TP2_PIPS,
            "conf": confidence,
            "tp_prob": tp_prob,
            "adx": adx_val,
            "rsi": rsi_val,
            "tf_agree": f"{agree}/{total_tf}",
            "prediction": _prediction(ind["close"].to_numpy(dtype=float)),
            "news": news_status,
            "sentiment": sentiment,
            "session": sess_name,
        }
    return snap


def check(ind):
    """Backwards-compatible helper: return just the fired signal dict, or None."""
    snap = analyze(ind)
    return snap.get("signal") if snap.get("ok") else None


if __name__ == "__main__":
    import indicators
    bars = data_feed.get_bars(config.TIMEFRAME, config.HISTORY_BARS)
    snap = analyze(indicators.compute(bars))
    print(snap)
    data_feed.shutdown()
