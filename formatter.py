"""Builds the signal message matching the reference bot format."""
from datetime import datetime, timezone

def format_signal(sig: dict) -> str:
    """
    sig keys: direction, entry, sl1, sl2, tp1, tp2, conf, tp_prob,
              adx, rsi, tf_agree, prediction, news, sentiment
    """
    now = datetime.now(timezone.utc).strftime("%A, %d %b %Y | %H:%M:%S UTC")
    star = "\u2b50"
    arrow = "\U0001F4F0"
    micro = "\U0001F52C"

    d = sig["direction"].upper()
    lines = []
    lines.append(f"\U0001F4C5 {now}")
    lines.append(f"[  1] {star}  {d} {sig['symbol']}")
    lines.append(f"Entry: {sig['entry']:.3f}")
    lines.append("\u2014" * 18)
    lines.append(f"SL1: {sig['sl1']:.3f} ({sig['sl1_pips']:+d} pips)")
    lines.append(f"SL2: {sig['sl2']:.3f} ({sig['sl2_pips']:+d} pips)")
    lines.append("\u2014" * 18)
    lines.append(f"TP1: {sig['tp1']:.3f} ({sig['tp1_pips']:+d} pips)")
    lines.append(f"TP2: {sig['tp2']:.3f} ({sig['tp2_pips']:+d} pips)")
    lines.append("\u2014" * 18)
    lines.append(f"Conf: {sig['conf']}% | TP: {sig['tp_prob']}% | ADX: {sig['adx']:.1f}")
    lines.append(f"RSI: {sig['rsi']:.1f} | TFs: {sig['tf_agree']}")
    lines.append(f"Pred: {sig['prediction']:.4f}")
    lines.append("\u2014" * 18)
    lines.append(f"\U0001F4F0 News: {sig['news']}")
    lines.append(f"\U0001F610 {sig['sentiment']}")
    lines.append("\u2014" * 18)
    lines.append(f"{micro} Scalp Pro XAUUSD Bot")
    return "\n".join(lines)


if __name__ == "__main__":
    # The alert text is sent to Telegram as UTF-8 over HTTP (always fine). This
    # only matters when printing emoji to a Windows console (cp1252).
    import sys
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass

    # Demo with the values from the reference image
    demo = {
        "symbol": "XAUUSD", "direction": "SELL",
        "entry": 4446.850,
        "sl1": 4451.850, "sl1_pips": -50,
        "sl2": 4460.455, "sl2_pips": -136,
        "tp1": 4436.850, "tp1_pips": +100,
        "tp2": 4419.640, "tp2_pips": +272,
        "conf": 93, "tp_prob": 48, "adx": 27.8,
        "rsi": 32.8, "tf_agree": "4/4", "prediction": -0.0001,
        "news": "Clear", "sentiment": "Neutral (50)",
    }
    print(format_signal(demo))
