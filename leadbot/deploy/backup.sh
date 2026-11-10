#!/usr/bin/env bash
# Резервная копия базы данных. Хранит последние 14 копий в папке backups.
# Вручную: sudo runuser -u leadbot -- /opt/leadbot/deploy/backup.sh
set -euo pipefail

APP_DIR="${APP_DIR:-/opt/leadbot}"
KEEP="${KEEP:-14}"
DB="$APP_DIR/data/leadbot.sqlite3"
DEST="$APP_DIR/backups"

[ -f "$DB" ] || { echo "База $DB не найдена"; exit 0; }
mkdir -p "$DEST"
STAMP="$(date +%Y-%m-%d_%H%M)"
TARGET="$DEST/leadbot_$STAMP.sqlite3"

# безопасная копия работающей базы через встроенный механизм SQLite
"$APP_DIR/.venv/bin/python" - "$DB" "$TARGET" <<'PY'
import sqlite3, sys
src = sqlite3.connect(sys.argv[1])
dst = sqlite3.connect(sys.argv[2])
with dst:
    src.backup(dst)
dst.close()
src.close()
PY
gzip -f "$TARGET"
chmod 600 "$TARGET.gz"

# удаляем старые копии
ls -1t "$DEST"/leadbot_*.sqlite3.gz 2>/dev/null | tail -n +"$((KEEP + 1))" | xargs -r rm -f
echo "Копия сохранена: $TARGET.gz"
