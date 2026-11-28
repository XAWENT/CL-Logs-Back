"""Optional SMS verification via Twilio Verify (Gmail cannot deliver SMS)."""
from __future__ import annotations

import logging
import requests
from config import Config

logger = logging.getLogger(__name__)


class PhoneSender:
    @staticmethod
    def configured() -> bool:
        return bool(Config.TWILIO_ACCOUNT_SID and Config.TWILIO_AUTH_TOKEN and Config.TWILIO_VERIFY_SERVICE_SID)

    def start_verification(self, phone: str) -> bool:
        if not self.configured():
            return False
        url = f"https://verify.twilio.com/v2/Services/{Config.TWILIO_VERIFY_SERVICE_SID}/Verifications"
        try:
            response = requests.post(url, data={"To": phone, "Channel": "sms"},
                                     auth=(Config.TWILIO_ACCOUNT_SID, Config.TWILIO_AUTH_TOKEN), timeout=12,
                                     allow_redirects=False)
            return response.status_code in (200, 201)
        except requests.RequestException as exc:
            logger.warning("SMS verification could not be started (%s)", type(exc).__name__)
            return False

    def check_verification(self, phone: str, code: str) -> bool:
        if not self.configured():
            return False
        url = f"https://verify.twilio.com/v2/Services/{Config.TWILIO_VERIFY_SERVICE_SID}/VerificationCheck"
        try:
            response = requests.post(url, data={"To": phone, "Code": code},
                                     auth=(Config.TWILIO_ACCOUNT_SID, Config.TWILIO_AUTH_TOKEN), timeout=12,
                                     allow_redirects=False)
            return response.ok and response.json().get("status") == "approved"
        except (requests.RequestException, ValueError) as exc:
            logger.warning("SMS verification check failed (%s)", type(exc).__name__)
            return False


phone_sender = PhoneSender()
