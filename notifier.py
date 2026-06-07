"""Sends signal messages to one or more channels (Telegram, WhatsApp).

`notify(message)` fans out to every channel listed in config.NOTIFY_CHANNELS and
returns a per-channel {name: bool} result dict.
"""
import requests

import config


def send_telegram(message: str) -> bool:
    """Send a message to the configured Telegram chat."""
    url = f"https://api.telegram.org/bot{config.TELEGRAM_TOKEN}/sendMessage"
    payload = {
        "chat_id": config.TELEGRAM_CHAT,
        "text": message,
        "parse_mode": "HTML",
    }
    try:
        r = requests.post(url, json=payload, timeout=10)
        if r.status_code != 200:
            print(f"Telegram error {r.status_code}: {r.text[:200]}")
        return r.status_code == 200
    except Exception as e:
        print(f"Telegram send failed: {e}")
        return False


def send_whatsapp(message: str) -> bool:
    """Send a WhatsApp message via CallMeBot (free, unofficial).

    Uses the simple GET endpoint:
        https://api.callmebot.com/whatsapp.php?phone=...&text=...&apikey=...
    requests URL-encodes the params for us.
    """
    url = "https://api.callmebot.com/whatsapp.php"
    params = {
        "phone": config.WHATSAPP_PHONE,
        "text": message,
        "apikey": config.WHATSAPP_APIKEY,
    }
    try:
        r = requests.get(url, params=params, timeout=15)
        # CallMeBot returns 200 with an HTML body; treat non-200 as failure and
        # surface obvious credential problems in the body.
        if r.status_code != 200 or "ApiKey" in r.text and "invalid" in r.text.lower():
            print(f"WhatsApp error {r.status_code}: {r.text[:200]}")
            return False
        return True
    except Exception as e:
        print(f"WhatsApp send failed: {e}")
        return False


_CHANNELS = {
    "telegram": send_telegram,
    "whatsapp": send_whatsapp,
}


def notify(message: str) -> dict:
    """Send `message` to every channel in config.NOTIFY_CHANNELS.

    Returns {channel: success_bool}. Unknown channel names are skipped.
    """
    results = {}
    for name in config.NOTIFY_CHANNELS:
        fn = _CHANNELS.get(name.lower())
        if fn is None:
            print(f"Unknown notify channel: {name!r} (skipped)")
            continue
        results[name] = fn(message)
    return results


if __name__ == "__main__":
    out = notify("✅ Scalp Pro Bot connected — test message")
    print("Delivery:", out)
    if not out:
        print("No channels configured — set config.NOTIFY_CHANNELS")
