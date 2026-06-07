"""
Indicator math, ported to match TradingView Pine's `ta.*` functions.

Pine's ta.ema uses the recursive EMA (alpha = 2/(n+1)); ta.atr, ta.rsi and the
ADX family use Wilder's RMA (alpha = 1/n). We reproduce both exactly with
pandas .ewm(..., adjust=False) so values line up with the chart.

Implemented manually (no pandas-ta) to stay compatible with NumPy 2.x.

`compute(df)` returns the input frame with indicator columns appended plus the
UT Bot trailing stop / state, mirroring the Pine script's core block.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

import config


# ── Smoothing primitives ──────────────────────────────────────────────────
def ema(series: pd.Series, length: int) -> pd.Series:
    """Pine ta.ema — recursive EMA, alpha = 2/(length+1)."""
    return series.ewm(span=length, adjust=False).mean()


def rma(series: pd.Series, length: int) -> pd.Series:
    """Pine ta.rma / Wilder smoothing — alpha = 1/length."""
    return series.ewm(alpha=1.0 / length, adjust=False).mean()


# ── True range / ATR ──────────────────────────────────────────────────────
def true_range(df: pd.DataFrame) -> pd.Series:
    prev_close = df["close"].shift(1)
    tr = pd.concat(
        [
            df["high"] - df["low"],
            (df["high"] - prev_close).abs(),
            (df["low"] - prev_close).abs(),
        ],
        axis=1,
    ).max(axis=1)
    return tr


def atr(df: pd.DataFrame, length: int) -> pd.Series:
    """Pine ta.atr — RMA of true range."""
    return rma(true_range(df), length)


# ── RSI ────────────────────────────────────────────────────────────────────
def rsi(series: pd.Series, length: int) -> pd.Series:
    """Pine ta.rsi — Wilder RSI."""
    delta = series.diff()
    gain = delta.clip(lower=0.0)
    loss = (-delta).clip(lower=0.0)
    avg_gain = rma(gain, length)
    avg_loss = rma(loss, length)
    rs = avg_gain / avg_loss.replace(0.0, np.nan)
    out = 100.0 - (100.0 / (1.0 + rs))
    # When avg_loss == 0 -> RSI 100; when avg_gain == 0 -> RSI 0.
    out = out.where(avg_loss != 0.0, 100.0)
    out = out.where(avg_gain != 0.0, 0.0)
    return out


# ── MACD ───────────────────────────────────────────────────────────────────
def macd(series: pd.Series, fast: int = 12, slow: int = 26, signal: int = 9):
    """Pine ta.macd — returns (macd_line, signal_line, histogram)."""
    macd_line = ema(series, fast) - ema(series, slow)
    signal_line = ema(macd_line, signal)
    return macd_line, signal_line, macd_line - signal_line


# ── ADX (not in the Pine script, but shown in the alert message) ───────────
def adx(df: pd.DataFrame, length: int) -> pd.Series:
    """Wilder's ADX(length)."""
    up = df["high"].diff()
    down = -df["low"].diff()

    plus_dm = np.where((up > down) & (up > 0), up, 0.0)
    minus_dm = np.where((down > up) & (down > 0), down, 0.0)
    plus_dm = pd.Series(plus_dm, index=df.index)
    minus_dm = pd.Series(minus_dm, index=df.index)

    tr_rma = rma(true_range(df), length)
    plus_di = 100.0 * rma(plus_dm, length) / tr_rma.replace(0.0, np.nan)
    minus_di = 100.0 * rma(minus_dm, length) / tr_rma.replace(0.0, np.nan)

    dx = 100.0 * (plus_di - minus_di).abs() / (plus_di + minus_di).replace(0.0, np.nan)
    return rma(dx.fillna(0.0), length)


# ── UT Bot trailing stop ───────────────────────────────────────────────────
def ut_bot(df: pd.DataFrame, atr_period: int, key: float) -> pd.Series:
    """
    Port of the Pine UT Bot ATR trailing stop:

        nL  = key * ta.atr(atr_period)
        xTS := close > xTS[1] and close[1] > xTS[1] ? max(xTS[1], close - nL) :
               close < xTS[1] and close[1] < xTS[1] ? min(xTS[1], close + nL) :
               close > xTS[1] ? close - nL : close + nL

    Returns the xTS series; `ut_buy` is then `close > xTS`.
    """
    close = df["close"].to_numpy(dtype=float)
    n_loss = (key * atr(df, atr_period)).to_numpy(dtype=float)

    xts = np.zeros(len(close), dtype=float)
    prev = 0.0  # nz(xTS[1]) seeds at 0, as in Pine
    for i in range(len(close)):
        c = close[i]
        c1 = close[i - 1] if i > 0 else c
        nl = n_loss[i]
        nl = 0.0 if np.isnan(nl) else nl
        if c > prev and c1 > prev:
            v = max(prev, c - nl)
        elif c < prev and c1 < prev:
            v = min(prev, c + nl)
        elif c > prev:
            v = c - nl
        else:
            v = c + nl
        xts[i] = v
        prev = v
    return pd.Series(xts, index=df.index)


# ── One-shot bundle ────────────────────────────────────────────────────────
def compute(df: pd.DataFrame) -> pd.DataFrame:
    """Attach all indicators used by the signal engine to a copy of `df`."""
    out = df.copy()

    out["ema9"] = ema(out["close"], config.EMA_FAST)
    out["ema21"] = ema(out["close"], config.EMA_MED)
    out["ema50"] = ema(out["close"], config.EMA_SLOW)
    out["atr14"] = atr(out, config.ATR_PERIOD)
    out["rsi"] = rsi(out["close"], config.RSI_PERIOD)
    out["adx"] = adx(out, config.ADX_PERIOD)

    macd_line, signal_line, hist = macd(out["close"])
    out["macd"] = macd_line
    out["macd_signal"] = signal_line
    out["macd_bull"] = macd_line > signal_line

    out["xts"] = ut_bot(out, config.UT_ATR_PERIOD, config.UT_KEY)
    out["ut_buy"] = out["close"] > out["xts"]

    return out


if __name__ == "__main__":
    import data_feed
    bars = data_feed.get_bars(config.TIMEFRAME, config.HISTORY_BARS)
    ind = compute(bars)
    cols = ["close", "ema9", "ema21", "ema50", "atr14", "rsi", "adx",
            "macd_bull", "xts", "ut_buy"]
    print(ind[cols].tail(10).to_string())
    data_feed.shutdown()
