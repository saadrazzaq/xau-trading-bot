"""
Live web dashboard for the Scalp Pro XAUUSD bot.

Runs the shared analysis loop (runner.loop) in a background thread and serves a
self-refreshing page plus a JSON API at /api/state. Start it with:

    python dashboard.py

then open http://127.0.0.1:8000 . The dashboard shows live price, RSI/ADX/MACD/
EMA/UT-Bot, multi-timeframe agreement, news status, the current BUY/SELL/WAIT
call with confidence, and a history of fired signals. Alerts still go out to your
configured channels exactly as in headless mode.
"""
import hmac
import sys
import threading
import webbrowser
from functools import wraps

try:
    from flask import Flask, Response, jsonify, request
except ModuleNotFoundError:
    sys.exit(
        "ERROR: Flask is not installed in this Python.\n"
        "You are probably not using the project's virtual environment.\n"
        "Run it with the venv, e.g. (PowerShell, from the project folder):\n"
        "    .\\venv\\Scripts\\python.exe dashboard.py\n"
        "or install deps first:  .\\venv\\Scripts\\python.exe -m pip install -r requirements.txt"
    )

import config
import runner
import state

app = Flask(__name__)


# ── HTTP basic auth (active only when config.DASH_PASSWORD is set) ──────────
def _auth_ok(auth) -> bool:
    if not config.DASH_PASSWORD:
        return True          # no password configured -> open (local use)
    if not auth:
        return False
    user_ok = hmac.compare_digest(auth.username or "", config.DASH_USER)
    pass_ok = hmac.compare_digest(auth.password or "", config.DASH_PASSWORD)
    return user_ok and pass_ok


def require_auth(fn):
    @wraps(fn)
    def wrapper(*a, **kw):
        if not _auth_ok(request.authorization):
            return Response(
                "Authentication required.", 401,
                {"WWW-Authenticate": 'Basic realm="Scalp Pro Dashboard"'},
            )
        return fn(*a, **kw)
    return wrapper

PAGE = """<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<title>Scalp Pro XAUUSD — Live</title>
<style>
  :root { --bg:#0d0f14; --card:#161a22; --line:#262c38; --txt:#e6e9ef;
          --muted:#8b93a3; --green:#1fbf75; --red:#ff4d5e; --amber:#ffb347;
          --blue:#3b9dff; }
  * { box-sizing:border-box; }
  body { margin:0; background:var(--bg); color:var(--txt);
         font:14px/1.45 system-ui,Segoe UI,Roboto,sans-serif; }
  header { display:flex; align-items:center; gap:16px; flex-wrap:wrap;
           padding:14px 20px; border-bottom:1px solid var(--line); background:#10131a; }
  header h1 { font-size:16px; margin:0; letter-spacing:.3px; }
  .price { font-size:26px; font-weight:700; }
  .muted { color:var(--muted); }
  .dot { width:9px; height:9px; border-radius:50%; display:inline-block; margin-right:6px; }
  .wrap { padding:18px 20px; max-width:1100px; margin:0 auto; }
  .banner { padding:18px 22px; border-radius:12px; margin-bottom:18px;
            display:flex; align-items:center; justify-content:space-between; }
  .banner .call { font-size:30px; font-weight:800; letter-spacing:1px; }
  .grid { display:grid; grid-template-columns:repeat(auto-fill,minmax(150px,1fr));
          gap:12px; margin-bottom:18px; }
  .card { background:var(--card); border:1px solid var(--line); border-radius:10px; padding:12px 14px; }
  .card .k { color:var(--muted); font-size:11px; text-transform:uppercase; letter-spacing:.6px; }
  .card .v { font-size:20px; font-weight:700; margin-top:4px; }
  .pill { padding:2px 8px; border-radius:999px; font-size:12px; font-weight:700; }
  .bull { color:var(--green); } .bear { color:var(--red); } .neu { color:var(--amber); }
  .bg-bull { background:rgba(31,191,117,.16); } .bg-bear { background:rgba(255,77,94,.16); }
  .bg-neu { background:rgba(255,179,71,.16); }
  table { width:100%; border-collapse:collapse; background:var(--card);
          border:1px solid var(--line); border-radius:10px; overflow:hidden; }
  th,td { text-align:left; padding:9px 12px; border-bottom:1px solid var(--line); font-size:13px; }
  th { color:var(--muted); font-weight:600; text-transform:uppercase; font-size:11px; letter-spacing:.5px; }
  tr:last-child td { border-bottom:none; }
  h2 { font-size:13px; text-transform:uppercase; letter-spacing:.6px; color:var(--muted); margin:22px 0 10px; }
  .err { background:rgba(255,77,94,.14); border:1px solid var(--red); color:#ffd0d5;
         padding:10px 14px; border-radius:8px; margin-bottom:16px; }
  .small { font-size:12px; }
</style>
</head>
<body>
<header>
  <h1>⚡ Scalp Pro <span class="muted">XAUUSD</span></h1>
  <div class="price" id="price">—</div>
  <div class="muted small" id="updated">waiting for data…</div>
  <div style="margin-left:auto" class="small">
    <span id="conn"><span class="dot" style="background:#666"></span>connecting</span>
    &nbsp;·&nbsp; <span class="muted" id="source"></span>
  </div>
</header>
<div class="wrap">
  <div id="errbox"></div>
  <div class="banner bg-neu" id="banner">
    <div><div class="muted small">SIGNAL</div><div class="call" id="call">WAIT</div></div>
    <div style="text-align:right">
      <div class="muted small">CONFIDENCE</div><div class="call" id="conf">—</div>
    </div>
    <div style="text-align:right">
      <div class="muted small">TP PROB</div><div class="call" id="tpprob">—</div>
    </div>
    <div style="text-align:right">
      <div class="muted small">MTF AGREE</div><div class="call" id="agree">—</div>
    </div>
  </div>

  <div class="grid" id="cards"></div>

  <h2>Multi-Timeframe Trend</h2>
  <table id="mtf"><thead><tr><th>Timeframe</th><th>Trend</th></tr></thead><tbody></tbody></table>

  <h2>Fired Signals</h2>
  <table id="signals">
    <thead><tr><th>Time</th><th>Dir</th><th>Entry</th><th>SL1 / SL2</th><th>TP1 / TP2</th>
    <th>Conf</th><th>RSI</th><th>ADX</th><th>Sent</th></tr></thead>
    <tbody><tr><td colspan="9" class="muted">No signals yet.</td></tr></tbody>
  </table>
</div>

<script>
const REFRESH = %%REFRESH%%;
function cls(v){ return v==='BULL'||v==='ABOVE'||v==='BUY' ? 'bull'
                 : v==='BEAR'||v==='BELOW'||v==='SELL' ? 'bear' : 'neu'; }
function bg(v){ return v==='BUY'||v==='BULL' ? 'bg-bull'
               : v==='SELL'||v==='BEAR' ? 'bg-bear' : 'bg-neu'; }

async function tick(){
  let d; try { d = await (await fetch('/api/state')).json(); }
  catch(e){ document.getElementById('conn').innerHTML =
    '<span class="dot" style="background:var(--red)"></span>server down'; return; }

  const s = d.snapshot || {};
  const conn = document.getElementById('conn');
  if (d.error || !s.ok){
    conn.innerHTML = '<span class="dot" style="background:var(--amber)"></span>feed error';
    document.getElementById('errbox').innerHTML =
      '<div class="err">Feed error: '+(d.error || s.error || 'unknown')+'</div>';
  } else {
    conn.innerHTML = '<span class="dot" style="background:var(--green)"></span>live';
    document.getElementById('errbox').innerHTML = '';
  }
  document.getElementById('source').textContent = s.source ? ('source: '+s.source) : '';
  if (!s.ok) return;

  document.getElementById('price').textContent = s.price?.toFixed ? s.price.toFixed(3) : s.price;
  document.getElementById('updated').textContent = 'updated ' + s.updated;

  const banner = document.getElementById('banner');
  banner.className = 'banner ' + bg(s.signal_status);
  document.getElementById('call').textContent = s.signal_status;
  document.getElementById('call').className = 'call ' + cls(s.signal_status);
  document.getElementById('conf').textContent = s.confidence + '%';
  document.getElementById('tpprob').textContent = s.tp_prob + '%';
  document.getElementById('agree').textContent = s.tf_agree;

  const cards = [
    ['RSI (14)', s.rsi, s.rsi>70?'bear':s.rsi<30?'bull':'neu'],
    ['ADX (14)', s.adx, s.adx>=25?'bull':'neu'],
    ['ATR (14)', s.atr, 'neu'],
    ['MACD', s.macd, cls(s.macd)],
    ['EMA 9/21', s.ema_cross, cls(s.ema_cross)],
    ['Price vs EMA50', s.ema50_side, cls(s.ema50_side)],
    ['UT Bot', s.ut_bot, cls(s.ut_bot)],
    ['Session', s.session, s.in_session?'bull':'neu'],
    ['Bull %', s.bull_pct + '%', s.bull_pct>=60?'bull':s.bull_pct<=40?'bear':'neu'],
    ['Sentiment', s.sentiment, 'neu'],
    ['News', s.news, s.news_event?'bear':s.news.startsWith('Clear')?'bull':'neu'],
    ['Scalp B/S', s.scalp_bull + ' / ' + s.scalp_bear, 'neu'],
  ];
  document.getElementById('cards').innerHTML = cards.map(c =>
    `<div class="card"><div class="k">${c[0]}</div>
     <div class="v ${c[2]}">${c[1]}</div></div>`).join('');

  const mtf = document.querySelector('#mtf tbody');
  mtf.innerHTML = Object.entries(s.trends||{}).map(([tf,v])=>{
    const t = v>0?'BULL':'BEAR';
    return `<tr><td>${tf}</td><td><span class="pill ${bg(t)} ${cls(t)}">${t}</span></td></tr>`;
  }).join('');

  const sb = document.querySelector('#signals tbody');
  if ((d.signals||[]).length){
    sb.innerHTML = d.signals.map(g=>{
      const sent = Object.entries(g.delivery||{}).map(([k,ok])=>
        `${k}:${ok?'✓':'✗'}`).join(' ');
      return `<tr><td class="small">${g.time}</td>
        <td><span class="pill ${bg(g.direction)} ${cls(g.direction)}">${g.direction}</span></td>
        <td>${g.entry}</td><td class="small">${g.sl1} / ${g.sl2}</td>
        <td class="small">${g.tp1} / ${g.tp2}</td><td>${g.conf}%</td>
        <td>${g.rsi}</td><td>${g.adx}</td><td class="small">${sent}</td></tr>`;
    }).join('');
  }
}
tick(); setInterval(tick, REFRESH);
</script>
</body>
</html>"""


@app.route("/")
@require_auth
def index():
    return PAGE.replace("%%REFRESH%%", str(config.DASH_REFRESH_MS))


@app.route("/api/state")
@require_auth
def api_state():
    return jsonify(state.get())


@app.route("/healthz")
def healthz():
    """Unauthenticated health check for the cloud host / uptime pings."""
    st = state.get()
    return jsonify({"running": st["status"]["running"], "polls": st["status"]["polls"]})


def start_loop_once():
    """Start the analysis loop in a daemon thread (idempotent).

    Called from __main__ (local) and wsgi.py (gunicorn on the cloud host)."""
    if getattr(start_loop_once, "_started", False):
        return
    start_loop_once._started = True
    threading.Thread(target=runner.loop, daemon=True, name="analysis-loop").start()


# Backwards-compatible alias
_start_loop_once = start_loop_once


if __name__ == "__main__":
    start_loop_once()
    url = f"http://{config.DASH_HOST}:{config.DASH_PORT}"
    print("=" * 60)
    print(f"  Dashboard running:  {url}")
    print(f"  Data source:        {config.DATA_SOURCE}")
    print("  Keep this window OPEN. Press Ctrl+C to stop.")
    print("=" * 60)
    # Pop the browser open shortly after the server starts listening.
    threading.Timer(1.5, lambda: webbrowser.open(url)).start()
    app.run(host=config.DASH_HOST, port=config.DASH_PORT,
            debug=False, use_reloader=False)
