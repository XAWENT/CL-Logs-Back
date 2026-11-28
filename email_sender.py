"""Google/Gmail SMTP delivery using a Google App Password."""
from __future__ import annotations

import logging
import smtplib
import ssl
from email.message import EmailMessage
from config import Config

logger = logging.getLogger(__name__)


class EmailSender:
    def _send(self, recipient: str, subject: str, body: str) -> bool:
        if not Config.SMTP_EMAIL or not Config.SMTP_PASSWORD:
            logger.warning("Email delivery is not configured")
            return False
        msg = EmailMessage()
        msg["From"] = Config.SMTP_EMAIL
        msg["To"] = recipient
        msg["Subject"] = subject
        msg.set_content(body)
        try:
            context = ssl.create_default_context()
            with smtplib.SMTP(Config.SMTP_SERVER, Config.SMTP_PORT, timeout=15) as smtp:
                smtp.ehlo()
                smtp.starttls(context=context)
                smtp.ehlo()
                smtp.login(Config.SMTP_EMAIL, Config.SMTP_PASSWORD)
                smtp.send_message(msg)
            return True
        except (OSError, smtplib.SMTPException) as exc:
            # Provider errors can contain recipient or account details; log only the type.
            logger.warning("SMTP delivery failed (%s)", type(exc).__name__)
            return False

    def send_confirmation_email(self, recipient: str, code: str) -> bool:
        return self._send(
            recipient,
            "Код подтверждения CL-Logs",
            "Здравствуйте!\n\nВаш код подтверждения CL-Logs: " + code +
            "\n\nКод действует 10 минут. Если вы не создавали аккаунт, проигнорируйте это письмо.",
        )

    def send_security_email(self, recipient: str, subject: str, body: str) -> bool:
        return self._send(recipient, subject, body)


email_sender = EmailSender()
