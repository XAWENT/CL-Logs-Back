import os
import tempfile
import time
import unittest
from pathlib import Path

os.environ.setdefault("DATA_ENCRYPTION_KEY", "MDEyMzQ1Njc4OWFiY2RlZjAxMjM0NTY3ODlhYmNkZWY=")

from database import Database
from security import hash_password, issue_token, token_digest


class DatabaseSecurityTests(unittest.TestCase):
    def test_contacts_are_encrypted_and_retrievable_through_lookup(self):
        with tempfile.TemporaryDirectory() as td:
            db = Database(Path(td) / "private" / "test.sqlite3")
            account_id = db.create_account("email", "user@example.test", hash_password("Correct-Horse-Battery-42!"))
            with db.connect() as conn:
                stored = conn.execute("SELECT contact,contact_lookup FROM accounts WHERE id=?", (account_id,)).fetchone()
            self.assertTrue(stored["contact"].startswith("enc:v1:"))
            self.assertNotIn("user@example.test", stored["contact"])
            self.assertNotEqual(stored["contact_lookup"], "user@example.test")
            self.assertEqual(db.account_by_contact("user@example.test")["contact"], "user@example.test")
            self.assertIsNone(db.account_by_contact("someone-else@example.test"))

    def test_session_lookup_returns_decrypted_contact(self):
        with tempfile.TemporaryDirectory() as td:
            db = Database(Path(td) / "db.sqlite3")
            account_id = db.create_account("email", "user@example.test", hash_password("Correct-Horse-Battery-42!"))
            with db.connect() as conn:
                conn.execute("UPDATE accounts SET verified_at=? WHERE id=?", (time.time(), account_id))
            token = issue_token("cls")
            db.create_session(account_id, token_digest(token), time.time() + 60)
            self.assertEqual(db.account_for_session(token_digest(token))["contact"], "user@example.test")


if __name__ == "__main__":
    unittest.main()
