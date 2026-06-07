"""
Shared analysis loop used by both main.py (headless) and dashboard.py (web).

    fetch closed M1 bars -> compute indicators -> analyze
    -> publish snapshot to state -> alert if a signal fires + clears the gates.

Alerting gates: per-bar dedup, MIN_CONFIDENCE, and the cooldown in state.
"""
import time

import config
import data_feed
import indicators
import signal_engine
import state
from formatter import format_signal
from notifier import notify

_last_alert_bar = None   # timestamp of the bar we last acted on (per-bar dedup)


def step():
    """Run one fetch→analyze→publish→maybe-alert cycle. Returns the snapshot."""
    global _last_alert_bar

    bars = data_feed.get_bars(config.TIMEFRAME, config.HISTORY_BARS)
    ind = indicators.compute(bars)
    snap = signal_engine.analyze(ind)

    sig = snap.pop("signal", None)   # keep snapshot JSON-safe in state
    state.update_snapshot(snap)

    if sig is not None and sig["time"] != _last_alert_bar:
        _last_alert_bar = sig["time"]
        if sig["conf"] >= config.MIN_CONFIDENCE and state.cooldown_ok(sig["time"]):
            msg = format_signal(sig)
            delivery = notify(msg)
            state.record_signal(sig, delivery)
            stamp = sig["time"].strftime("%H:%M")
            print(f"[{stamp}] {sig['direction']} @ {sig['entry']:.3f} "
                  f"conf {sig['conf']}% -> {delivery}")
        else:
            stamp = sig["time"].strftime("%H:%M")
            print(f"[{stamp}] {sig['direction']} suppressed "
                  f"(conf {sig['conf']}% / cooldown)")
    return snap


def loop():
    """Run step() forever, polling every config.POLL_SECONDS."""
    print(f"Scalp Pro Bot — {config.SYMBOL} {config.TIMEFRAME} via {config.DATA_SOURCE}")
    print(f"Channels: {config.NOTIFY_CHANNELS} | min confidence {config.MIN_CONFIDENCE}%")
    print("Mode: ALERTS ONLY" if config.ALERTS_ONLY else "Mode: AUTO-TRADE ENABLED")

    try:
        while True:
            try:
                step()
            except KeyboardInterrupt:
                raise
            except Exception as e:
                state.set_error(str(e))
                print(f"Loop error: {e}")
                time.sleep(10)
            time.sleep(config.POLL_SECONDS)
    except KeyboardInterrupt:
        print("\nStopped by user")
    finally:
        data_feed.shutdown()
