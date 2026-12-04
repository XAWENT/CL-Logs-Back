#!/usr/bin/env python3
"""Check Yandex SMTP connectivity/authentication and send one test message."""
from __future__ import annotations

import socket
import smtplib
import ssl
import sys
from email.message import EmailMessage
from email.utils import formataddr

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
    if Config.SMTP_SERVER != "smtp.yandex.com":
        print("WARNING: current Yandex documentation specifies smtp.yandex.com; update SMTP_SERVER in server_config.env.")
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
            message = EmailMessage()
            message["From"] = formataddr(("CL-Logs SMTP Test", Config.SMTP_EMAIL))
            message["To"] = Config.SMTP_EMAIL
            message["Subject"] = "CL-Logs — проверка SMTP"
            message.set_content(
                "Тестовое письмо CL-Logs. Если вы получили это сообщение, "
                "Яндекс SMTP принял отправку."
            )
            smtp.send_message(message)
            print("OK: SMTP login succeeded and Yandex accepted the test email.")
            print(f"Test message accepted for delivery to: {Config.SMTP_EMAIL}")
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
    except smtplib.SMTPRecipientsRefused as exc:
        details = next(iter(exc.recipients.values()), (0, b""))
        print(f"RECIPIENT REJECTED: SMTP code {details[0]}. Check SMTP_EMAIL and mailbox status.")
        return 8
    except smtplib.SMTPSenderRefused as exc:
        print(f"SENDER REJECTED: SMTP code {exc.smtp_code}. Check that SMTP_EMAIL belongs to the authenticated mailbox.")
        return 9
    except smtplib.SMTPDataError as exc:
        print(f"MESSAGE REJECTED: SMTP code {exc.smtp_code}. Yandex refused the message after authentication.")
        return 10
    except smtplib.SMTPConnectError as exc:
        print(f"CONNECTION REJECTED: SMTP code {exc.smtp_code}.")
        return 11
    except smtplib.SMTPServerDisconnected:
        print("SERVER DISCONNECTED: Yandex closed the connection. Check port/security mode or network filtering.")
        return 12
    except (OSError, smtplib.SMTPException) as exc:
        print(f"SMTP ERROR: {type(exc).__name__}.")
        return 7


if __name__ == "__main__":
    raise SystemExit(main())
