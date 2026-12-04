"""Run the CL-Logs backend locally on Windows or other platforms.

The server deliberately binds to loopback only; it is not exposed to the LAN.
"""
from __future__ import annotations

import logging
import os
import sys


def main() -> None:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s %(message)s",
    )
    # The local development fallback may print a one-time email code only when SMTP fails.
    # This process is bound to loopback below; production WSGI launchers do not set this flag.
    os.environ["CL_LOGS_LOCAL_DEV_MODE"] = "1"
    print("CL-Logs local launcher started.", flush=True)
    print("Loading backend and initializing the local database...", flush=True)
    print("If Yandex SMTP is unavailable, the one-time registration code will appear in this window.", flush=True)
    try:
        # Importing app creates the Flask app and initializes SQLite. Keep this
        # import after the startup messages so a slow/failing DB init is visible.
        from app import app
    except Exception as exc:
        print(
            f"ERROR: backend initialization failed ({type(exc).__name__}: {exc})",
            file=sys.stderr,
            flush=True,
        )
        raise

    print("Backend initialization completed.", flush=True)
    print("Dashboard: http://127.0.0.1:8042", flush=True)
    print("Health:    http://127.0.0.1:8042/health", flush=True)
    print("Stop with Ctrl+C.", flush=True)

    from waitress import serve

    serve(
        app,
        host="127.0.0.1",
        port=8042,
        threads=8,
        channel_timeout=30,
        ident="CL-Logs",
    )


if __name__ == "__main__":
    main()
