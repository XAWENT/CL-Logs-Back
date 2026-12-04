# CL-Logs — backend

Backend и веб-кабинет CL-Logs. Этот репозиторий не содержит и не изменяет локальную desktop-программу.

## Что настроено

- Регистрация, подтверждение и вход только по email.
- Отправка писем через Яндекс SMTP (SSL/465 по умолчанию, STARTTLS/587 как альтернатива).
- SMS/Twilio удалены из backend; телефонная регистрация отклоняется сервером.
- Домен по умолчанию: `cl-logs.ru`.
- Устройства, ключи, приём зашифрованных логов и веб-кабинет сохранены.
- Секреты и SQLite остаются вне публичных директорий.

## Параметры Яндекс Почты

В `server_config.env` укажите:

```dotenv
SMTP_SERVER=smtp.yandex.com
SMTP_PORT=465
SMTP_SECURITY=ssl
SMTP_EMAIL=ваш-ящик@yandex.ru
SMTP_PASSWORD=пароль-приложения-Яндекса
```

Создайте пароль приложения для Почты в настройках Яндекс ID. Не используйте основной пароль учётной записи. Для варианта STARTTLS задайте `SMTP_PORT=587` и `SMTP_SECURITY=starttls`.

## Локальный запуск на Windows

Для запуска backend и веб-кабинета на том же компьютере, где работает desktop-клиент, смотри [LOCAL_WINDOWS.md](LOCAL_WINDOWS.md). Используются `setup_local_windows.bat` и `start_local_windows.bat`; стартовый файл сам проверяет и устанавливает отсутствующие зависимости, вывод установки сохраняется в `windows_install.log`; адрес — `http://127.0.0.1:8042`. Данные SQLite хранятся в `%LOCALAPPDATA%/CL-Logs/data`, SMTP имеет отдельный `SMTP_USERNAME`, а `scripts/test_smtp.py` проверяет авторизацию и отправляет тестовое письмо. Публичный домен, Nginx и Certbot не нужны. Яндекс SMTP сохраняется.

## Быстрый запуск на Ubuntu 24.04

Полная последовательность команд с Nginx, Let's Encrypt и systemd находится в [DEPLOY_UBUNTU_2404.md](DEPLOY_UBUNTU_2404.md). Кратко:

```bash
sudo apt update
sudo apt install -y git python3 python3-venv nginx certbot
sudo useradd --system --home-dir /opt/cl-logs-server --shell /usr/sbin/nologin clogs
sudo git clone https://github.com/XAWENT/CL-Logs-Back.git /opt/cl-logs-server
sudo install -d -o clogs -g clogs -m 700 /var/lib/cl-logs
cd /opt/cl-logs-server
sudo python3 -m venv .venv
sudo .venv/bin/python -m pip install -r requirements.txt
sudo cp server_config.env.example server_config.env
sudo nano server_config.env
sudo .venv/bin/python scripts/check_config.py
```

После настройки Nginx и systemd проверьте `https://cl-logs.ru/health`.

## Секреты и резервные копии

Сгенерируйте два независимых значения:

```bash
python3 -c 'import secrets; print(secrets.token_urlsafe(48))'
python3 -c 'import secrets,base64; print(base64.urlsafe_b64encode(secrets.token_bytes(32)).decode())'
```

Первое значение вставьте в `APP_SECRET`, второе — в `DATA_ENCRYPTION_KEY`. Сохраните резервную копию `DATA_ENCRYPTION_KEY` отдельно от сервера: потеря ключа делает зашифрованные данные нечитаемыми. Файл `server_config.env` не добавляйте в Git.

## Тесты

```bash
python3 -m venv .venv
. .venv/bin/activate
pip install -r requirements.txt
python -m unittest discover -s tests -v
```

## Основные API-маршруты

| Метод | Маршрут | Назначение |
|---|---|---|
| `POST` | `/api/v1/auth/register` | Регистрация по email |
| `POST` | `/api/v1/auth/verify` | Подтверждение email-кодом |
| `POST` | `/api/v1/auth/resend` | Повторная отправка кода |
| `POST` | `/api/v1/auth/login` | Вход |
| `GET/POST` | `/api/v1/devices` | Просмотр и создание ключей устройств |
| `DELETE` | `/api/v1/devices/<id>` | Отзыв ключа устройства |
| `POST` | `/api/v1/ingest` | Приём зашифрованных событий |
| `GET` | `/api/v1/logs` | Просмотр логов |
| `GET` | `/health` | Проверка состояния |

## Важно

Не публикуйте `server_config.env`, ключи устройств, пароли приложений и резервные ключи. Для обновления сервера: `cd /opt/cl-logs-server && sudo git pull --ff-only && sudo systemctl restart cl-logs`.
