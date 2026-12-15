# ping-notify

Лёгкая утилита на Python 3 без внешних зависимостей для мониторинга доступности хостов по ICMP ping с уведомлениями в Discord и Telegram.

## Возможности

- Проверка списка хостов с заданным интервалом (по умолчанию 30 сек).
- Поддержка понятных имён для хостов (`{"name": "свитч подвал", "host": "192.168.1.10"}`) и простых строк (`"1.1.1.1"`).
- Уведомления после 3 неудачных проверок подряд (`fail_threshold`, по умолчанию `3`) при падении (`Host unreachable: ...`) и при восстановлении (`Host back online: ...`) без спама на каждую проверку.
- Отправка в Discord Webhook и Telegram Bot API (`sendMessage`), любой канал можно не заполнять.
- Совместимость с Python 3.9+ (только стандартная библиотека).

## Настройка и запуск

```bash
cp config.example.json config.json
# заполните hosts, discord_webhook и/или telegram (bot_token, chat_id)
python3 ping_notify.py
# или с явным путём к конфигу:
python3 ping_notify.py /path/to/config.json
```

## Установка как systemd-сервис (Linux, автозапуск до логина)

```bash
sudo useradd -r -s /usr/sbin/nologin ping-notify
sudo mkdir -p /opt/ping-notify
sudo cp ping_notify.py config.example.json /opt/ping-notify/
sudo cp /opt/ping-notify/config.example.json /opt/ping-notify/config.json
# отредактируйте /opt/ping-notify/config.json

sudo chown -R ping-notify:ping-notify /opt/ping-notify
sudo chmod 600 /opt/ping-notify/config.json

sudo cp ping-notify.service /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable --now ping-notify.service
```

Логи:
```bash
journalctl -u ping-notify.service -f
```

## Тесты

```bash
python3 -m unittest -v test_ping_notify.py
```
