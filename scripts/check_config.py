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
    print(f"OK: Gmail SMTP задан ({Config.SMTP_EMAIL})")
    print(f"OK: каталог данных — {Config.DATA_DIR}")
    if Config.TWILIO_ACCOUNT_SID:
        print("OK: SMS-интеграция Twilio заполнена")
    else:
        print("INFO: SMS отключены; регистрация по email работает через Gmail")
    print("Проверка конфигурации завершена успешно. Значения секретов не выводились.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
