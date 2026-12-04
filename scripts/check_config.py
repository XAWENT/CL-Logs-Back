#!/usr/bin/env python3
"""Validate the single editable backend config without printing secrets."""
from __future__ import annotations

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
    print("INFO: регистрация и подтверждение работают только по email; SMS отключены")
    print("Проверка конфигурации завершена успешно. Значения секретов не выводились.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
