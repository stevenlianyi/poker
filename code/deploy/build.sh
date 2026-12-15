#!/usr/bin/env bash
# 好友扑克 · 本地构建（产出两个发布包，供 release.sh 使用）
#
# 用法（仓库根目录或任意目录均可）：
#   bash code/deploy/build.sh              # 增量构建（缺 node_modules 时才 npm ci）
#   bash code/deploy/build.sh --clean      # 强制 npm ci
#   POKER_BUILD_OUT=/tmp/pk bash code/deploy/build.sh
#
# 产物：
#   <POKER_BUILD_OUT>/poker_backend_<version>.tar.gz   # 根层 = 后端 src 内容，不含 .env
#   <POKER_BUILD_OUT>/poker_web_<version>.tar.gz       # 根层 = 桌面端 dist 内容（index.html）
#   <POKER_BUILD_OUT>/poker_mobile_<version>.tar.gz    # 根层 = 手机端 dist-mobile 内容（mobile.html）
#
# 纪律：发布包里绝不允许出现 .env / __pycache__ / .pytest_cache / *.pyc。

set -euo pipefail

SCRIPT_DIR=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
REPO_ROOT=$(cd "$SCRIPT_DIR/../.." && pwd)
BACKEND_SRC="$REPO_ROOT/code/backend/src"
FRONTEND_DIR="$REPO_ROOT/code/frontend"
OUT_DIR="${POKER_BUILD_OUT:-$SCRIPT_DIR}"

CLEAN=0
for arg in "$@"; do
  case "$arg" in
    --clean) CLEAN=1 ;;
    -h|--help) sed -n '2,20p' "$0"; exit 0 ;;
    *) echo "[build] 未知参数：$arg" >&2; exit 1 ;;
  esac
done

log() { printf '== %s\n' "$*"; }
die() { echo "[build] $*" >&2; exit 1; }

[ -d "$BACKEND_SRC" ] || die "找不到后端目录：$BACKEND_SRC"
[ -d "$FRONTEND_DIR" ] || die "找不到前端目录：$FRONTEND_DIR"
command -v npm >/dev/null 2>&1 || die "缺少 npm（需要 Node 20+）"
command -v tar >/dev/null 2>&1 || die "缺少 tar"

VERSION=$(tr -d '\r' < "$BACKEND_SRC/config/basicSettings.py" | sed -n 's/^VERSION = "\(.*\)"$/\1/p' | head -1)
[ -n "$VERSION" ] || die "读取不到后端 VERSION"
PKG_VERSION=$(sed -n 's/^  "version": "\(.*\)",$/\1/p' "$FRONTEND_DIR/package.json" | head -1)
[ "$VERSION" = "$PKG_VERSION" ] || die "版本号不一致：basicSettings=$VERSION，package.json=$PKG_VERSION"

mkdir -p "$OUT_DIR"

log "前端构建（version=$VERSION，桌面 + 手机两份产物）"
(
  cd "$FRONTEND_DIR"
  if [ "$CLEAN" = "1" ]; then
    npm ci
  elif [ ! -d node_modules ]; then
    npm ci
  fi
  npm run build
  npm run build:mobile
)
[ -f "$FRONTEND_DIR/dist/index.html" ] || die "前端构建未产出 dist/index.html"
[ -f "$FRONTEND_DIR/dist-mobile/mobile.html" ] || die "手机端构建未产出 dist-mobile/mobile.html"
# 两份产物互不包含对方 HTML（05 §4.9）：桌面包里不能有 mobile.html，手机包里不能有 index.html
[ ! -f "$FRONTEND_DIR/dist/mobile.html" ] || die "dist 里混入了 mobile.html"
[ ! -f "$FRONTEND_DIR/dist-mobile/index.html" ] || die "dist-mobile 里混入了 index.html"

log "后端整理（排除 .env / 缓存）"
STAGE=$(mktemp -d "$OUT_DIR/.stage.XXXXXX")
trap 'rm -rf "$STAGE"' EXIT
mkdir -p "$STAGE/backend"
if command -v rsync >/dev/null 2>&1; then
  rsync -a \
    --exclude '.env' \
    --exclude '__pycache__/' \
    --exclude '.pytest_cache/' \
    --exclude '*.pyc' \
    --exclude '.venv/' \
    "$BACKEND_SRC/" "$STAGE/backend/"
else
  # Windows / 无 rsync 的环境用 tar 管道达到同样的排除效果
  (
    cd "$BACKEND_SRC"
    tar --exclude='./.env' --exclude='./.pytest_cache' --exclude='./.venv' \
        --exclude='*__pycache__*' --exclude='*.pyc' -cf - .
  ) | tar -xf - -C "$STAGE/backend"
fi

for forbidden in .env .pytest_cache; do
  if find "$STAGE/backend" -name "$forbidden" -print -quit | grep -q .; then
    die "发布包混入 $forbidden"
  fi
done

BACKEND_TAR="$OUT_DIR/poker_backend_${VERSION}.tar.gz"
WEB_TAR="$OUT_DIR/poker_web_${VERSION}.tar.gz"
MOBILE_TAR="$OUT_DIR/poker_mobile_${VERSION}.tar.gz"

tar czf "$BACKEND_TAR" -C "$STAGE/backend" .
tar czf "$WEB_TAR" -C "$FRONTEND_DIR/dist" .
tar czf "$MOBILE_TAR" -C "$FRONTEND_DIR/dist-mobile" .

# 先落盘再 grep：`tar | grep -q` 会因 SIGPIPE 让管道整体失败（pipefail）
tar tzf "$BACKEND_TAR" > "$STAGE/backend-list.txt"
if grep -qx '\./\.env' "$STAGE/backend-list.txt"; then
  die "后端包内含 .env，已中止"
fi
if ! grep -qx '\./main/app.py' "$STAGE/backend-list.txt"; then
  die "后端包结构异常：缺少 main/app.py"
fi

log "完成"
printf 'version=%s\nbackend=%s\nweb=%s\nmobile=%s\n' "$VERSION" "$BACKEND_TAR" "$WEB_TAR" "$MOBILE_TAR"
