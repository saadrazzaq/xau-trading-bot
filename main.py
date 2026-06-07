"""
Scalp Pro XAUUSD signal bot — headless entry point.

    fetch closed M1 bars -> compute indicators -> analyze
    -> alert to the configured channels (Telegram / WhatsApp).

This shares the exact analysis loop with the web dashboard (see runner.py).
For the live web UI instead, run:  python dashboard.py

Alerts only (config.ALERTS_ONLY). Polls every config.POLL_SECONDS.
"""
import runner


def run():
    runner.loop()


if __name__ == "__main__":
    run()
