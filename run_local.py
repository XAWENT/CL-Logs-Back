"""Run the CL-Logs backend locally on Windows or other platforms.

The server deliberately binds to loopback only; it is not exposed to the LAN.
"""
from __future__ import annotations

import logging

from waitress import serve

from app import app


if __name__ == "__main__":
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s %(message)s",
    )
    print("CL-Logs local server is starting.")
    print("Dashboard: http://127.0.0.1:8042")
    print("Health:    http://127.0.0.1:8042/health")
    print("Stop with Ctrl+C.")
    serve(
        app,
        host="127.0.0.1",
        port=8042,
        threads=8,
        channel_timeout=30,
        ident="CL-Logs",
    )
