#!/usr/bin/env bash
# 好友扑克 · 备份（mysqldump + 后端源码 + 前端产物 + 版本号）
#
# 用法（服务器上）：
#   POKER_APP_ROOT=... POKER_WEB_ROOT=... POKER_BACKUP_ROOT=... bash backup.sh
#   POKER_APP_ROOT=... ... POKER_BACKUP_ROOT=... POKER_BACKUP_STAMP=20260101_120000 bash backup.sh
#
# 产物（每份一个目录，目录权限 750）：
#   <BACKUP_ROOT>/<stamp>/db.sql           # 不含 DROP，只建表与插数（回滚红线：禁止 DROP）
#   <BACKUP_ROOT>/<stamp>/backend.tar.gz   # 根层 = 后端 src，排除 .env 与缓存
#   <BACKUP_ROOT>/<stamp>/web.tar.gz       # 根层 = pokerapp / pokermobile 两个站点目录（手机端未部署时只含 pokerapp）
#   <BACKUP_ROOT>/<stamp>/meta.txt         # 版本号、时间戳、服务名（不含主机与口令）
#
# 保留份数：POKER_BACKUP_KEEP（默认 10）。口令只从 src/.env 读，不打印。

set -euo pipefail

die() { echo "[backup] $*" >&2; exit 1; }
log() { printf '== %s\n' "$*"; }

APP_ROOT="${POKER_APP_ROOT:-}"
WEB_ROOT="${POKER_WEB_ROOT:-}"
BACKUP_ROOT="${POKER_BACKUP_ROOT:-}"
[ -n "$APP_ROOT" ] || die "需要 POKER_APP_ROOT"
[ -n "$WEB_ROOT" ] || die "需要 POKER_WEB_ROOT"
[ -n "$BACKUP_ROOT" ] || die "需要 POKER_BACKUP_ROOT"

SRC="$APP_ROOT/src"
[ -d "$SRC" ] || die "找不到 $SRC"
[ -d "$WEB_ROOT/pokerapp" ] || [ -n "${POKER_ALLOW_EMPTY_WEB:-}" ] || die "找不到 $WEB_ROOT/pokerapp"

ENV_FILE="$SRC/.env"
[ -r "$ENV_FILE" ] || die "找不到可读的 $ENV_FILE"

set -a
# shellcheck disable=SC1090
. "$ENV_FILE"
set +a

DB_HOST="${POKER_DB_HOST:-127.0.0.1}"
DB_PORT="${POKER_DB_PORT:-3306}"
DB_NAME="${POKER_DB_NAME:-poker_data}"
DB_USER="${POKER_DB_USER:-pkapp}"
export MYSQL_PWD="${POKER_DB_PASSWORD:-}"

STAMP="${POKER_BACKUP_STAMP:-$(date +%Y%m%d_%H%M%S)}"
DEST="$BACKUP_ROOT/$STAMP"
if [ -e "$DEST" ]; then
  die "备份目录已存在：$DEST"
fi

mkdir -p "$DEST"
chmod 750 "$DEST"

log "数据库导出 $DB_NAME"
mysqldump \
  -h"$DB_HOST" -P"$DB_PORT" -u"$DB_USER" \
  --single-transaction --quick --no-tablespaces --skip-add-drop-table \
  --default-character-set=utf8mb4 \
  "$DB_NAME" > "$DEST/db.sql"
chmod 640 "$DEST/db.sql"
[ -s "$DEST/db.sql" ] || die "db.sql 为空"

log "后端源码打包"
tar czf "$DEST/backend.tar.gz" \
  -C "$APP_ROOT" \
  --exclude='src/.env' \
  --exclude='*/__pycache__' \
  --exclude='*/.pytest_cache' \
  --exclude='*.pyc' \
  src
chmod 640 "$DEST/backend.tar.gz"

log "前端产物打包"
WEB_DIRS=(pokerapp)
if [ -d "$WEB_ROOT/pokermobile" ]; then
  WEB_DIRS+=(pokermobile)
else
  echo "  提示：未找到 $WEB_ROOT/pokermobile，本次备份只含桌面端（I3A 之前的历史站点）"
fi
tar czf "$DEST/web.tar.gz" -C "$WEB_ROOT" "${WEB_DIRS[@]}"
chmod 640 "$DEST/web.tar.gz"

VERSION=$(tr -d '\r' < "$SRC/config/basicSettings.py" | sed -n 's/^VERSION = "\(.*\)"$/\1/p' | head -1)
{
  printf 'version=%s\n' "${VERSION:-unknown}"
  printf 'stamp=%s\n' "$STAMP"
  printf 'created=%s\n' "$(date -Iseconds)"
  printf 'service=%s\n' "${POKER_SERVICE:-poker}"
} > "$DEST/meta.txt"
chmod 640 "$DEST/meta.txt"

KEEP="${POKER_BACKUP_KEEP:-10}"
case "$KEEP" in ''|*[!0-9]*) die "POKER_BACKUP_KEEP 必须是数字" ;; esac
[ "$KEEP" -ge 1 ] || die "POKER_BACKUP_KEEP 至少为 1"

log "保留最近 $KEEP 份"
ls -1dt "$BACKUP_ROOT"/20[0-9][0-9][0-9][0-9][0-9][0-9]_[0-9][0-9][0-9][0-9][0-9][0-9]/ 2>/dev/null \
  | tail -n "+$((KEEP + 1))" | while read -r old; do
  case "$old" in
    "$BACKUP_ROOT"/*/) echo "  清理 $old"; rm -rf -- "$old" ;;
  esac
done

log "完成"
printf 'backup_dir=%s\nversion=%s\n' "$DEST" "${VERSION:-unknown}"
