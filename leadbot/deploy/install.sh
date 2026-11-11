#!/usr/bin/env bash
# Установка «ИИ-администратора заявок» на сервер Ubuntu/Debian.
# Запуск из папки leadbot:   sudo bash deploy/install.sh
# Повторный запуск безопасен: настройки (.env) и база данных сохраняются.
set -euo pipefail

APP_DIR="${APP_DIR:-/opt/leadbot}"
APP_USER="${APP_USER:-leadbot}"
NO_SYSTEMD="${NO_SYSTEMD:-0}"   # 1 — не ставить службу (для проверки установки)
SKIP_APT="${SKIP_APT:-0}"       # 1 — не ставить системные пакеты
SRC_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"

say()  { printf '\n\033[1;32m==> %s\033[0m\n' "$*"; }
warn() { printf '\n\033[1;33m!!  %s\033[0m\n' "$*"; }
die()  { printf '\n\033[1;31mОшибка: %s\033[0m\n' "$*"; exit 1; }

[ "$(id -u)" -eq 0 ] || die "запустите через sudo: sudo bash deploy/install.sh"
[ -f "$SRC_DIR/leadbot/__main__.py" ] || die "не найдена программа рядом со скриптом ($SRC_DIR)"

say "Устанавливаю системные пакеты (python3, venv)…"
if [ "$SKIP_APT" != "1" ] && command -v apt-get >/dev/null 2>&1; then
    export DEBIAN_FRONTEND=noninteractive
    apt-get update -y -q
    apt-get install -y -q python3 python3-venv python3-pip ca-certificates
else
    command -v python3 >/dev/null 2>&1 || die "нет python3 и apt-get — установите Python 3.10+ вручную"
fi
python3 -c 'import sys; sys.exit(0 if sys.version_info >= (3, 10) else 1)' \
    || die "нужен Python 3.10 или новее (сейчас: $(python3 --version))"

say "Создаю пользователя $APP_USER и папку $APP_DIR…"
if ! id "$APP_USER" >/dev/null 2>&1; then
    useradd --system --home-dir "$APP_DIR" --shell /usr/sbin/nologin "$APP_USER"
fi
mkdir -p "$APP_DIR"

say "Копирую программу…"
if [ "$SRC_DIR" != "$APP_DIR" ]; then
    # код заменяем целиком, настройки (.env), база (data) и копии (backups) не трогаются
    rm -rf "$APP_DIR/leadbot" "$APP_DIR/deploy" "$APP_DIR/docs" "$APP_DIR/examples" "$APP_DIR/sales"
    tar -C "$SRC_DIR" \
        --exclude='./.env' --exclude='./data' --exclude='./backups' --exclude='./.venv' \
        --exclude='__pycache__' --exclude='.pytest_cache' --exclude='./tests' \
        -cf - . | tar -C "$APP_DIR" -xf -
fi
mkdir -p "$APP_DIR/data" "$APP_DIR/backups"

say "Ставлю зависимости в отдельное окружение…"
[ -x "$APP_DIR/.venv/bin/python" ] || python3 -m venv "$APP_DIR/.venv"
"$APP_DIR/.venv/bin/pip" install -q --upgrade pip
"$APP_DIR/.venv/bin/pip" install -q -r "$APP_DIR/requirements.txt"

ENV_FILE="$APP_DIR/.env"
PASSWORD_CREATED=""
if [ ! -f "$ENV_FILE" ]; then
    say "Создаю файл настроек $ENV_FILE…"
    cp "$APP_DIR/.env.example" "$ENV_FILE"
    PASSWORD_CREATED="$("$APP_DIR/.venv/bin/python" -c 'import secrets; print(secrets.token_urlsafe(12))')"
    TOKEN=""
    if [ -t 0 ]; then
        echo
        echo "Вставьте токен ВАШЕГО админ-бота от @BotFather и нажмите Enter"
        echo "(можно пропустить и вписать позже в $ENV_FILE):"
        read -r TOKEN || true
    fi
    "$APP_DIR/.venv/bin/python" - "$ENV_FILE" "$TOKEN" "$PASSWORD_CREATED" <<'PY'
import sys
path, token, password = sys.argv[1], sys.argv[2].strip(), sys.argv[3]
lines = open(path, encoding="utf-8").read().splitlines()
out = []
for line in lines:
    if line.startswith("ADMIN_BOT_TOKEN=") and token:
        line = f"ADMIN_BOT_TOKEN={token}"
    elif line.startswith("ADMIN_PASSWORD="):
        line = f"ADMIN_PASSWORD={password}"
    out.append(line)
open(path, "w", encoding="utf-8").write("\n".join(out) + "\n")
PY
fi

chown -R "$APP_USER:$APP_USER" "$APP_DIR"
chmod 700 "$APP_DIR/data" "$APP_DIR/backups"
chmod 600 "$ENV_FILE"
chmod +x "$APP_DIR/deploy/"*.sh

say "Настраиваю ежедневную резервную копию базы (03:30)…"
if [ -d /etc/cron.d ]; then
    cat > /etc/cron.d/leadbot-backup <<CRON
30 3 * * * $APP_USER APP_DIR=$APP_DIR $APP_DIR/deploy/backup.sh >/dev/null 2>&1
CRON
    chmod 644 /etc/cron.d/leadbot-backup
else
    warn "нет /etc/cron.d — резервные копии делайте вручную: $APP_DIR/deploy/backup.sh"
fi

show_password() {
    if [ -n "$PASSWORD_CREATED" ]; then
        echo
        echo "Пароль администратора: $PASSWORD_CREATED  (сохраните его)"
        echo "Когда сервис запустится, отправьте своему админ-боту:  /login $PASSWORD_CREATED"
    else
        echo "Пароль администратора — в файле $ENV_FILE (строка ADMIN_PASSWORD)."
    fi
}

if grep -q '^ADMIN_BOT_TOKEN=$' "$ENV_FILE"; then
    show_password
    warn "В $ENV_FILE не заполнен ADMIN_BOT_TOKEN. Впишите его: sudo nano $ENV_FILE"
    warn "и запустите установку ещё раз."
    exit 0
fi

say "Проверяю настройки…"
if ! runuser -u "$APP_USER" -- bash -c "cd '$APP_DIR' && .venv/bin/python -m leadbot check"; then
    warn "Проверка нашла ошибки — исправьте $ENV_FILE и запустите установку ещё раз."
    exit 1
fi

if [ "$NO_SYSTEMD" = "1" ] || ! command -v systemctl >/dev/null 2>&1; then
    warn "Служба не установлена. Запуск вручную: runuser -u $APP_USER -- bash -c 'cd $APP_DIR && .venv/bin/python -m leadbot run'"
else
    say "Запускаю службу leadbot (автозапуск после перезагрузки)…"
    sed "s#/opt/leadbot#$APP_DIR#g; s#^User=leadbot#User=$APP_USER#; s#^Group=leadbot#Group=$APP_USER#" \
        "$APP_DIR/deploy/leadbot.service" > /etc/systemd/system/leadbot.service
    systemctl daemon-reload
    systemctl enable leadbot >/dev/null 2>&1
    systemctl restart leadbot
    sleep 3
    systemctl --no-pager --lines=5 status leadbot || true
fi

echo
say "Готово!"
show_password
echo "Логи: sudo journalctl -u leadbot -f"
