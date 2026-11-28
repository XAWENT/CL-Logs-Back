import os
import unittest

os.environ.setdefault("DATA_ENCRYPTION_KEY", "MDEyMzQ1Njc4OWFiY2RlZjAxMjM0NTY3ODlhYmNkZWY=")

from at_rest_crypto import decrypt_storage_value, encrypt_storage_value, storage_lookup_digest


class AtRestCryptoTests(unittest.TestCase):
    def test_round_trip_and_random_nonce(self):
        value = "Authorization: Bearer very-secret-token"
        encrypted_one = encrypt_storage_value(value)
        encrypted_two = encrypt_storage_value(value)
        self.assertNotEqual(encrypted_one, encrypted_two)
        self.assertNotIn("very-secret-token", encrypted_one)
        self.assertEqual(decrypt_storage_value(encrypted_one), value)
        self.assertEqual(decrypt_storage_value(encrypted_two), value)

    def test_tampering_is_rejected(self):
        encrypted = encrypt_storage_value("sensitive message")
        prefix, nonce, ciphertext = encrypted.split(":", 2)
        replacement = "A" if ciphertext[-1] != "A" else "B"
        altered = f"{prefix}:{nonce}:{ciphertext[:-1]}{replacement}"
        with self.assertRaises(Exception):
            decrypt_storage_value(altered)

    def test_plaintext_is_rejected(self):
        with self.assertRaises(ValueError):
            decrypt_storage_value("raw message")

    def test_contact_lookup_is_keyed(self):
        self.assertEqual(storage_lookup_digest("user@example.test"), storage_lookup_digest("user@example.test"))
        self.assertNotEqual(storage_lookup_digest("user@example.test"), "user@example.test")


if __name__ == "__main__":
    unittest.main()
