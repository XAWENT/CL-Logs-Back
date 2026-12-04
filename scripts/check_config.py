#!/usr/bin/env python3
"""Validate the single editable backend config without printing secrets."""
from __future__ import annotations

import sqlite3
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
try:
    from config import Config  # noqa: E402
except RuntimeError as exc:
    print(f"ОШИБКА: {exc}")
    raise SystemExit(2)


def main() -> int:
    if Config.CONFIG_FILE is None:
        print("ОШИБКА: не найден server_config.env (создайте его из server_config.env.example).")
        return 2

    print(f"Конфиг: {Config.CONFIG_FILE}")
    try:
        Config.validate_deployment()
    except RuntimeError as exc:
        print(f"ОШИБКА: {exc}")
        return 2

    print("OK: домен задан")
    print("OK: APP_SECRET и DATA_ENCRYPTION_KEY корректны и независимы по назначению")
    print(f"OK: Яндекс SMTP задан ({Config.SMTP_EMAIL}, {Config.SMTP_SERVER}:{Config.SMTP_PORT}/{Config.SMTP_SECURITY})")
    print(f"OK: каталог данных — {Config.DATA_DIR}")
    try:
        if Config.DB_PATH.exists() and Config.DB_PATH.is_dir():
            print("ОШИБКА: CL_LOGS_DB_PATH указывает на папку, а не на файл базы данных.")
            print("Удалите CL_LOGS_DB_PATH из server_config.env или укажите полный путь к cl_logs.sqlite3.")
            return 2
        Config.DB_PATH.parent.mkdir(parents=True, exist_ok=True)
        probe = Config.DB_PATH.with_name(Config.DB_PATH.name + ".write-test")
        conn = sqlite3.connect(probe, timeout=5)
        try:
            conn.execute("CREATE TABLE IF NOT EXISTS write_probe (value INTEGER)")
            conn.commit()
        finally:
            conn.close()
        probe.unlink(missing_ok=True)
    except (OSError, sqlite3.Error) as exc:
        print(f"ОШИБКА: SQLite не может записывать в каталог базы ({type(exc).__name__}).")
        print("Перенесите CL_LOGS_DATA_DIR в %LOCALAPPDATA%/CL-Logs/data и повторите проверку.")
        return 2
    print(f"OK: SQLite доступна для записи (файл: {Config.DB_PATH})")
    print("INFO: регистрация и подтверждение работают только по email; SMS отключены")
    print("Проверка конфигурации завершена успешно. Значения секретов не выводились.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
