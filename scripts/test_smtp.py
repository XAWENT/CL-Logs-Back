#!/usr/bin/env python3
"""Check Yandex SMTP connectivity and authentication without sending an email."""
from __future__ import annotations

import socket
import smtplib
import ssl
import sys

from config import Config


def main() -> int:
    try:
        Config.validate_deployment()
    except RuntimeError as exc:
        print(f"CONFIG ERROR: {exc}")
        return 2

    print(f"SMTP host: {Config.SMTP_SERVER}:{Config.SMTP_PORT}")
    print(f"Security: {Config.SMTP_SECURITY}")
    print(f"Mailbox: {Config.SMTP_EMAIL}")
    print(f"Login: {Config.SMTP_USERNAME}")
    print("Connecting and checking authentication...")

    try:
        context = ssl.create_default_context()
        if Config.SMTP_SECURITY == "ssl":
            smtp = smtplib.SMTP_SSL(
                Config.SMTP_SERVER, Config.SMTP_PORT, timeout=15, context=context
            )
        else:
            smtp = smtplib.SMTP(Config.SMTP_SERVER, Config.SMTP_PORT, timeout=15)
            smtp.ehlo()
            smtp.starttls(context=context)
            smtp.ehlo()

        try:
            smtp.login(Config.SMTP_USERNAME, Config.SMTP_PASSWORD)
            print("OK: SMTP connection and login succeeded.")
            return 0
        finally:
            try:
                smtp.quit()
            except (OSError, smtplib.SMTPException):
                smtp.close()
    except smtplib.SMTPAuthenticationError as exc:
        print(f"AUTH FAILED: Yandex rejected the login (SMTP code {exc.smtp_code}).")
        print("Check SMTP_USERNAME, app password and Yandex Mail client-access settings.")
        return 3
    except (socket.timeout, TimeoutError):
        print("TIMEOUT: no response from SMTP server.")
        print("Try port 587 with SMTP_SECURITY=starttls or check firewall/VPN.")
        return 4
    except socket.gaierror:
        print("DNS ERROR: SMTP server name could not be resolved.")
        return 5
    except ssl.SSLError:
        print("TLS ERROR: secure connection could not be established.")
        return 6
    except (OSError, smtplib.SMTPException) as exc:
        print(f"SMTP ERROR: {type(exc).__name__}.")
        return 7


if __name__ == "__main__":
    raise SystemExit(main())
