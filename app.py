"""CL-Logs secure backend and browser dashboard."""
from __future__ import annotations

import hmac
import logging
import re
import secrets
import sqlite3
import time
from functools import wraps
from pathlib import Path

from flask import Flask, jsonify, request, send_from_directory
from werkzeug.middleware.proxy_fix import ProxyFix
from werkzeug.exceptions import HTTPException

from config import Config
from at_rest_crypto import encrypt_storage_value, decrypt_storage_value
from database import Database
from email_sender import email_sender
from redaction import mask_sensitive
from security import hash_password, issue_token, otp_digest, rate_key, token_digest, verify_password
from transport_crypto import decrypt_envelope

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
logger = logging.getLogger("cl_logs")

EMAIL_RE = re.compile(r"^[^\s@]+@[^\s@]+\.[^\s@]+$")
PHONE_RE = re.compile(r"^\+[1-9][0-9]{7,14}$")
ALLOWED_LEVELS = {"DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"}
FRONTEND_DIR = Path(__file__).resolve().parent / "frontend"


def _json_error(message: str, status: int):
    return jsonify({"error": message}), status


def _normalise_contact(kind: str, contact: str):
    """CL-Logs accounts are email-only; phone/SMS registration is disabled."""
    if kind != "email":
        return None
    contact = contact.strip().lower()
    return contact if len(contact) <= 254 and EMAIL_RE.fullmatch(contact) else None


def create_app(config_overrides: dict | None = None):
    Config.validate_production()
    app = Flask(__name__, static_folder=None)
    app.config["MAX_CONTENT_LENGTH"] = Config.MAX_CONTENT_LENGTH
    app.config.update(config_overrides or {})
    db_path = app.config.get("DATABASE_PATH", Config.DB_PATH)
    db = Database(db_path)
    app.extensions["cl_logs_db"] = db
    app.wsgi_app = ProxyFix(app.wsgi_app, x_for=1, x_proto=1, x_host=1)

    def limit(bucket: str, identity: str, max_attempts: int, window: int):
        # The local launcher binds exclusively to 127.0.0.1. Do not lock out
        # local registration/login testing after repeated SMTP failures.
        if Config.LOCAL_DEV_MODE:
            return True
        remote = request.remote_addr or "unknown"
        digest = rate_key(Config.APP_SECRET, f"{bucket}:{remote}:{identity}")
        return db.consume_rate_limit(digest, max_attempts, window)

    def current_session():
        header = request.headers.get("Authorization", "")
        if not header.startswith("Bearer "):
            return None, None
        token = header[7:].strip()
        if not token or len(token) > 256:
            return None, None
        account = db.account_for_session(token_digest(token))
        return account, token_digest(token) if account else None

    def require_session(fn):
        @wraps(fn)
        def wrapped(*args, **kwargs):
            account, token_hash = current_session()
            if not account:
                return _json_error("Требуется вход в аккаунт", 401)
            request.account = account
            request.session_hash = token_hash
            return fn(*args, **kwargs)
        return wrapped

    def current_device():
        token = request.headers.get("X-Device-Key", "").strip()
        if not token or len(token) > 256:
            return None
        return db.device_by_key(token_digest(token))

    def require_device(fn):
        @wraps(fn)
        def wrapped(*args, **kwargs):
            device = current_device()
            if not device:
                return _json_error("Ключ устройства недействителен или отозван", 401)
            request.device = device
            return fn(*args, **kwargs)
        return wrapped

    def issue_session(account_id: int):
        token = issue_token("cls")
        expires = time.time() + Config.SESSION_TTL_SECONDS
        db.create_session(account_id, token_digest(token), expires)
        return token, int(Config.SESSION_TTL_SECONDS)

    def create_challenge(account: dict):
        if account["contact_type"] != "email":
            return False
        now = time.time()
        expires = now + Config.VERIFICATION_TTL_SECONDS
        code = str(secrets.randbelow(1_000_000)).zfill(6)
        salt = secrets.token_hex(16)
        digest = otp_digest(Config.APP_SECRET, salt, code)
        db.save_challenge(account["id"], "email", digest, salt, expires)
        if email_sender.send_confirmation_email(account["contact"], code):
            return "email"
        if Config.LOCAL_DEV_MODE:
            # Local-only fallback for testing registration while SMTP is being fixed.
            # run_local.py enables this only for the loopback-bound development server.
            print(
                f"\n[CL-LOGS LOCAL TEST CODE] {account['contact']}: {code} "
                f"(valid for {Config.VERIFICATION_TTL_SECONDS // 60} minutes)\n",
                flush=True,
            )
            return "console"
        return False

    last_cleanup = {"at": 0.0}

    @app.before_request
    def periodic_cleanup():
        now = time.time()
        if now - last_cleanup["at"] > 3600:
            db.cleanup(Config.LOG_RETENTION_DAYS)
            last_cleanup["at"] = now

    @app.after_request
    def security_headers(response):
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "no-referrer"
        response.headers["Permissions-Policy"] = "camera=(), microphone=(), geolocation=()"
        response.headers["Content-Security-Policy"] = (
            "default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' data:; "
            "connect-src 'self'; object-src 'none'; base-uri 'none'; frame-ancestors 'none'; form-action 'self'"
        )
        if request.is_secure or request.headers.get("X-Forwarded-Proto", "").lower() == "https":
            response.headers["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains"
        if request.path.startswith("/api/") or request.path == "/":
            response.headers["Cache-Control"] = "no-store, max-age=0"
            response.headers["Pragma"] = "no-cache"
        return response

    @app.errorhandler(413)
    def too_large(_error):
        return _json_error("Запрос слишком большой", 413)

    @app.errorhandler(400)
    def bad_request(_error):
        return _json_error("Некорректный запрос", 400)

    @app.errorhandler(Exception)
    def unexpected_error(error):
        if isinstance(error, HTTPException):
            return error
        # Do not log request content, credentials, or exception text that may contain user data.
        logger.error("Unhandled request error (%s)", type(error).__name__)
        return _json_error("Внутренняя ошибка сервера", 500)

    @app.get("/")
    def dashboard():
        return send_from_directory(FRONTEND_DIR, "index.html")

    @app.get("/assets/<path:filename>")
    def assets(filename):
        return send_from_directory(FRONTEND_DIR / "assets", filename)

    @app.get("/health")
    def health():
        return jsonify({"status": "ok", "service": "cl-logs"})

    @app.post("/api/v1/auth/register")
    def register():
        data = request.get_json(silent=True) or {}
        kind = data.get("contact_type")
        contact = _normalise_contact(kind, str(data.get("contact", "")))
        password = data.get("password", "")
        if not limit("register", "all", 5, 3600):
            return _json_error("Слишком много попыток. Попробуйте позже", 429)
        if not contact:
            return _json_error("Укажите корректный email-адрес", 400)
        if not isinstance(password, str) or len(password) < 12 or len(password) > 256:
            return _json_error("Пароль должен содержать от 12 до 256 символов", 400)
        existing = db.account_by_contact(contact)
        if existing:
            if existing["verified_at"] is not None:
                return _json_error("Этот адрес уже зарегистрирован. Войдите в аккаунт.", 409)
            # A previous SMTP failure leaves an unverified account in the database.
            # Re-submitting registration safely issues a fresh challenge instead of blocking the user.
            delivery = create_challenge(existing)
            if not delivery:
                return _json_error(
                    "Не удалось отправить письмо. Нажмите повторную отправку кода или проверьте SMTP",
                    503,
                )
            message = (
                "Новый код выведен в окно локального сервера."
                if delivery == "console" else
                "Аккаунт уже создан. Новый код подтверждения отправлен на email."
            )
            return jsonify({"status": "verification_sent", "message": message}), 202
        try:
            account_id = db.create_account(kind, contact, hash_password(password))
        except sqlite3.IntegrityError:
            return _json_error("Этот адрес уже зарегистрирован. Попробуйте войти или запросить код повторно.", 409)
        account = db.account_by_id(account_id)
        delivery = create_challenge(account)
        if not delivery:
            return _json_error(
                "Не удалось отправить письмо. Нажмите повторную отправку кода или проверьте SMTP",
                503,
            )
        message = (
            "SMTP не отправил письмо. Код подтверждения напечатан в окне локального сервера."
            if delivery == "console" else
            "Код подтверждения отправлен на email."
        )
        return jsonify({"status": "verification_sent", "message": message}), 202

    @app.post("/api/v1/auth/resend")
    def resend():
        data = request.get_json(silent=True) or {}
        kind = data.get("contact_type")
        contact = _normalise_contact(kind, str(data.get("contact", "")))
        if not contact:
            return _json_error("Укажите корректный email-адрес", 400)
        if not limit("resend", contact, 3, 900):
            return _json_error("Слишком много запросов кода. Попробуйте через 15 минут", 429)
        account = db.account_by_contact(contact)
        if not account or account["verified_at"] is not None:
            return jsonify({"status": "accepted", "message": "Если аккаунт ожидает подтверждения, код будет отправлен"}), 202
        delivery = create_challenge(account)
        if not delivery:
            return _json_error("Не удалось отправить код подтверждения. Проверьте SMTP.", 503)
        message = (
            "SMTP не отправил письмо. Новый код напечатан в окне локального сервера."
            if delivery == "console" else
            "Новый код подтверждения отправлен на email."
        )
        return jsonify({"status": "verification_sent", "message": message}), 202

    @app.post("/api/v1/auth/verify")
    def verify():
        data = request.get_json(silent=True) or {}
        kind = data.get("contact_type")
        contact = _normalise_contact(kind, str(data.get("contact", "")))
        code = str(data.get("code", "")).strip()
        if not contact or not re.fullmatch(r"\d{6}", code):
            return _json_error("Проверьте контакт и 6-значный код", 400)
        if not limit("verify", contact, 10, 600):
            return _json_error("Слишком много попыток подтверждения", 429)
        account = db.account_by_contact(contact)
        if not account:
            return _json_error("Неверный или просроченный код", 400)
        challenge = db.challenge(account["id"])
        if (not challenge or challenge["expires_at"] < time.time() or
                challenge["attempts"] >= 5):
            return _json_error("Код истёк. Запросите новый", 400)
        db.increment_challenge_attempt(challenge["id"])
        if challenge["provider"] == "email":
            submitted = otp_digest(Config.APP_SECRET, challenge["salt"], code)
            valid = hmac.compare_digest(submitted, challenge["code_digest"] or "")
        else:
            valid = False
        if not valid:
            return _json_error("Неверный или просроченный код", 400)
        db.consume_challenge_and_verify(account["id"])
        session_token, ttl = issue_session(account["id"])
        return jsonify({"access_token": session_token, "token_type": "Bearer", "expires_in": ttl,
                        "account": {"contact_type": kind, "contact": contact}})

    @app.post("/api/v1/auth/login")
    def login():
        data = request.get_json(silent=True) or {}
        kind = data.get("contact_type")
        contact = _normalise_contact(kind, str(data.get("contact", "")))
        password = data.get("password", "")
        if not contact or not isinstance(password, str):
            return _json_error("Неверный логин или пароль", 401)
        if not limit("login", contact, 10, 900):
            return _json_error("Слишком много попыток входа. Попробуйте позже", 429)
        account = db.account_by_contact(contact)
        if not account or not verify_password(password, account["password_hash"]):
            return _json_error("Неверный логин или пароль", 401)
        if account["verified_at"] is None:
            return _json_error("Сначала подтвердите email кодом из письма", 403)
        session_token, ttl = issue_session(account["id"])
        return jsonify({"access_token": session_token, "token_type": "Bearer", "expires_in": ttl,
                        "account": {"contact_type": kind, "contact": contact}})

    @app.post("/api/v1/auth/logout")
    @require_session
    def logout():
        db.revoke_session(request.session_hash)
        return jsonify({"status": "ok"})

    @app.get("/api/v1/me")
    @require_session
    def me():
        return jsonify({"account": {"contact_type": request.account["contact_type"],
                                    "contact": request.account["contact"]}})

    @app.route("/api/v1/devices", methods=["GET", "POST"])
    @require_session
    def devices():
        if request.method == "GET":
            items = db.devices_for_account(request.account["id"])
            return jsonify({"devices": items})
        data = request.get_json(silent=True) or {}
        label = str(data.get("label", "Рабочий компьютер")).strip()[:40] or "Рабочий компьютер"
        items = [item for item in db.devices_for_account(request.account["id"]) if not item["revoked_at"] and item["expires_at"] > time.time()]
        if len(items) >= 20:
            return _json_error("Достигнут лимит в 20 активных устройств", 409)
        raw_key = issue_token("cld")
        expires = time.time() + Config.DEVICE_KEY_TTL_SECONDS
        device_id = db.create_device(request.account["id"], label, token_digest(raw_key), expires)
        return jsonify({"device": {"id": device_id, "label": label, "expires_at": expires},
                        "device_key": raw_key, "warning": "Скопируйте ключ сейчас: повторно показать его нельзя"}), 201

    @app.delete("/api/v1/devices/<int:device_id>")
    @require_session
    def revoke_device(device_id: int):
        if not db.revoke_device(request.account["id"], device_id):
            return _json_error("Устройство не найдено или уже отозвано", 404)
        return jsonify({"status": "revoked"})

    @app.post("/api/v1/device/verify")
    @require_device
    def verify_device():
        return jsonify({"valid": True, "status": "connected"})

    @app.post("/api/v1/ingest")
    @require_device
    def ingest():
        envelope = request.get_json(silent=True) or {}
        raw_device_key = request.headers.get("X-Device-Key", "").strip()
        try:
            data, nonce = decrypt_envelope(envelope, raw_device_key)
        except Exception:
            return _json_error("Зашифрованный пакет повреждён или не поддерживается", 400)
        sent_at = data.get("sent_at")
        if (not isinstance(sent_at, (int, float)) or
                abs(time.time() - float(sent_at)) > 600):
            return _json_error("Время пакета недействительно или истекло", 400)
        if not limit("ingest", str(request.device["id"]), 180, 60):
            return _json_error("Слишком частая отправка событий", 429)
        nonce_hash = __import__("hashlib").sha256(
            f"{request.device['account_id']}:".encode() + nonce
        ).hexdigest()
        if not db.consume_ingest_nonce(nonce_hash, float(sent_at) + 1200):
            return _json_error("Повторная отправка пакета отклонена", 409)
        events = data.get("events")
        if events is None and isinstance(data.get("message"), str):
            events = [data]
        if not isinstance(events, list) or not events or len(events) > 100:
            return _json_error("Ожидается список от 1 до 100 событий", 400)
        accepted = 0
        critical_messages = []
        for event in events:
            if not isinstance(event, dict):
                continue
            message = event.get("message")
            if not isinstance(message, str) or not message.strip():
                continue
            level = str(event.get("level", "INFO")).upper()[:16]
            if level not in ALLOWED_LEVELS:
                level = "INFO"
            safe_message = mask_sensitive(message.strip()[:8000])
            safe_source = mask_sensitive(str(event.get("source", ""))[:255])
            event_time = mask_sensitive(str(event.get("timestamp", ""))[:64])
            # Sensitive values are masked first, then each persisted field is encrypted.
            db.save_log(request.device["account_id"], request.device["id"],
                        level, encrypt_storage_value(safe_message),
                        encrypt_storage_value(safe_source), encrypt_storage_value(event_time))
            accepted += 1
            if level in ("ERROR", "CRITICAL"):
                critical_messages.append((level, safe_message, safe_source, event_time))
        # Notify verified email accounts about critical events; never echo raw payloads.
        account = db.account_by_id(request.device["account_id"])
        if (accepted and account and account["contact_type"] == "email" and
                critical_messages and limit("email-alert", str(account["id"]), 10, 3600)):
            # Email alerts intentionally do not contain event text, source paths or raw payload data.
            body = ("Получено критическое событие CL-Logs.\n\n"
                    "Войдите в личный кабинет, чтобы безопасно просмотреть журнал.")
            email_sender.send_security_email(account["contact"], "Критическое событие CL-Logs", body)
        return jsonify({"status": "accepted", "events_saved": accepted}), 202

    @app.get("/api/v1/logs")
    @require_session
    def logs():
        try:
            limit_count = max(1, min(int(request.args.get("limit", "100")), 200))
        except ValueError:
            return _json_error("Некорректный параметр limit", 400)
        entries = db.logs_for_account(request.account["id"], limit_count)
        # Decrypt only after account-scoped filtering; never expose storage ciphertext to the UI.
        for entry in entries:
            for field in ("message", "source", "event_time"):
                try:
                    entry[field] = decrypt_storage_value(entry[field])
                except Exception:
                    entry[field] = "[Не удалось расшифровать запись]"
        # IDs, device secrets and internal account identifiers are not returned.
        return jsonify({"logs": entries})

    @app.errorhandler(404)
    def not_found(_error):
        return _json_error("Маршрут не найден", 404)

    return app


app = create_app()

if __name__ == "__main__":
    Config.validate_production()
    app.run(host="127.0.0.1", port=8042, debug=False)
