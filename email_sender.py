"""Yandex Mail SMTP delivery for CL-Logs verification and security notices."""
from __future__ import annotations

import logging
import smtplib
import ssl
from email.message import EmailMessage
from email.utils import formataddr

from config import Config

logger = logging.getLogger(__name__)


class EmailSender:
    def _send(self, recipient: str, subject: str, body: str) -> bool:
        if not Config.SMTP_EMAIL or not Config.SMTP_PASSWORD:
            logger.warning("Email delivery is not configured")
            return False

        message = EmailMessage()
        message["From"] = formataddr(("CL-Logs", Config.SMTP_EMAIL))
        message["To"] = recipient
        message["Subject"] = subject
        message.set_content(body)

        context = ssl.create_default_context()
        try:
            if Config.SMTP_SECURITY == "ssl":
                with smtplib.SMTP_SSL(
                    Config.SMTP_SERVER, Config.SMTP_PORT, timeout=20, context=context
                ) as smtp:
                    smtp.ehlo()
                    smtp.login(Config.SMTP_USERNAME, Config.SMTP_PASSWORD)
                    smtp.send_message(message)
            else:
                with smtplib.SMTP(Config.SMTP_SERVER, Config.SMTP_PORT, timeout=20) as smtp:
                    smtp.ehlo()
                    smtp.starttls(context=context)
                    smtp.ehlo()
                    smtp.login(Config.SMTP_USERNAME, Config.SMTP_PASSWORD)
                    smtp.send_message(message)
            return True
        except (OSError, smtplib.SMTPException) as exc:
            # Never log recipient, login, password, message body or provider response.
            logger.warning("SMTP delivery failed (%s)", type(exc).__name__)
            return False

    def send_confirmation_email(self, recipient: str, code: str) -> bool:
        return self._send(
            recipient,
            "Код подтверждения CL-Logs",
            "Здравствуйте!\n\n"
            f"Ваш код подтверждения CL-Logs: {code}\n\n"
            "Код действует 10 минут. Если вы не создавали аккаунт, "
            "просто проигнорируйте это письмо.",
        )

    def send_security_email(self, recipient: str, subject: str, body: str) -> bool:
        return self._send(recipient, subject, body)


email_sender = EmailSender()
