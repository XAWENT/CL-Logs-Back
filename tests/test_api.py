import base64
import hashlib
import json
import os
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

os.environ.setdefault("APP_SECRET", "test-secret-with-more-than-thirty-two-characters")
os.environ.setdefault("DATA_ENCRYPTION_KEY", "MDEyMzQ1Njc4OWFiY2RlZjAxMjM0NTY3ODlhYmNkZWY=")
os.environ.setdefault("CL_LOGS_DB_PATH", "/tmp/cl-logs-module-import-test.sqlite3")

from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from app import Config, create_app, email_sender, _normalise_contact


class SecureApiTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.db_path = Path(self.temp.name) / "test.sqlite3"
        self.app = create_app({"TESTING": True, "DATABASE_PATH": str(self.db_path)})
        self.client = self.app.test_client()
        self.code = None
        self.mail_patch = patch.object(email_sender, "send_confirmation_email",
                                       side_effect=self.capture_code)
        self.mail_patch.start()
        self.addCleanup(self.mail_patch.stop)
        self.addCleanup(self.temp.cleanup)

    def capture_code(self, _contact, code):
        self.code = code
        return True

    def register_and_verify(self):
        response = self.client.post("/api/v1/auth/register", json={
            "contact_type": "email", "contact": "tester@example.test",
            "password": "Correct-Horse-Battery-42!",
        })
        self.assertEqual(response.status_code, 202, response.get_json())
        self.assertIsNotNone(self.code)
        raw_account = self.app.extensions["cl_logs_db"].account_by_contact("tester@example.test")
        self.assertEqual(raw_account["contact"], "tester@example.test")
        with self.app.extensions["cl_logs_db"].connect() as conn:
            raw_value = conn.execute("SELECT contact FROM accounts WHERE id=?", (raw_account["id"],)).fetchone()[0]
        self.assertTrue(raw_value.startswith("enc:v1:"))
        self.assertNotIn("tester@example.test", raw_value)
        verified = self.client.post("/api/v1/auth/verify", json={
            "contact_type": "email", "contact": "tester@example.test", "code": self.code,
        })
        self.assertEqual(verified.status_code, 200, verified.get_json())
        self.session = verified.get_json()["access_token"]
        self.auth = {"Authorization": f"Bearer {self.session}"}

    def create_device(self):
        response = self.client.post("/api/v1/devices", headers=self.auth,
                                    json={"label": "Test workstation"})
        self.assertEqual(response.status_code, 201, response.get_json())
        return response.get_json()["device_key"], response.get_json()["device"]["id"]

    def encrypt(self, device_key, payload, nonce=None):
        nonce = nonce or os.urandom(12)
        key = hashlib.sha256(b"cl-logs-ingest-v1:" + device_key.encode()).digest()
        encrypted = AESGCM(key).encrypt(nonce, json.dumps(payload).encode(), b"CL-Logs-Ingest-v1")
        return {"v": 1, "nonce": base64.urlsafe_b64encode(nonce).decode(),
                "ciphertext": base64.urlsafe_b64encode(encrypted).decode()}

    def test_registration_verification_login_and_device_lifecycle(self):
        self.register_and_verify()
        self.assertEqual(self.client.get("/api/v1/me", headers=self.auth).status_code, 200)
        key, device_id = self.create_device()
        verify = self.client.post("/api/v1/device/verify", headers={"X-Device-Key": key}, json={})
        self.assertEqual(verify.status_code, 200)
        revoked = self.client.delete(f"/api/v1/devices/{device_id}", headers=self.auth)
        self.assertEqual(revoked.status_code, 200)
        denied = self.client.post("/api/v1/device/verify", headers={"X-Device-Key": key}, json={})
        self.assertEqual(denied.status_code, 401)

    def test_encrypted_ingest_redacts_secrets_and_rejects_replay(self):
        self.register_and_verify()
        key, _ = self.create_device()
        envelope = self.encrypt(key, {
            "level": "ERROR", "message": "request failed api_key=secret-value",
            "source": "worker", "timestamp": "2026-11-27 12:00:00", "sent_at": time.time(),
        })
        headers = {"X-Device-Key": key}
        response = self.client.post("/api/v1/ingest", headers=headers, json=envelope)
        self.assertEqual(response.status_code, 202, response.get_json())
        replay = self.client.post("/api/v1/ingest", headers=headers, json=envelope)
        self.assertEqual(replay.status_code, 409)
        logs = self.client.get("/api/v1/logs", headers=self.auth).get_json()["logs"]
        self.assertEqual(len(logs), 1)
        self.assertIn("api_key=******", logs[0]["message"])
        self.assertNotIn("secret-value", logs[0]["message"])
        stored = self.app.extensions["cl_logs_db"].logs_for_account(1, 1)[0]
        self.assertTrue(stored["message"].startswith("enc:v1:"))
        self.assertNotIn("api_key=", stored["message"])

    def test_tampered_envelope_is_rejected(self):
        self.register_and_verify()
        key, _ = self.create_device()
        envelope = self.encrypt(key, {"message": "safe", "level": "INFO", "sent_at": time.time()})
        envelope["ciphertext"] = envelope["ciphertext"][:-4] + "AAAA"
        response = self.client.post("/api/v1/ingest", headers={"X-Device-Key": key}, json=envelope)
        self.assertEqual(response.status_code, 400)

    def test_pending_registration_can_be_retried_after_smtp_failure(self):
        with patch.object(email_sender, "send_confirmation_email", return_value=False):
            response = self.client.post("/api/v1/auth/register", json={
                "contact_type": "email", "contact": "pending@example.test",
                "password": "Correct-Horse-Battery-42!",
            })
        self.assertEqual(response.status_code, 503)
        with patch.object(email_sender, "send_confirmation_email", side_effect=self.capture_code):
            retry = self.client.post("/api/v1/auth/register", json={
                "contact_type": "email", "contact": "pending@example.test",
                "password": "A-different-password-999!",
            })
        self.assertEqual(retry.status_code, 202, retry.get_json())
        self.assertIsNotNone(self.code)
        verified = self.client.post("/api/v1/auth/verify", json={
            "contact_type": "email", "contact": "pending@example.test", "code": self.code,
        })
        self.assertEqual(verified.status_code, 200, verified.get_json())

    def test_local_dev_mode_prints_code_when_smtp_fails(self):
        with (
            patch.object(Config, "LOCAL_DEV_MODE", True),
            patch.object(email_sender, "send_confirmation_email", return_value=False),
            patch("builtins.print") as print_mock,
        ):
            response = self.client.post("/api/v1/auth/register", json={
                "contact_type": "email", "contact": "local@example.test",
                "password": "Correct-Horse-Battery-42!",
            })
        self.assertEqual(response.status_code, 202, response.get_json())
        printed = " ".join(str(call.args[0]) for call in print_mock.call_args_list if call.args)
        self.assertIn("[CL-LOGS LOCAL TEST CODE]", printed)
        code = printed.split("[CL-LOGS LOCAL TEST CODE]", 1)[1].split()[1].strip(":")
        verified = self.client.post("/api/v1/auth/verify", json={
            "contact_type": "email", "contact": "local@example.test", "code": code,
        })
        self.assertEqual(verified.status_code, 200, verified.get_json())

    def test_local_dev_mode_does_not_lock_out_registration_attempts(self):
        with patch.object(Config, "LOCAL_DEV_MODE", True):
            statuses = []
            for _ in range(7):
                response = self.client.post("/api/v1/auth/register", json={
                    "contact_type": "invalid", "contact": "not-an-email",
                    "password": "Correct-Horse-Battery-42!",
                })
                statuses.append(response.status_code)
        self.assertEqual(statuses, [400] * 7)

    def test_registration_is_email_only(self):
        self.assertIsNone(_normalise_contact("phone", "+371 20-123-456"))
        response = self.client.post("/api/v1/auth/register", json={
            "contact_type": "phone", "contact": "+37120123456",
            "password": "Correct-Horse-Battery-42!",
        })
        self.assertEqual(response.status_code, 400)

    def test_login_requires_verified_account(self):
        self.client.post("/api/v1/auth/register", json={
            "contact_type": "email", "contact": "pending@example.test",
            "password": "Correct-Horse-Battery-42!",
        })
        response = self.client.post("/api/v1/auth/login", json={
            "contact_type": "email", "contact": "pending@example.test",
            "password": "Correct-Horse-Battery-42!",
        })
        self.assertEqual(response.status_code, 403)


if __name__ == "__main__":
    unittest.main()
