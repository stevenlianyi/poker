#!/usr/bin/env bash
# 好友扑克 · 回滚（默认只回代码与前端产物，不动数据库）
#
# 用法（服务器上）：
#   POKER_APP_ROOT=... POKER_WEB_ROOT=... POKER_BACKUP_ROOT=... bash rollback.sh <备份目录>
#   ... bash rollback.sh <备份目录> --with-db --yes   # 代码 + 数据库一起恢复（需空库）
#
# 参数：
#   <备份目录>   backup.sh 产出的目录（含 backend.tar.gz / web.tar.gz；--with-db 时还需 db.sql）
#   --with-db    连库一起恢复：**要求目标库为空**（导入包不含 DROP，禁止覆盖现有数据）
#   --yes        确认破坏性操作（--with-db 必填）
#
# 回滚红线（plan/06 §19.3）：禁止 DROP、禁止在线上改表结构；回滚后必须重跑健康检查。

set -euo pipefail

SCRIPT_DIR=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
OPS_DIR="$SCRIPT_DIR/../ops"

die() { echo "[rollback] $*" >&2; exit 1; }
log() { printf '\n== %s\n' "$*"; }

BACKUP_DIR="${1:-}"
[ -n "$BACKUP_DIR" ] || die "用法：rollback.sh <备份目录> [--with-db --yes]"
[ -d "$BACKUP_DIR" ] || die "找不到备份目录：$BACKUP_DIR"
shift || true

WITH_DB=0
CONFIRMED=0
for arg in "$@"; do
  case "$arg" in
    --with-db) WITH_DB=1 ;;
    --yes) CONFIRMED=1 ;;
    *) die "未知参数：$arg" ;;
  esac
done

APP_ROOT="${POKER_APP_ROOT:-}"
WEB_ROOT="${POKER_WEB_ROOT:-}"
[ -n "$APP_ROOT" ] || die "需要 POKER_APP_ROOT"
[ -n "$WEB_ROOT" ] || die "需要 POKER_WEB_ROOT"

SERVICE="${POKER_SERVICE:-poker}"
API_PORT="${POKER_API_PORT:-8010}"
SRC="$APP_ROOT/src"

[ -f "$BACKUP_DIR/backend.tar.gz" ] || die "备份缺 backend.tar.gz"
[ -f "$BACKUP_DIR/web.tar.gz" ] || die "备份缺 web.tar.gz"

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
MYSQL=(mysql --connect-timeout=5 -h"$DB_HOST" -P"$DB_PORT" -u"$DB_USER" -N -B "$DB_NAME")

if [ "$WITH_DB" = "1" ]; then
  [ "$CONFIRMED" = "1" ] || die "--with-db 是破坏性操作，需追加 --yes 确认"
  [ -f "$BACKUP_DIR/db.sql" ] || die "备份缺 db.sql"
  log "校验目标库为空（禁止 DROP / 覆盖现有数据）"
  TABLES=$("${MYSQL[@]}" -e "select count(*) from information_schema.tables where table_schema='$DB_NAME'")
  [ "$TABLES" = "0" ] || die "目标库 $DB_NAME 已有 $TABLES 张表，拒绝导入；请先建一个空库或改用演练流程"
  log "停止 $SERVICE"
  systemctl stop "$SERVICE"
  log "导入 db.sql"
  "${MYSQL[@]}" < "$BACKUP_DIR/db.sql"
fi

log "回退后端代码"
TMP=$(mktemp -d)
trap 'rm -rf "$TMP"' EXIT
mkdir -p "$TMP/backend" "$TMP/web"
tar xzf "$BACKUP_DIR/backend.tar.gz" -C "$TMP/backend"
tar xzf "$BACKUP_DIR/web.tar.gz" -C "$TMP/web"
rsync -a --delete \
  --exclude '.env' \
  --exclude '__pycache__/' \
  --exclude '.pytest_cache/' \
  --exclude '*.pyc' \
  "$TMP/backend/src/" "$SRC/"

log "回退前端产物"
rsync -a --delete "$TMP/web/pokerapp/" "$WEB_ROOT/pokerapp/"
if [ -d "$TMP/web/pokermobile" ]; then
  rsync -a --delete "$TMP/web/pokermobile/" "$WEB_ROOT/pokermobile/"
else
  echo "提示：该备份不含手机端站点（I3A 之前），$WEB_ROOT/pokermobile 保持原样"
fi

if [ -n "${POKER_USER:-}" ] && [ "$(id -u)" = "0" ]; then
  chown -R "$POKER_USER" "$SRC" "$WEB_ROOT/pokerapp"
  [ -d "$WEB_ROOT/pokermobile" ] && chown -R "$POKER_USER" "$WEB_ROOT/pokermobile"
fi
chmod -R a+rX "$WEB_ROOT/pokerapp"
[ -d "$WEB_ROOT/pokermobile" ] && chmod -R a+rX "$WEB_ROOT/pokermobile"
chmod 640 "$SRC/.env" 2>/dev/null || true

log "启动 $SERVICE"
systemctl restart "$SERVICE"
HEALTH_URL="http://127.0.0.1:${API_PORT}/api/health"
ok=0
for _ in $(seq 1 30); do
  if curl -fsS -m 3 "$HEALTH_URL" >/dev/null 2>&1; then ok=1; break; fi
  sleep 1
done
[ "$ok" = "1" ] || die "回滚后健康检查未通过：$HEALTH_URL"

POKER_APP_ROOT="$APP_ROOT" POKER_SERVICE="$SERVICE" POKER_API_PORT="$API_PORT" \
  bash "$OPS_DIR/healthcheck.sh"

VERSION=$(tr -d '\r' < "$SRC/config/basicSettings.py" | sed -n 's/^VERSION = "\(.*\)"$/\1/p' | head -1)
log "回滚完成"
printf 'version=%s\nbackup_dir=%s\nwith_db=%s\n' "${VERSION:-unknown}" "$BACKUP_DIR" "$WITH_DB"
