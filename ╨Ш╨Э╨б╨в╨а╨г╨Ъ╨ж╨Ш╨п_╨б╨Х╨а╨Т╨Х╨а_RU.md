# CL-Logs Server — инструкция по настройке и запуску

## Главное: меняется один конфигурационный файл

В бэкенде создан отдельный файл `server_config.env`. В нём собраны все персональные настройки, которые нужно заменить перед запуском. **Не нужно искать домен, пароль Gmail или ключи по исходникам Python.**

1. Скопируйте шаблон:

   ```bash
   cp server_config.env.example server_config.env
   ```

2. Откройте его:

   ```bash
   nano server_config.env
   ```

3. Замените поля, отмеченные `[ОБЯЗАТЕЛЬНО ЗАМЕНИТЬ]`:

| Поле | Что вписать |
|---|---|
| `CL_LOGS_DOMAIN` | Ваш домен, например `logs.mydomain.com`, без `https://` |
| `APP_SECRET` | Случайная строка от 32 символов |
| `DATA_ENCRYPTION_KEY` | Отдельный случайный ключ из 32 байт в Base64 |
| `SMTP_EMAIL` | Gmail-адрес, с которого отправлять коды |
| `SMTP_PASSWORD` | Пароль приложения Google |

4. Сгенерируйте ключи двумя командами. Они должны быть разными:

   ```bash
   python3 -c "import secrets; print(secrets.token_urlsafe(48))"
   python3 -c "import secrets,base64; print(base64.urlsafe_b64encode(secrets.token_bytes(32)).decode())"
   ```

   Первую строку вставьте в `APP_SECRET`, вторую — в `DATA_ENCRYPTION_KEY`. Сохраните резервную копию `DATA_ENCRYPTION_KEY` в надёжном месте отдельно от сервера.

5. Для SMS (необязательно) заполните все три поля `TWILIO_*`. Если подтверждение по телефону не нужно, оставьте все три пустыми. Gmail отправляет только email, не SMS.

6. Проверьте конфигурацию:

   ```bash
   python3 scripts/check_config.py
   ```

   Скрипт проверяет наличие обязательных параметров, домен, Gmail и формат ключей. Значения секретов не выводятся в терминал.

## Генерация Nginx-конфигурации

Домен из `CL_LOGS_DOMAIN` автоматически подставляется в конфигурацию Nginx. После изменения домена запустите:

```bash
python3 scripts/render_nginx.py
```

Готовые файлы появятся здесь:

- `deploy/generated/nginx-http-bootstrap.conf` — временная конфигурация для получения TLS-сертификата.
- `deploy/generated/nginx.conf` — основная HTTPS-конфигурация.

Не редактируйте шаблоны вручную. Измените домен в `server_config.env` и повторно выполните генератор.

## Установка на Linux-хост

Пример для Ubuntu/Debian:

```bash
sudo apt update
sudo apt install -y python3 python3-venv nginx certbot
sudo useradd --system --home /opt/cl-logs-server --shell /usr/sbin/nologin clogs
sudo install -d -o root -g clogs -m 750 /opt/cl-logs-server
sudo install -d -o clogs -g clogs -m 700 /var/lib/cl-logs
```

Скопируйте содержимое каталога `CL-Logs-Server-main` в `/opt/cl-logs-server`, затем:

```bash
cd /opt/cl-logs-server
sudo python3 -m venv .venv
sudo .venv/bin/pip install -r requirements.txt
sudo cp server_config.env.example server_config.env
sudo nano server_config.env
sudo .venv/bin/python scripts/check_config.py
```

После заполнения конфига закройте права доступа:

```bash
sudo chown -R root:clogs /opt/cl-logs-server
sudo chmod -R u=rwX,g=rX,o= /opt/cl-logs-server
sudo chown root:clogs /opt/cl-logs-server/server_config.env
sudo chmod 640 /opt/cl-logs-server/server_config.env
sudo chown clogs:clogs /var/lib/cl-logs
sudo chmod 700 /var/lib/cl-logs
```

## DNS, HTTPS и Nginx

Создайте DNS A/AAAA-запись для домена из `CL_LOGS_DOMAIN`, указывающую на IP вашего хоста. Затем сгенерируйте конфиги:

```bash
sudo .venv/bin/python scripts/render_nginx.py
sudo mkdir -p /var/www/certbot
```

Сначала установите `deploy/generated/nginx-http-bootstrap.conf` как сайт Nginx. Получите сертификат (в команде укажите тот же домен, что в `CL_LOGS_DOMAIN`):

```bash
sudo certbot certonly --webroot -w /var/www/certbot -d YOUR_DOMAIN
```

Затем установите `deploy/generated/nginx.conf` как основную конфигурацию и выполните:

```bash
sudo nginx -t
sudo systemctl reload nginx
```

Nginx проксирует запросы только на `127.0.0.1:8042`. Не открывайте порт `8042` наружу.

## Запуск через systemd

Скопируйте `systemd/cl-logs.service` в `/etc/systemd/system/cl-logs.service`, затем:

```bash
sudo systemctl daemon-reload
sudo systemctl enable --now cl-logs
sudo systemctl status cl-logs
```

Шаблон systemd предполагает пути `/opt/cl-logs-server` и `/var/lib/cl-logs`. Если вы используете другие пути, измените `WorkingDirectory`, `EnvironmentFile`, `ExecStart` и `ReadWritePaths` в unit-файле.

Проверьте `https://ВАШ_ДОМЕН/health`. Должен вернуться JSON со статусом `ok`.

## Запуск через Docker

В каталоге проекта создайте и заполните `server_config.env`, затем:

```bash
docker compose up -d --build
```

Контейнерная база данных хранится в Docker volume `cl_logs_data`; сам порт приложения доступен на хосте только через `127.0.0.1:8042`. Для внешнего доступа нужен Nginx или другой TLS reverse proxy.

## Подключение локальной программы

В PowerShell на компьютере с CL-Logs задайте адрес сервера:

```powershell
$env:CL_LOGS_NOTIFICATION_URL = "https://ВАШ_ДОМЕН"
```

В веб-кабинете зарегистрируйтесь, подтвердите адрес, войдите и откройте «Устройства и ключи». Создайте ключ устройства, скопируйте его один раз и вставьте в прежнее поле `user_hash` локальной программы. Используйте именно новый ключ `cld_...`; старые Telegram-хэши не подходят.

## Что нельзя терять или менять без миграции

- `DATA_ENCRYPTION_KEY` — ключ шифрования контактов и логов в SQLite. При потере данные нельзя расшифровать.
- `APP_SECRET` — его смена сбросит часть действующих проверочных кодов/ограничителей; задайте постоянное значение.
- `server_config.env` — не отправляйте его в чаты, не публикуйте, не добавляйте в Git. Резервную копию храните зашифрованной.

Старые секреты из прежних архивов считайте раскрытыми и замените. Старую БД не переносите без отдельного аудита.

## Граница защиты

Передача защищена HTTPS и AES-GCM-конвертом на уровне события. В базе контакты и поля логов хранятся зашифрованными. Это защищает файл SQLite при утечке базы без ключа. Это не сквозное шифрование против администратора удалённого сервера: работающему приложению нужен доступ к ключам для обработки событий. Используйте шифрование диска, закрытые права и отдельные резервные копии.
