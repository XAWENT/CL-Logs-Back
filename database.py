"""SQLite persistence. Secrets are never stored in clear text."""
from __future__ import annotations

import os
import sqlite3
import time
from contextlib import contextmanager
from pathlib import Path
from typing import Any

from at_rest_crypto import encrypt_storage_value, decrypt_storage_value, storage_lookup_digest


SCHEMA = """
PRAGMA foreign_keys = ON;
CREATE TABLE IF NOT EXISTS accounts (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    contact_type TEXT NOT NULL CHECK(contact_type IN ('email','phone')),
    contact TEXT NOT NULL,
    contact_lookup TEXT NOT NULL UNIQUE,
    password_hash TEXT NOT NULL,
    verified_at REAL,
    created_at REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS verification_challenges (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    account_id INTEGER NOT NULL REFERENCES accounts(id) ON DELETE CASCADE,
    provider TEXT NOT NULL CHECK(provider IN ('email','twilio')),
    code_digest TEXT,
    salt TEXT,
    expires_at REAL NOT NULL,
    attempts INTEGER NOT NULL DEFAULT 0,
    created_at REAL NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_challenges_account ON verification_challenges(account_id);
CREATE TABLE IF NOT EXISTS sessions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    account_id INTEGER NOT NULL REFERENCES accounts(id) ON DELETE CASCADE,
    token_hash TEXT NOT NULL UNIQUE,
    expires_at REAL NOT NULL,
    created_at REAL NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_sessions_expiry ON sessions(expires_at);
CREATE TABLE IF NOT EXISTS devices (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    account_id INTEGER NOT NULL REFERENCES accounts(id) ON DELETE CASCADE,
    label TEXT NOT NULL,
    key_hash TEXT NOT NULL UNIQUE,
    created_at REAL NOT NULL,
    last_used_at REAL,
    revoked_at REAL,
    expires_at REAL NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_devices_account ON devices(account_id);
CREATE TABLE IF NOT EXISTS logs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    account_id INTEGER NOT NULL REFERENCES accounts(id) ON DELETE CASCADE,
    device_id INTEGER REFERENCES devices(id) ON DELETE SET NULL,
    level TEXT NOT NULL,
    message TEXT NOT NULL,
    source TEXT,
    event_time TEXT,
    created_at REAL NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_logs_account_created ON logs(account_id, created_at DESC);
CREATE TABLE IF NOT EXISTS ingest_nonces (
    nonce_hash TEXT PRIMARY KEY,
    expires_at REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS rate_limits (
    key_hash TEXT PRIMARY KEY,
    window_started REAL NOT NULL,
    attempts INTEGER NOT NULL
);
"""


class Database:
    def __init__(self, path: str | Path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, mode=0o700, exist_ok=True)
        try:
            os.chmod(self.path.parent, 0o700)
        except OSError:
            pass
        self.initialize()
        try:
            os.chmod(self.path, 0o600)
        except OSError:
            pass

    @contextmanager
    def connect(self):
        conn = sqlite3.connect(self.path, timeout=15)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        conn.execute("PRAGMA journal_mode = WAL")
        conn.execute("PRAGMA busy_timeout = 15000")
        try:
            yield conn
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    def initialize(self):
        with self.connect() as conn:
            conn.executescript(SCHEMA)

    def create_account(self, contact_type: str, contact: str, password_hash: str) -> int | None:
        with self.connect() as conn:
            cur = conn.execute(
                "INSERT INTO accounts(contact_type,contact,contact_lookup,password_hash,created_at) VALUES(?,?,?,?,?)",
                (contact_type, encrypt_storage_value(contact), storage_lookup_digest(contact), password_hash, time.time()),
            )
            return int(cur.lastrowid)

    def account_by_contact(self, contact: str):
        with self.connect() as conn:
            row = conn.execute("SELECT * FROM accounts WHERE contact_lookup=?",
                               (storage_lookup_digest(contact),)).fetchone()
            if not row:
                return None
            result = dict(row)
            result["contact"] = decrypt_storage_value(result["contact"])
            return result

    def account_by_id(self, account_id: int):
        with self.connect() as conn:
            row = conn.execute("SELECT id,contact_type,contact,verified_at,created_at FROM accounts WHERE id=?",
                               (account_id,)).fetchone()
            if not row:
                return None
            result = dict(row)
            result["contact"] = decrypt_storage_value(result["contact"])
            return result

    def save_challenge(self, account_id: int, provider: str, digest: str | None,
                       salt: str | None, expires_at: float):
        now = time.time()
        with self.connect() as conn:
            conn.execute("DELETE FROM verification_challenges WHERE account_id=?", (account_id,))
            conn.execute("INSERT INTO verification_challenges(account_id,provider,code_digest,salt,expires_at,created_at) VALUES(?,?,?,?,?,?)",
                         (account_id, provider, digest, salt, expires_at, now))

    def challenge(self, account_id: int):
        with self.connect() as conn:
            row = conn.execute("SELECT * FROM verification_challenges WHERE account_id=? ORDER BY id DESC LIMIT 1",
                               (account_id,)).fetchone()
            return dict(row) if row else None

    def increment_challenge_attempt(self, challenge_id: int):
        with self.connect() as conn:
            conn.execute("UPDATE verification_challenges SET attempts=attempts+1 WHERE id=?", (challenge_id,))

    def consume_challenge_and_verify(self, account_id: int):
        with self.connect() as conn:
            conn.execute("UPDATE accounts SET verified_at=? WHERE id=?", (time.time(), account_id))
            conn.execute("DELETE FROM verification_challenges WHERE account_id=?", (account_id,))

    def create_session(self, account_id: int, token_hash: str, expires_at: float):
        with self.connect() as conn:
            conn.execute("INSERT INTO sessions(account_id,token_hash,expires_at,created_at) VALUES(?,?,?,?)",
                         (account_id, token_hash, expires_at, time.time()))

    def account_for_session(self, token_hash: str):
        with self.connect() as conn:
            row = conn.execute("SELECT a.id,a.contact_type,a.contact,a.verified_at FROM sessions s JOIN accounts a ON a.id=s.account_id WHERE s.token_hash=? AND s.expires_at>? AND a.verified_at IS NOT NULL",
                               (token_hash, time.time())).fetchone()
            if not row:
                return None
            result = dict(row)
            result["contact"] = decrypt_storage_value(result["contact"])
            return result

    def revoke_session(self, token_hash: str):
        with self.connect() as conn:
            conn.execute("DELETE FROM sessions WHERE token_hash=?", (token_hash,))

    def create_device(self, account_id: int, label: str, key_hash: str, expires_at: float):
        with self.connect() as conn:
            cur = conn.execute("INSERT INTO devices(account_id,label,key_hash,created_at,expires_at) VALUES(?,?,?,?,?)",
                               (account_id, label, key_hash, time.time(), expires_at))
            return int(cur.lastrowid)

    def device_by_key(self, key_hash: str):
        with self.connect() as conn:
            row = conn.execute("SELECT id,account_id,label FROM devices WHERE key_hash=? AND revoked_at IS NULL AND expires_at>?",
                               (key_hash, time.time())).fetchone()
            if not row:
                return None
            conn.execute("UPDATE devices SET last_used_at=? WHERE id=?", (time.time(), row["id"]))
            return dict(row)

    def devices_for_account(self, account_id: int):
        with self.connect() as conn:
            rows = conn.execute("SELECT id,label,created_at,last_used_at,revoked_at,expires_at FROM devices WHERE account_id=? ORDER BY created_at DESC",
                                (account_id,)).fetchall()
            return [dict(row) for row in rows]

    def revoke_device(self, account_id: int, device_id: int) -> bool:
        with self.connect() as conn:
            cur = conn.execute("UPDATE devices SET revoked_at=? WHERE id=? AND account_id=? AND revoked_at IS NULL",
                               (time.time(), device_id, account_id))
            return cur.rowcount == 1

    def save_log(self, account_id: int, device_id: int, level: str, message: str,
                 source: str, event_time: str):
        with self.connect() as conn:
            conn.execute("INSERT INTO logs(account_id,device_id,level,message,source,event_time,created_at) VALUES(?,?,?,?,?,?,?)",
                         (account_id, device_id, level, message, source, event_time, time.time()))

    def logs_for_account(self, account_id: int, limit: int = 100):
        with self.connect() as conn:
            rows = conn.execute("SELECT id,level,message,source,event_time,created_at FROM logs WHERE account_id=? ORDER BY id DESC LIMIT ?",
                                (account_id, limit)).fetchall()
            return [dict(row) for row in rows]

    def consume_ingest_nonce(self, nonce_hash: str, expires_at: float) -> bool:
        with self.connect() as conn:
            conn.execute("DELETE FROM ingest_nonces WHERE expires_at<?", (time.time(),))
            try:
                conn.execute("INSERT INTO ingest_nonces(nonce_hash,expires_at) VALUES(?,?)",
                             (nonce_hash, expires_at))
                return True
            except sqlite3.IntegrityError:
                return False

    def consume_rate_limit(self, key_hash: str, max_attempts: int, window_seconds: int) -> bool:
        now = time.time()
        with self.connect() as conn:
            row = conn.execute("SELECT window_started,attempts FROM rate_limits WHERE key_hash=?", (key_hash,)).fetchone()
            if not row or now - row["window_started"] >= window_seconds:
                conn.execute("INSERT INTO rate_limits(key_hash,window_started,attempts) VALUES(?,?,1) ON CONFLICT(key_hash) DO UPDATE SET window_started=excluded.window_started,attempts=1",
                             (key_hash, now))
                return True
            if row["attempts"] >= max_attempts:
                return False
            conn.execute("UPDATE rate_limits SET attempts=attempts+1 WHERE key_hash=?", (key_hash,))
            return True

    def cleanup(self, retention_days: int):
        cutoff = time.time() - retention_days * 86400
        with self.connect() as conn:
            conn.execute("DELETE FROM logs WHERE created_at<?", (cutoff,))
            conn.execute("DELETE FROM sessions WHERE expires_at<?", (time.time(),))
            conn.execute("DELETE FROM rate_limits WHERE window_started<?", (time.time() - 86400,))
            conn.execute("DELETE FROM verification_challenges WHERE expires_at<?", (time.time(),))
