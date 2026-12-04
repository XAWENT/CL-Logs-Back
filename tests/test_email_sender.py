import unittest
from unittest.mock import MagicMock, patch

from config import Config
from email_sender import EmailSender


class EmailSenderTests(unittest.TestCase):
    def setUp(self):
        self.sender = EmailSender()
        self.patches = [
            patch.object(Config, "SMTP_EMAIL", "x4went@yandex.ru"),
            patch.object(Config, "SMTP_USERNAME", "x4went"),
            patch.object(Config, "SMTP_PASSWORD", "test-app-password"),
            patch.object(Config, "SMTP_SERVER", "smtp.yandex.com"),
            patch.object(Config, "SMTP_PORT", 465),
        ]
        for item in self.patches:
            item.start()
            self.addCleanup(item.stop)

    def test_ssl_uses_configured_smtp_username(self):
        smtp = MagicMock()
        smtp.__enter__.return_value = smtp
        with (
            patch("email_sender.ssl.create_default_context"),
            patch("email_sender.smtplib.SMTP_SSL", return_value=smtp) as smtp_ssl,
            patch.object(Config, "SMTP_SECURITY", "ssl"),
        ):
            self.assertTrue(self.sender._send("recipient@example.test", "subject", "body"))
        smtp_ssl.assert_called_once()
        smtp.login.assert_called_once_with("x4went", "test-app-password")
        smtp.send_message.assert_called_once()

    def test_starttls_uses_configured_smtp_username(self):
        smtp = MagicMock()
        smtp.__enter__.return_value = smtp
        with (
            patch("email_sender.ssl.create_default_context"),
            patch("email_sender.smtplib.SMTP", return_value=smtp) as smtp_plain,
            patch.object(Config, "SMTP_SECURITY", "starttls"),
        ):
            self.assertTrue(self.sender._send("recipient@example.test", "subject", "body"))
        smtp_plain.assert_called_once()
        smtp.starttls.assert_called_once()
        smtp.login.assert_called_once_with("x4went", "test-app-password")
        smtp.send_message.assert_called_once()


if __name__ == "__main__":
    unittest.main()
