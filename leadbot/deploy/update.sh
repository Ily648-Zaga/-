#!/usr/bin/env bash
# Обновление программы до свежей версии из git.
# Запуск из папки, куда вы клонировали репозиторий:   sudo bash leadbot/deploy/update.sh
set -euo pipefail

SRC_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
APP_DIR="${APP_DIR:-/opt/leadbot}"

[ "$(id -u)" -eq 0 ] || { echo "Запустите через sudo"; exit 1; }

echo "==> Резервная копия перед обновлением…"
if [ -x "$APP_DIR/deploy/backup.sh" ]; then
    runuser -u leadbot -- env APP_DIR="$APP_DIR" "$APP_DIR/deploy/backup.sh" || true
fi

echo "==> Скачиваю свежую версию…"
git -C "$SRC_DIR/.." pull --ff-only

echo "==> Устанавливаю…"
bash "$SRC_DIR/deploy/install.sh"
