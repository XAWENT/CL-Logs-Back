"""Central, validated configuration for the CL-Logs backend.

New installs use server_config.env. Existing installs that still have .env
remain supported as a fallback. Real process environment variables win over
values loaded from either file.
"""
from __future__ import annotations

import base64
import binascii
import os
import re
from pathlib import Path

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent


def _load_config_file() -> Path | None:
    """Load exactly one config file, without overriding service env vars."""
    explicit = os.getenv("CL_LOGS_CONFIG_FILE", "").strip()
    candidates = [Path(explicit).expanduser()] if explicit else [
        BASE_DIR / "server_config.env",
        BASE_DIR / ".env",  # backward compatibility for existing deployments
    ]
    for candidate in candidates:
        if candidate.is_file():
            load_dotenv(candidate, override=False)
            return candidate.resolve()
    return None


LOADED_CONFIG_FILE = _load_config_file()


def _int_setting(name: str, default: int, minimum: int, maximum: int) -> int:
    raw = os.getenv(name, str(default)).strip()
    try:
        value = int(raw)
    except (TypeError, ValueError) as exc:
        raise RuntimeError(f"{name} must be an integer (received an invalid value)") from exc
    if not minimum <= value <= maximum:
        raise RuntimeError(f"{name} must be between {minimum} and {maximum}")
    return value


def _decode_data_key(value: str) -> bytes:
    try:
        return base64.b64decode(value.encode("ascii"), altchars=b"-_", validate=True)
    except (ValueError, UnicodeEncodeError, binascii.Error):
        return b""


class Config:
    BASE_DIR = BASE_DIR
    CONFIG_FILE = LOADED_CONFIG_FILE

    # Public domain is used by scripts/render_nginx.py to generate Nginx files.
    PUBLIC_DOMAIN = os.getenv("CL_LOGS_DOMAIN", "cl-logs.ru").strip().lower()

    # Private persistent data. Keep this outside the public web directory.
    # Expand Windows variables such as %LOCALAPPDATA% and POSIX variables such as $HOME.
    _DATA_DIR_RAW = os.path.expandvars(os.getenv("CL_LOGS_DATA_DIR", str(BASE_DIR / "data")))
    DATA_DIR = Path(_DATA_DIR_RAW).expanduser().resolve()
    _DB_PATH_OVERRIDE = os.path.expandvars(os.getenv("CL_LOGS_DB_PATH", "")).strip()
    if _DB_PATH_OVERRIDE:
        _DB_PATH_CANDIDATE = Path(_DB_PATH_OVERRIDE).expanduser().resolve()
        # Older Windows setups may have CL_LOGS_DB_PATH set to the data folder.
        # Treat that as a directory and place the SQLite file inside it.
        if (_DB_PATH_CANDIDATE == DATA_DIR or _DB_PATH_CANDIDATE.is_dir()
                or _DB_PATH_OVERRIDE.endswith(("/", "\\"))):
            DB_PATH = _DB_PATH_CANDIDATE / "cl_logs.sqlite3"
        else:
            DB_PATH = _DB_PATH_CANDIDATE
    else:
        DB_PATH = DATA_DIR / "cl_logs.sqlite3"

    # Required independent secrets. Never reuse the same value for both.
    APP_SECRET = os.getenv("APP_SECRET", "").strip()
    DATA_ENCRYPTION_KEY = os.getenv("DATA_ENCRYPTION_KEY", "").strip()

    SESSION_TTL_SECONDS = _int_setting("SESSION_TTL_SECONDS", 60 * 60 * 24 * 14, 300, 60 * 60 * 24 * 90)
    DEVICE_KEY_TTL_SECONDS = _int_setting("DEVICE_KEY_TTL_SECONDS", 60 * 60 * 24 * 90, 3600, 60 * 60 * 24 * 365)
    VERIFICATION_TTL_SECONDS = _int_setting("VERIFICATION_TTL_SECONDS", 600, 60, 1800)
    LOG_RETENTION_DAYS = _int_setting("LOG_RETENTION_DAYS", 30, 1, 3650)
    MAX_CONTENT_LENGTH = _int_setting("MAX_CONTENT_LENGTH", 256 * 1024, 16 * 1024, 2 * 1024 * 1024)

    # Yandex Mail SMTP. Default: implicit TLS on port 465.
    SMTP_SERVER = os.getenv("SMTP_SERVER", "smtp.yandex.com").strip()
    SMTP_PORT = _int_setting("SMTP_PORT", 465, 1, 65535)
    SMTP_SECURITY = os.getenv("SMTP_SECURITY", "ssl").strip().lower()
    SMTP_EMAIL = os.getenv("SMTP_EMAIL", "").strip()
    # Personal @yandex.ru mailboxes use the part before @ as the login.
    # Yandex 360/custom-domain mailboxes can override SMTP_USERNAME with the full address.
    SMTP_USERNAME = os.getenv("SMTP_USERNAME", "").strip() or SMTP_EMAIL.partition("@")[0]
    SMTP_PASSWORD = os.getenv("SMTP_PASSWORD", "").replace(" ", "").strip()
    # Enabled only by run_local.py, which binds the development server to 127.0.0.1.
    LOCAL_DEV_MODE = os.getenv("CL_LOGS_LOCAL_DEV_MODE", "").strip() == "1"

    @classmethod
    def validate_domain(cls) -> None:
        domain = cls.PUBLIC_DOMAIN
        if not domain or domain == "YOUR_DOMAIN" or "YOUR_" in domain:
            raise RuntimeError("Заполните CL_LOGS_DOMAIN в server_config.env (например, logs.example.com)")
        if len(domain) > 253 or not re.fullmatch(
            r"(?=^.{1,253}$)(?!-)[a-z0-9-]{1,63}(?<!-)(?:\.(?!-)[a-z0-9-]{1,63}(?<!-))+",
            domain,
        ):
            raise RuntimeError("CL_LOGS_DOMAIN должен быть доменом без https://, порта и пути")

    @classmethod
    def validate_production(cls) -> None:
        if len(cls.APP_SECRET) < 32 or cls.APP_SECRET.startswith(("REPLACE_", "CHANGE_ME", "YOUR_")):
            raise RuntimeError("Заполните APP_SECRET: случайная строка минимум 32 символа")
        if any(ch.isspace() for ch in cls.APP_SECRET):
            raise RuntimeError("APP_SECRET не должен содержать пробелы или переносы строк")

        raw_key = _decode_data_key(cls.DATA_ENCRYPTION_KEY)
        if len(raw_key) != 32:
            raise RuntimeError("DATA_ENCRYPTION_KEY должен быть URL-safe Base64 ключом ровно из 32 случайных байт")
        if cls.APP_SECRET == cls.DATA_ENCRYPTION_KEY:
            raise RuntimeError("APP_SECRET и DATA_ENCRYPTION_KEY должны быть разными ключами")
        if not cls.SMTP_SERVER or any(ch.isspace() for ch in cls.SMTP_SERVER):
            raise RuntimeError("SMTP_SERVER должен содержать имя SMTP-сервера")
        if cls.SMTP_SECURITY not in {"ssl", "starttls"}:
            raise RuntimeError("SMTP_SECURITY должен быть ssl или starttls")
        if (not cls.SMTP_USERNAME or any(ch.isspace() for ch in cls.SMTP_USERNAME)
                or cls.SMTP_USERNAME.upper().startswith(("YOUR_", "CHANGE_ME", "REPLACE_", "PASTE_"))):
            raise RuntimeError("Заполните SMTP_USERNAME реальным логином почтового ящика без пробелов")

    @classmethod
    def validate_deployment(cls) -> None:
        """Strict checks for an internet-facing deployment; SMS remains optional."""
        cls.validate_production()
        cls.validate_domain()
        if (not re.fullmatch(r"[^\s@]+@[^\s@]+\.[^\s@]+", cls.SMTP_EMAIL)
                or len(cls.SMTP_EMAIL) > 254
                or cls.SMTP_EMAIL.lower().startswith(("change_me", "your_", "your-"))
                or "example." in cls.SMTP_EMAIL.lower()):
            raise RuntimeError("Заполните SMTP_EMAIL — полный адрес ящика Яндекс Почты")
        if not cls.SMTP_PASSWORD or cls.SMTP_PASSWORD.startswith(("YOUR_", "CHANGE_ME", "REPLACE_", "PASTE_")):
            raise RuntimeError("Заполните SMTP_PASSWORD паролем приложения Яндекса, а не обычным паролем аккаунта")
