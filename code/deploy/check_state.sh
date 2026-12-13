#!/usr/bin/env bash
# 好友扑克 · 发版闸门
#
# 存在 roomStatus=PLAYING 的房间或 gameStatus=PLAYING 的对局即拒绝发版（退出码 2）。
# 单进程模型下重启会中断对局，这道闸门不得跳过（plan/06 §19.4）。
#
# 用法（服务器上，APP_ROOT 指向应用根目录）：
#   POKER_APP_ROOT=<APP_ROOT> bash check_state.sh
#   POKER_APP_ROOT=<APP_ROOT> bash check_state.sh --quiet   # 只输出阻断原因（release.sh 用）
#
# 退出码：0 可发版；2 有进行中对局；1 环境/数据库不可用（同样不可发版）

set -uo pipefail

APP_ROOT="${POKER_APP_ROOT:-}"
QUIET=0
[ "${1:-}" = "--quiet" ] && QUIET=1

die() { echo "[check_state] $*" >&2; exit 1; }
say() { [ "$QUIET" -eq 1 ] || printf '%s\n' "$*"; }

[ -n "$APP_ROOT" ] || die "需要 POKER_APP_ROOT（应用根目录）"
SRC="$APP_ROOT/src"
[ -d "$SRC" ] || die "找不到 $SRC"

SERVICE="${POKER_SERVICE:-poker}"
ENV_FILE="$SRC/.env"
[ -r "$ENV_FILE" ] || die "找不到可读的 $ENV_FILE（数据库连接从这里读取，口令不写死在脚本里）"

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

if ! "${MYSQL[@]}" -e "select 1" >/dev/null 2>&1; then
  die "数据库不可用，无法确认房态，拒绝发版"
fi

PLAYING_ROOMS=$("${MYSQL[@]}" -e "select count(*) from pk_room where roomStatus='PLAYING' and delFlag=0" 2>/dev/null || echo "?")
PLAYING_GAMES=$("${MYSQL[@]}" -e "select count(*) from pk_game where gameStatus='PLAYING' and delFlag=0" 2>/dev/null || echo "?")

if [ "$PLAYING_ROOMS" = "?" ] || [ "$PLAYING_GAMES" = "?" ]; then
  die "查询房态失败，拒绝发版"
fi

if [ "$PLAYING_ROOMS" -gt 0 ] || [ "$PLAYING_GAMES" -gt 0 ]; then
  echo "[check_state] 存在进行中对局：rooms=$PLAYING_ROOMS games=$PLAYING_GAMES" >&2
  echo "[check_state] 请等牌局结束或先收桌，再发版（单进程重启会中断当前局）" >&2
  exit 2
fi

[ "$QUIET" -eq 1 ] && exit 0

say "== 版本 =="
grep -n '^VERSION' "$SRC/config/basicSettings.py" || true

say "== 服务 =="
systemctl is-active "$SERVICE" 2>/dev/null || echo "inactive"

say "== 探活 =="
API_PORT="${POKER_API_PORT:-8010}"
curl -fsS -m 5 "http://127.0.0.1:${API_PORT}/api/health" || echo "（探活失败）"
echo

say "== 房间状态分布 =="
"${MYSQL[@]}" -e "select roomStatus, count(*) from pk_room where delFlag=0 group by roomStatus" 2>/dev/null || true

say "== 对局状态分布 =="
"${MYSQL[@]}" -e "select gameStatus, count(*) from pk_game where delFlag=0 group by gameStatus" 2>/dev/null || true

say "== 磁盘 =="
df -h "$APP_ROOT" | tail -1

say "OK 无进行中对局，可以发版"
