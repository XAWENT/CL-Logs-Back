# Развёртывание CL-Logs на Ubuntu 24.04

Инструкция рассчитана на чистый сервер, домен `cl-logs.ru` и текущий backend-репозиторий. Desktop-программа не затрагивается.

## 1. DNS

В панели DNS домена создайте A-запись:

- Имя: `@`
- Значение: публичный IPv4 нового сервера

Запись `www` добавляйте только при необходимости и только если у неё настроено корректное перенаправление. AAAA-запись создавайте, только если на сервере действительно настроен IPv6.

Убедитесь, что домен указывает на новый сервер. На сервере должны быть доступны входящие TCP-порты 22, 80 и 443.

## 2. Установка пакетов и получение исходников

```bash
sudo apt update && sudo apt -y upgrade
sudo apt install -y git python3 python3-venv python3-pip nginx certbot
sudo useradd --system --home-dir /opt/cl-logs-server --shell /usr/sbin/nologin clogs
sudo git clone https://github.com/XAWENT/CL-Logs-Back.git /opt/cl-logs-server
sudo chown -R root:clogs /opt/cl-logs-server
sudo chmod -R u=rwX,g=rX,o= /opt/cl-logs-server
sudo install -d -o clogs -g clogs -m 700 /var/lib/cl-logs
cd /opt/cl-logs-server
sudo python3 -m venv .venv
sudo .venv/bin/pip install --upgrade pip
sudo .venv/bin/pip install -r requirements.txt
```

## 3. Секреты и Яндекс SMTP

Создайте независимые ключи. Выполните команды и сохраните вывод в менеджере паролей:

```bash
python3 -c 'import secrets; print(secrets.token_urlsafe(48))'
python3 -c 'import secrets,base64; print(base64.urlsafe_b64encode(secrets.token_bytes(32)).decode())'
```

Создайте конфиг и откройте его:

```bash
cd /opt/cl-logs-server
sudo cp server_config.env.example server_config.env
sudo nano server_config.env
```

Впишите собственные значения:

```dotenv
CL_LOGS_DOMAIN=cl-logs.ru
APP_SECRET=СЮДА_ПЕРВЫЙ_СЛУЧАЙНЫЙ_КЛЮЧ
DATA_ENCRYPTION_KEY=СЮДА_ВТОРОЙ_BASE64_КЛЮЧ
SMTP_SERVER=smtp.yandex.ru
SMTP_PORT=465
SMTP_SECURITY=ssl
SMTP_EMAIL=ВАШ_ЯЩИК@yandex.ru
SMTP_PASSWORD=ПАРОЛЬ_ПРИЛОЖЕНИЯ_ЯНДЕКСА
CL_LOGS_DATA_DIR=/var/lib/cl-logs
```

Пароль приложения создайте в Яндекс ID для типа «Почта». Используйте полный адрес ящика в `SMTP_EMAIL`. В настройках Яндекс Почты также проверьте, что разрешён доступ почтовых клиентов и пароли приложений. Официальная инструкция: https://yandex.ru/support/yandex-360/business/mail/ru/mail-clients/others

Основные параметры SMTP: `smtp.yandex.ru`, SSL, порт `465`. Альтернатива — STARTTLS на порту `587`: `SMTP_PORT=587` и `SMTP_SECURITY=starttls`.

Ограничьте доступ к файлу и проверьте конфигурацию:

```bash
sudo chown root:clogs /opt/cl-logs-server/server_config.env
sudo chmod 640 /opt/cl-logs-server/server_config.env
cd /opt/cl-logs-server
sudo -u clogs .venv/bin/python scripts/check_config.py
```

Проверка не выводит пароль SMTP или секретные ключи. Если она сообщает об ошибке, исправьте только `server_config.env` и повторите проверку.

## 4. Первый Nginx-конфиг и сертификат HTTPS

Сгенерируйте конфиги:

```bash
cd /opt/cl-logs-server
sudo .venv/bin/python scripts/render_nginx.py
sudo mkdir -p /var/www/certbot
sudo cp deploy/generated/nginx-http-bootstrap.conf /etc/nginx/sites-available/cl-logs
sudo ln -sfn /etc/nginx/sites-available/cl-logs /etc/nginx/sites-enabled/cl-logs
sudo nginx -t
sudo systemctl enable --now nginx
sudo systemctl reload nginx
```

Получите сертификат:

```bash
sudo certbot certonly --webroot -w /var/www/certbot -d cl-logs.ru
```

Замените временный HTTP-only конфиг на HTTPS-конфиг:

```bash
cd /opt/cl-logs-server
sudo cp deploy/generated/nginx.conf /etc/nginx/sites-available/cl-logs
sudo nginx -t
sudo systemctl reload nginx
```

Проверьте автоматическое обновление сертификата:

```bash
sudo certbot renew --dry-run
```

## 5. Запуск systemd-сервиса

```bash
sudo cp /opt/cl-logs-server/systemd/cl-logs.service /etc/systemd/system/cl-logs.service
sudo systemctl daemon-reload
sudo systemctl enable --now cl-logs
sudo systemctl status cl-logs --no-pager
```

Логи сервиса:

```bash
sudo journalctl -u cl-logs -n 100 --no-pager
sudo journalctl -u cl-logs -f
```

## 6. Firewall и проверка

Если используете UFW:

```bash
sudo ufw allow OpenSSH
sudo ufw allow 80/tcp
sudo ufw allow 443/tcp
sudo ufw enable
sudo ufw status
```

Порт `8042` наружу не открывайте: Gunicorn слушает только `127.0.0.1:8042`, а внешний трафик принимает Nginx.

Проверка:

```bash
curl -fsS https://cl-logs.ru/health
```

Должен вернуться JSON со статусом `ok`. После этого откройте `https://cl-logs.ru`, зарегистрируйте тестовый email и проверьте получение кода подтверждения.

## 7. Обновление backend в будущем

```bash
cd /opt/cl-logs-server
sudo git pull --ff-only
sudo .venv/bin/pip install -r requirements.txt
sudo systemctl restart cl-logs
sudo systemctl status cl-logs --no-pager
curl -fsS https://cl-logs.ru/health
```

## 8. Резервные копии

Резервируйте вместе, но храните отдельно:

- `/var/lib/cl-logs/cl_logs.sqlite3` — база данных;
- `server_config.env` — конфигурация и секреты;
- значение `DATA_ENCRYPTION_KEY` — без него зашифрованные данные нельзя расшифровать.

Не меняйте `DATA_ENCRYPTION_KEY` на уже работающем проекте без отдельной миграции данных. Не публикуйте `server_config.env` и не помещайте его в Git.
