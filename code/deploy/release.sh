#!/usr/bin/env bash
# 好友扑克 · 发版（备份 → 状态闸门 → 同步 → pip → 重启 → 健康检查）
#
# 用法（服务器上，先 build.sh 产出三个包并上传）：
#   POKER_APP_ROOT=... POKER_WEB_ROOT=... POKER_BACKUP_ROOT=... \
#   bash release.sh poker_backend_<ver>.tar.gz poker_web_<ver>.tar.gz [poker_mobile_<ver>.tar.gz]
#
# 第三个参数（手机端 dist-mobile 包）缺省时只发桌面端，便于只修后端的场景；
# 一旦给了就分别原子替换 <WEB_ROOT>/pokerapp 与 <WEB_ROOT>/pokermobile 两个目录。
#
# 可选环境变量：
#   POKER_SERVICE      systemd 服务名（默认 poker）
#   POKER_USER         应用属主（默认取 $APP_ROOT/src 的属主）
#   POKER_VENV         venv 目录（默认 $APP_ROOT/venv）
#   POKER_API_PORT     后端端口（默认 8010）
#   POKER_BACKUP_KEEP  备份保留份数（默认 10）
#
# 硬约束：
#   1) 先备份再同步；备份失败即中止（不碰线上代码）；
#   2) 存在 PLAYING 房间/对局时拒绝发版（check_state.sh 退出码 2）；
#   3) 同步排除 .env，口令不落仓库、不打印；
#   4) 重启后健康检查不过即提示回滚，绝不静默成功。

set -euo pipefail

SCRIPT_DIR=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
OPS_DIR="$SCRIPT_DIR/../ops"

die() { echo "[release] $*" >&2; exit 1; }
log() { printf '\n== %s\n' "$*"; }

APP_ROOT="${POKER_APP_ROOT:-}"
WEB_ROOT="${POKER_WEB_ROOT:-}"
BACKUP_ROOT="${POKER_BACKUP_ROOT:-}"
[ -n "$APP_ROOT" ] || die "需要 POKER_APP_ROOT"
[ -n "$WEB_ROOT" ] || die "需要 POKER_WEB_ROOT"
[ -n "$BACKUP_ROOT" ] || die "需要 POKER_BACKUP_ROOT"

SERVICE="${POKER_SERVICE:-poker}"
API_PORT="${POKER_API_PORT:-8010}"
VENV="${POKER_VENV:-$APP_ROOT/venv}"
PYTHON="${POKER_PYTHON:-$VENV/bin/python}"
SRC="$APP_ROOT/src"

[ -d "$SRC" ] || die "找不到 $SRC"
[ -x "$PYTHON" ] || die "找不到可执行的 Python：$PYTHON（用 POKER_VENV/POKER_PYTHON 指定）"
command -v rsync >/dev/null 2>&1 || die "缺少 rsync"

BACKEND_TAR="${1:-}"
WEB_TAR="${2:-}"
MOBILE_TAR="${3:-}"
[ -n "$BACKEND_TAR" ] && [ -n "$WEB_TAR" ] || die "用法：release.sh <backend.tar.gz> <web.tar.gz> [mobile.tar.gz]"
[ -f "$BACKEND_TAR" ] || die "找不到 $BACKEND_TAR"
[ -f "$WEB_TAR" ] || die "找不到 $WEB_TAR"
if [ -n "$MOBILE_TAR" ] && [ ! -f "$MOBILE_TAR" ]; then
  die "找不到 $MOBILE_TAR"
fi

if [ -z "${POKER_USER:-}" ]; then
  POKER_USER=$(stat -c '%U' "$SRC" 2>/dev/null || echo "")
fi

log "1/6 状态闸门"
set +e
POKER_APP_ROOT="$APP_ROOT" POKER_SERVICE="$SERVICE" bash "$SCRIPT_DIR/check_state.sh" --quiet
GATE=$?
set -e
if [ "$GATE" -eq 2 ]; then
  die "存在进行中对局，拒绝发版（先收桌或等本局结束）"
elif [ "$GATE" -ne 0 ]; then
  die "状态巡检失败（退出码 $GATE），拒绝发版"
fi
echo "无进行中对局"

log "2/6 备份"
BACKUP_OUT=$(POKER_APP_ROOT="$APP_ROOT" POKER_WEB_ROOT="$WEB_ROOT" \
  POKER_BACKUP_ROOT="$BACKUP_ROOT" POKER_SERVICE="$SERVICE" \
  bash "$OPS_DIR/backup.sh")
printf '%s\n' "$BACKUP_OUT"
BACKUP_DIR=$(printf '%s\n' "$BACKUP_OUT" | sed -n 's/^backup_dir=//p')
[ -n "$BACKUP_DIR" ] || die "备份未返回目录，中止发版"

log "3/6 依赖安装（先装依赖，失败则不动线上代码）"
TMP=$(mktemp -d)
trap 'rm -rf "$TMP"' EXIT
mkdir -p "$TMP/backend" "$TMP/web"
tar xzf "$BACKEND_TAR" -C "$TMP/backend"
tar xzf "$WEB_TAR" -C "$TMP/web"
[ -f "$TMP/backend/main/app.py" ] || die "后端包结构异常（缺 main/app.py）"
[ -f "$TMP/web/index.html" ] || die "前端包结构异常（缺 index.html）"
if [ -n "$MOBILE_TAR" ]; then
  mkdir -p "$TMP/mobile"
  tar xzf "$MOBILE_TAR" -C "$TMP/mobile"
  [ -f "$TMP/mobile/mobile.html" ] || die "手机端包结构异常（缺 mobile.html）"
  [ ! -f "$TMP/mobile/index.html" ] || die "手机端包里混入了 index.html"
fi
[ ! -f "$TMP/web/mobile.html" ] || die "桌面端包里混入了 mobile.html"
"$PYTHON" -m pip install -q -r "$TMP/backend/requirements.txt"

log "4/6 同步代码与产物"

# 原子替换站点目录：先在同级暂存目录铺好，再 mv 交换。
# 只影响目标目录，不动 <WEB_ROOT> 下其他站点；替换失败时把旧目录挂回去。
swap_site() {
  local src="$1" target="$2" label="$3"
  local parent staging previous
  parent=$(dirname "$target")
  mkdir -p "$parent"
  staging="$parent/.$(basename "$target").new.$$"
  previous="$parent/.$(basename "$target").old.$$"
  rm -rf "$staging" "$previous"
  mkdir -p "$staging"
  rsync -a "$src/" "$staging/"
  if [ -n "$POKER_USER" ] && [ "$(id -u)" = "0" ]; then
    chown -R "$POKER_USER" "$staging"
  fi
  chmod -R a+rX "$staging"
  if [ -d "$target" ]; then
    mv "$target" "$previous" || die "无法移走旧的 $label 目录：$target"
  fi
  if ! mv "$staging" "$target"; then
    [ -d "$previous" ] && mv "$previous" "$target"
    die "替换 $label 目录失败，已尝试恢复旧目录"
  fi
  rm -rf "$previous"
}

rsync -a --delete \
  --exclude '.env' \
  --exclude '__pycache__/' \
  --exclude '.pytest_cache/' \
  --exclude '*.pyc' \
  "$TMP/backend/" "$SRC/"

if [ -n "$POKER_USER" ] && [ "$(id -u)" = "0" ]; then
  chown -R "$POKER_USER" "$SRC"
fi

swap_site "$TMP/web" "$WEB_ROOT/pokerapp" "桌面端"
if [ -n "$MOBILE_TAR" ]; then
  swap_site "$TMP/mobile" "$WEB_ROOT/pokermobile" "手机端"
else
  echo "未提供手机端包，跳过 $WEB_ROOT/pokermobile（只能发桌面端与后端）"
fi

chmod 640 "$SRC/.env" 2>/dev/null || true

log "5/6 重启 $SERVICE"
systemctl restart "$SERVICE"

log "6/6 健康检查"
HEALTH_URL="http://127.0.0.1:${API_PORT}/api/health"
ok=0
for _ in $(seq 1 30); do
  if curl -fsS -m 3 "$HEALTH_URL" >/dev/null 2>&1; then ok=1; break; fi
  sleep 1
done
if [ "$ok" -ne 1 ]; then
  echo "[release] 健康检查未通过：$HEALTH_URL" >&2
  echo "[release] 请立刻回滚：bash rollback.sh $BACKUP_DIR" >&2
  exit 1
fi

POKER_APP_ROOT="$APP_ROOT" POKER_SERVICE="$SERVICE" POKER_API_PORT="$API_PORT" \
  bash "$OPS_DIR/healthcheck.sh" || die "健康检查脚本报错，请评估回滚"

VERSION=$(tr -d '\r' < "$SRC/config/basicSettings.py" | sed -n 's/^VERSION = "\(.*\)"$/\1/p' | head -1)
log "发版完成"
printf 'version=%s\nbackup_dir=%s\nhealth=%s\nmobile=%s\n' \
  "${VERSION:-unknown}" "$BACKUP_DIR" "$HEALTH_URL" \
  "$([ -n "$MOBILE_TAR" ] && echo "$WEB_ROOT/pokermobile" || echo skipped)"
printf '回滚命令：POKER_APP_ROOT=%s POKER_WEB_ROOT=%s POKER_BACKUP_ROOT=%s bash %s/rollback.sh %s\n' \
  "$APP_ROOT" "$WEB_ROOT" "$BACKUP_ROOT" "$SCRIPT_DIR" "$BACKUP_DIR"
