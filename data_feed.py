"""
Live M1 OHLC feed with two interchangeable backends.

Pick the backend in config.DATA_SOURCE ("MT5" or "OANDA").

Public API:
    get_bars(timeframe, count)  -> pandas.DataFrame
        Columns: open, high, low, close, volume
        Index:   tz-aware UTC DatetimeIndex
        Only CLOSED bars are returned (the still-forming candle is dropped),
        so the engine can treat the last row as a confirmed bar — matching
        Pine's `barstate.isconfirmed`.

    shutdown()  -> tidy up the backend (closes MT5 connection).

Timeframe strings used everywhere: "M1", "M15", "H1", "H4", "D1".
"""
from __future__ import annotations

import pandas as pd

import config

# ──────────────────────────────────────────────────────────────────────────
# Backend selection (import lazily so you only need the package you actually use)
# ──────────────────────────────────────────────────────────────────────────
_SOURCE = config.DATA_SOURCE.upper()


# ╔══════════════════════════════════════════════════════════════╗
# ║  MT5 backend                                                  ║
# ╚══════════════════════════════════════════════════════════════╝
_mt5 = None
_mt5_ready = False


def _mt5_init():
    global _mt5, _mt5_ready
    if _mt5_ready:
        return
    import MetaTrader5 as mt5  # noqa: N813
    _mt5 = mt5
    if not mt5.initialize():
        raise RuntimeError(f"MT5 initialize() failed: {mt5.last_error()}")
    # Make sure the symbol is available in Market Watch.
    if not mt5.symbol_select(config.MT5_SYMBOL, True):
        raise RuntimeError(f"MT5 cannot select symbol {config.MT5_SYMBOL!r}")
    _mt5_ready = True


def _mt5_tf(timeframe: str):
    mt5 = _mt5
    table = {
        "M1": mt5.TIMEFRAME_M1,
        "M5": mt5.TIMEFRAME_M5,
        "M15": mt5.TIMEFRAME_M15,
        "M30": mt5.TIMEFRAME_M30,
        "H1": mt5.TIMEFRAME_H1,
        "H4": mt5.TIMEFRAME_H4,
        "D1": mt5.TIMEFRAME_D1,
        "W1": mt5.TIMEFRAME_W1,
        "MN1": mt5.TIMEFRAME_MN1,
    }
    if timeframe not in table:
        raise ValueError(f"Unsupported timeframe for MT5: {timeframe}")
    return table[timeframe]


def _mt5_bars(timeframe: str, count: int) -> pd.DataFrame:
    _mt5_init()
    # Pull one extra: the most recent bar is still forming and gets dropped.
    rates = _mt5.copy_rates_from_pos(config.MT5_SYMBOL, _mt5_tf(timeframe), 0, count + 1)
    if rates is None or len(rates) == 0:
        raise RuntimeError(f"MT5 returned no data: {_mt5.last_error()}")

    df = pd.DataFrame(rates)
    # MT5 'time' is seconds in the broker's server time. Normalise to UTC.
    ts = pd.to_datetime(df["time"], unit="s")
    ts = ts - pd.Timedelta(hours=config.MT5_SERVER_UTC_OFFSET)
    df.index = ts.dt.tz_localize("UTC")

    df = df.rename(columns={"tick_volume": "volume"})
    df = df[["open", "high", "low", "close", "volume"]].astype(float)
    # Drop the forming candle (last row) so callers only see closed bars.
    return df.iloc[:-1]


# ╔══════════════════════════════════════════════════════════════╗
# ║  OANDA v20 backend                                            ║
# ╚══════════════════════════════════════════════════════════════╝
_oanda = None


def _oanda_client():
    global _oanda
    if _oanda is not None:
        return _oanda
    from oandapyV20 import API
    _oanda = API(access_token=config.OANDA_TOKEN, environment=config.OANDA_ENV)
    return _oanda


def _oanda_gran(timeframe: str) -> str:
    table = {
        "M1": "M1", "M5": "M5", "M15": "M15", "M30": "M30",
        "H1": "H1", "H4": "H4", "D1": "D", "W1": "W", "MN1": "M",
    }
    if timeframe not in table:
        raise ValueError(f"Unsupported timeframe for OANDA: {timeframe}")
    return table[timeframe]


def _oanda_bars(timeframe: str, count: int) -> pd.DataFrame:
    from oandapyV20.endpoints.instruments import InstrumentsCandles

    client = _oanda_client()
    # includeFirst off + count+1 so we have margin; we keep only complete candles.
    params = {
        "granularity": _oanda_gran(timeframe),
        "count": count + 1,
        "price": "M",  # midpoint OHLC
    }
    req = InstrumentsCandles(instrument=config.OANDA_SYMBOL, params=params)
    client.request(req)
    candles = req.response.get("candles", [])

    rows, times = [], []
    for c in candles:
        if not c.get("complete", False):
            continue  # skip the still-forming candle
        m = c["mid"]
        times.append(pd.to_datetime(c["time"]))
        rows.append(
            (float(m["o"]), float(m["h"]), float(m["l"]), float(m["c"]),
             float(c.get("volume", 0)))
        )
    if not rows:
        raise RuntimeError("OANDA returned no complete candles")

    df = pd.DataFrame(rows, columns=["open", "high", "low", "close", "volume"])
    idx = pd.DatetimeIndex(times)
    df.index = idx.tz_convert("UTC") if idx.tz is not None else idx.tz_localize("UTC")
    return df


# ╔══════════════════════════════════════════════════════════════╗
# ║  DEMO backend — synthetic random-walk bars, no broker needed   ║
# ╚══════════════════════════════════════════════════════════════╝
def _demo_bars(timeframe: str, count: int) -> pd.DataFrame:
    """Generate plausible XAUUSD-like OHLC so the bot/dashboard run offline.

    The walk is seeded off the current wall-clock minute so the latest bar
    advances over time (the dashboard visibly updates), while history stays
    self-consistent within a single call."""
    import numpy as np
    tf_min = {"M1": 1, "M5": 5, "M15": 15, "M30": 30,
              "H1": 60, "H4": 240, "D1": 1440}.get(timeframe, 1)

    now = pd.Timestamp.now(tz="UTC").floor("min")
    idx = pd.date_range(end=now - pd.Timedelta(minutes=tf_min), periods=count,
                        freq=f"{tf_min}min", tz="UTC")

    # Deterministic per-minute seed -> last bar moves as real time passes.
    seed = int(now.timestamp() // 60)
    rng = np.random.default_rng(seed)
    steps = rng.normal(0, 0.6 * (tf_min ** 0.5), count).cumsum()
    close = 2400.0 + steps
    openp = np.concatenate([[close[0]], close[:-1]])
    high = np.maximum(openp, close) + rng.uniform(0, 0.5, count)
    low = np.minimum(openp, close) - rng.uniform(0, 0.5, count)
    vol = rng.integers(50, 500, count).astype(float)
    return pd.DataFrame({"open": openp, "high": high, "low": low,
                         "close": close, "volume": vol}, index=idx)


# ╔══════════════════════════════════════════════════════════════╗
# ║  Public dispatch                                              ║
# ╚══════════════════════════════════════════════════════════════╝
def get_bars(timeframe: str, count: int) -> pd.DataFrame:
    """Return the last `count` CLOSED bars as a UTC-indexed OHLCV DataFrame."""
    if _SOURCE == "MT5":
        return _mt5_bars(timeframe, count)
    if _SOURCE == "OANDA":
        return _oanda_bars(timeframe, count)
    if _SOURCE == "DEMO":
        return _demo_bars(timeframe, count)
    raise ValueError(f"Unknown DATA_SOURCE {config.DATA_SOURCE!r} (use 'MT5', 'OANDA' or 'DEMO')")


def shutdown():
    if _SOURCE == "MT5" and _mt5_ready:
        _mt5.shutdown()


if __name__ == "__main__":
    # Smoke test: print the last few closed M1 bars from the configured source.
    print(f"Source: {config.DATA_SOURCE}")
    bars = get_bars(config.TIMEFRAME, 10)
    print(bars.tail())
    print(f"\nLatest closed bar (UTC): {bars.index[-1]}  close={bars['close'].iloc[-1]}")
    shutdown()
