# CL-Logs — запуск backend локально на Windows

Этот режим запускает сайт и API на том же Windows-компьютере, где работает desktop-клиент CL-Logs.

- Адрес кабинета: `http://127.0.0.1:8042`
- API: `http://127.0.0.1:8042/api/v1`
- Backend слушает только `127.0.0.1`, не публикуется в интернет и не доступен другим компьютерам в сети.
- Яндекс SMTP остаётся включённым для подтверждения регистрации и уведомлений.
- SMS/Twilio отключены.
- Данные SQLite хранятся в `%LOCALAPPDATA%\\CL-Logs\\data`, вне Desktop/Documents.

Для локального режима не нужны VPS, домен, Nginx, Certbot, NAT или SSL-сертификат.

## 1. Получить код

Установи Python 3.12 или новее и Git for Windows, затем в CMD выполни:

```cmd
cd /d %USERPROFILE%
git clone https://github.com/XAWENT/CL-Logs-Back.git
cd CL-Logs-Back
```

Если каталог уже существует и это Git-клон репозитория:

```cmd
cd /d %USERPROFILE%\CL-Logs-Back
git pull --ff-only
```

## 2. Установить зависимости

Дважды щёлкни `setup_local_windows.bat` или выполни его из CMD:

```cmd
setup_local_windows.bat
```

Скрипт создаёт виртуальное окружение, устанавливает зависимости из `requirements.txt` с готовыми бинарными пакетами и проверяет импорты Flask, Waitress, Cryptography и python-dotenv. Установка отображается в окне и дублируется в `windows_install.log`.

## 3. Заполнить локальную конфигурацию

Открой:

```cmd
notepad server_config.env
```

Сгенерируй два отдельных ключа в CMD:

```cmd
python3 -c "import secrets; print(secrets.token_urlsafe(48))"
python3 -c "import secrets,base64; print(base64.urlsafe_b64encode(secrets.token_bytes(32)).decode())"
```

Первый результат вставь в `APP_SECRET`, второй — в `DATA_ENCRYPTION_KEY`.

Заполни почтовые настройки:

```dotenv
CL_LOGS_DOMAIN=cl-logs.local
APP_SECRET=НОВЫЙ_СЛУЧАЙНЫЙ_СЕКРЕТ
DATA_ENCRYPTION_KEY=НОВЫЙ_КЛЮЧ_BASE64
SMTP_SERVER=smtp.yandex.com
SMTP_PORT=465
SMTP_SECURITY=ssl
SMTP_EMAIL=ТВОЙ_ЯЩИК@yandex.ru
SMTP_USERNAME=x4went
SMTP_PASSWORD=ПАРОЛЬ_ПРИЛОЖЕНИЯ_ЯНДЕКСА
CL_LOGS_DATA_DIR=%LOCALAPPDATA%/CL-Logs/data
```

Для обычного ящика `@yandex.ru` логин SMTP — часть адреса до `@` (например, `x4went`); для Яндекс 360 с доменом организации укажи полный адрес. Используй пароль приложения Яндекс Почты, не обычный пароль от аккаунта. В настройках «Почтовые программы» включи доступ почтовых клиентов и пароли приложений. Официальная инструкция: https://yandex.ru/support/yandex-360/customers/mail/ru/mail-clients/others. Реальный файл `server_config.env` не отправляй в чаты и не добавляй в Git.

Для обычного ящика `@yandex.ru` используй логин до символа `@` (например, `x4went`). Актуальный сервер Яндекса для исходящей почты — `smtp.yandex.com`, SSL/465. В параметрах Яндекс Почты включи доступ по IMAP для почтовых клиентов и «Пароли приложений и OAuth-токены», создай пароль приложения типа «Почта».\n\nЕсли используется STARTTLS, вместо двух параметров порта и защиты укажи:

```dotenv
SMTP_PORT=587
SMTP_SECURITY=starttls
```

## 4. Запустить backend

Запусти:

```cmd
start_local_windows.bat
```

Окно должно оставаться открытым. Открой браузер на том же компьютере:

```text
http://127.0.0.1:8042
```

Health check:

```cmd
curl.exe http://127.0.0.1:8042/health
```

Ожидается:

```json
{"service":"cl-logs","status":"ok"}
```

Остановка — `Ctrl+C` в окне backend.

## 5. Подключить desktop-клиент на этом же компьютере

В CMD выполни:

```cmd
setx CL_LOGS_NOTIFICATION_URL "http://127.0.0.1:8042"
```

Закрой desktop-программу и запусти её снова: `setx` применяется к новым процессам.

Затем в браузерном кабинете:

1. Создай аккаунт по email.
2. Подтверди код из письма Яндекса.
3. Войди в кабинет.
4. Открой «Устройства и ключи» и создай ключ устройства.
5. Скопируй ключ один раз и вставь его в предназначенное для этого поле desktop-клиента (в текущей инструкции клиента это поле `user_hash`).

Desktop-клиент и backend должны работать на одном Windows-компьютере. Адрес `127.0.0.1` указывает на локальную машину и не работает как общий адрес для другого компьютера.

**Совместимость конкретной версии desktop-клиента нужно сверить с его репозиторием.** Backend сохраняет API `/api/v1/ingest` и текущий формат зашифрованного пакета. Если клиент проверяет обязательный HTTPS или имеет другой формат данных, его потребуется отдельно адаптировать.

## 6. Если не запускается

Проверка Python:

```cmd
python3 --version
.venv\Scripts\python.exe -m pip show Flask waitress cryptography python-dotenv
```

Проверка конфигурации и реальной записи SQLite:

```cmd
.venv\Scripts\python.exe scripts\check_config.py
```

Проверка Яндекс SMTP: скрипт выполнит вход и отправит одно тестовое письмо на адрес из `SMTP_EMAIL`. Пароль не выводится. В локальном запуске, если SMTP не работает, код подтверждения дополнительно появится только в окне `start_local_windows.bat`, чтобы можно было завершить тест регистрации:

```cmd
.venv\Scripts\python.exe scripts\test_smtp.py
```

Проверка занятого порта:

```cmd
netstat -ano | findstr :8042
```

Если порт занят, закрой другой процесс, использующий 8042, либо согласуй другой порт одновременно в `run_local.py` и настройке desktop-клиента.

## 7. Важные ограничения

- Локальный backend доступен только на этом компьютере, пока он включён и запущен.
- При выключении компьютера desktop-клиент не сможет отправлять логи в backend.
- Это локальная конфигурация без публичного HTTPS. Не перенаправляй порт 8042 на роутере и не меняй bind с `127.0.0.1` на `0.0.0.0`.
- Папку `%LOCALAPPDATA%\\CL-Logs\\data` и файл `server_config.env` нужно резервировать. Без `DATA_ENCRYPTION_KEY` сохранённые зашифрованные данные не восстановить.
- Для полноценной проверки интеграции пришли ссылку на отдельный GitHub-репозиторий desktop-клиента: тогда можно сверить URL, ключ и формат шифрования по фактическому коду.
