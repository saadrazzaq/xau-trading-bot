"""
WSGI entry point for production hosting (gunicorn on Render/Railway/Fly).

The cloud start command is:

    gunicorn wsgi:app --workers 1 --threads 4 --timeout 120

IMPORTANT: keep --workers 1. The analysis loop runs as a single background
thread inside this process; multiple workers would each start their own loop and
send duplicate alerts. One worker with a few threads handles the dashboard fine.
"""
from dashboard import app, start_loop_once

# Start the analysis loop when gunicorn imports this module.
start_loop_once()

if __name__ == "__main__":
    # Fallback for `python wsgi.py` (uses Flask's dev server).
    import config
    app.run(host="0.0.0.0", port=config.DASH_PORT, debug=False, use_reloader=False)
