"""Thread-safe shared state between the analysis loop and the dashboard.

The runner thread writes (update_snapshot / record_signal / set_error); the Flask
request threads read (get). All access is guarded by a single lock.
"""
import threading

import config

_lock = threading.Lock()

_snapshot = {"ok": False, "error": "starting up…"}
_signals = []                 # fired-signal history, newest first
_last_signal_time = None      # pandas Timestamp of the last fired signal (cooldown)
_error = None
_status = {"running": False, "last_poll": None, "polls": 0}


def update_snapshot(snap: dict):
    """Store the latest live analysis snapshot (must be JSON-safe, no 'signal')."""
    global _snapshot, _error
    with _lock:
        _snapshot = snap
        _error = None
        _status["polls"] += 1
        _status["last_poll"] = snap.get("updated")
        _status["running"] = True


def set_error(msg: str):
    global _error
    with _lock:
        _error = msg
        _status["running"] = False


def cooldown_ok(ts) -> bool:
    """True if enough time has passed since the last fired signal."""
    with _lock:
        if _last_signal_time is None:
            return True
        return (ts - _last_signal_time).total_seconds() >= config.COOLDOWN_MIN * 60


def record_signal(sig: dict, delivery: dict):
    """Append a fired signal to history and arm the cooldown."""
    global _last_signal_time
    with _lock:
        _last_signal_time = sig["time"]
        entry = {
            "time": sig["time"].strftime("%Y-%m-%d %H:%M UTC"),
            "direction": sig["direction"],
            "entry": round(sig["entry"], 3),
            "sl1": round(sig["sl1"], 3),
            "sl2": round(sig["sl2"], 3),
            "tp1": round(sig["tp1"], 3),
            "tp2": round(sig["tp2"], 3),
            "conf": sig["conf"],
            "tp_prob": sig["tp_prob"],
            "rsi": round(sig["rsi"], 1),
            "adx": round(sig["adx"], 1),
            "tf_agree": sig["tf_agree"],
            "news": sig["news"],
            "delivery": delivery,
        }
        _signals.insert(0, entry)
        del _signals[20:]   # keep last 20


def get() -> dict:
    """Snapshot of everything the dashboard needs (JSON-safe copy)."""
    with _lock:
        return {
            "snapshot": dict(_snapshot),
            "signals": list(_signals),
            "error": _error,
            "status": dict(_status),
        }
