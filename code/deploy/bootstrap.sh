#!/usr/bin/env bash
# 好友扑克 · 首次部署（建用户/目录/venv、安装 systemd、准备 .env）
#
# 用法（服务器上，root 或 sudo）：
#   POKER_APP_ROOT=... POKER_WEB_ROOT=... POKER_BACKUP_ROOT=... POKER_USER=poker \
#   bash bootstrap.sh [--init-db] [--skip-deps]
#
# 前置：后端源码已同步到 $POKER_APP_ROOT/src，或用 release.sh 首次同步。
#
# 本脚本只做「空主机准备」；之后每次发版一律走 release.sh。
# .env 首次从 .env.example 复制，**必须人工填写密钥与口令**（脚本不生成、不打印）。

set -euo pipefail

SCRIPT_DIR=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)

die() { echo "[bootstrap] $*" >&2; exit 1; }
log() { printf '\n== %s\n' "$*"; }

APP_ROOT="${POKER_APP_ROOT:-}"
WEB_ROOT="${POKER_WEB_ROOT:-}"
BACKUP_ROOT="${POKER_BACKUP_ROOT:-}"
POKER_USER="${POKER_USER:-poker}"
SERVICE="${POKER_SERVICE:-poker}"
API_PORT="${POKER_API_PORT:-8010}"
VENV="${POKER_VENV:-$APP_ROOT/venv}"

[ -n "$APP_ROOT" ] || die "需要 POKER_APP_ROOT"
[ -n "$WEB_ROOT" ] || die "需要 POKER_WEB_ROOT"
[ -n "$BACKUP_ROOT" ] || die "需要 POKER_BACKUP_ROOT"

INIT_DB=0
SKIP_DEPS=0
for arg in "$@"; do
  case "$arg" in
    --init-db) INIT_DB=1 ;;
    --skip-deps) SKIP_DEPS=1 ;;
    -h|--help) sed -n '2,16p' "$0"; exit 0 ;;
    *) die "未知参数：$arg" ;;
  esac
done

log "1/6 系统用户"
if ! id "$POKER_USER" >/dev/null 2>&1; then
  useradd -r -s /usr/sbin/nologin "$POKER_USER" || die "创建用户失败（需要 root）"
  echo "已创建用户 $POKER_USER"
else
  echo "用户 $POKER_USER 已存在"
fi

log "2/6 目录"
mkdir -p "$APP_ROOT/src" "$APP_ROOT/log" "$APP_ROOT/data" "$BACKUP_ROOT" "$WEB_ROOT/pokerapp" "$WEB_ROOT/pokermobile"
chown -R "$POKER_USER" "$APP_ROOT" "$WEB_ROOT/pokerapp" "$WEB_ROOT/pokermobile"
chmod 750 "$BACKUP_ROOT"
chmod -R a+rX "$WEB_ROOT/pokerapp" "$WEB_ROOT/pokermobile"
echo "APP_ROOT=$APP_ROOT  WEB_ROOT=$WEB_ROOT  BACKUP_ROOT=$BACKUP_ROOT"

log "3/6 Python venv"
if [ ! -x "$VENV/bin/python" ]; then
  python3 -m venv "$VENV" || die "创建 venv 失败（检查 python3-venv）"
  echo "已创建 $VENV"
fi
if [ "$SKIP_DEPS" = "0" ]; then
  [ -f "$APP_ROOT/src/requirements.txt" ] || die "缺少 $APP_ROOT/src/requirements.txt（先同步后端源码）"
  "$VENV/bin/python" -m pip install -q --upgrade pip
  "$VENV/bin/python" -m pip install -q -r "$APP_ROOT/src/requirements.txt"
fi

log "4/6 .env"
ENV_FILE="$APP_ROOT/src/.env"
if [ ! -f "$ENV_FILE" ]; then
  [ -f "$APP_ROOT/src/.env.example" ] || die "缺少 .env.example"
  cp "$APP_ROOT/src/.env.example" "$ENV_FILE"
  echo "已从 .env.example 生成 $ENV_FILE —— 请立刻填写 POKER_SECRET_KEY / POKER_DB_* / POKER_ACCOUNT_*"
fi
chown "$POKER_USER" "$ENV_FILE"
chmod 640 "$ENV_FILE"

log "5/6 systemd 单元"
UNIT_SRC="$SCRIPT_DIR/poker.service.template"
[ -f "$UNIT_SRC" ] || die "缺少 poker.service.template"
UNIT_DST="/etc/systemd/system/${SERVICE}.service"
if [ -f "$UNIT_DST" ]; then
  cp -a "$UNIT_DST" "${UNIT_DST}.bak.$(date +%Y%m%d_%H%M%S)"
fi
sed -e "s|<USER>|$POKER_USER|g" \
    -e "s|<APP_ROOT>|$APP_ROOT|g" \
    -e "s|<VENV>|$VENV|g" \
    -e "s|<API_PORT>|$API_PORT|g" \
    "$UNIT_SRC" > "$UNIT_DST"
chmod 644 "$UNIT_DST"
systemctl daemon-reload
systemctl enable "$SERVICE"
echo "已安装 $UNIT_DST"

log "6/6 数据库结构（可选）"
if [ "$INIT_DB" = "1" ]; then
  (
    cd "$APP_ROOT/src"
    sudo -u "$POKER_USER" POKER_APP_ENV=server_01 "$VENV/bin/python" tools/initTables.py --env server_01 --seed
  )
else
  echo "跳过（需要时追加 --init-db；脚本只建表，不删除数据）"
fi

log "完成"
cat <<EOF
后续：
  1) 填写 $ENV_FILE（POKER_SECRET_KEY、POKER_DB_*、POKER_ACCOUNT_*），权限保持 640
  2) 建库与账号（只建 poker 库，不新建 MySQL 实例）
  3) Nginx：bash $SCRIPT_DIR/../ops/nginx_render.sh --reload，并在 80/443 的 server 块内 include 渲染出的 poker.conf
  4) 首次发版：bash $SCRIPT_DIR/release.sh <backend.tar.gz> <web.tar.gz>
EOF
