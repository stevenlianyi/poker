#!/usr/bin/env bash
# 好友扑克 · Nginx 片段渲染与校验
#
# 用法（服务器上）：
#   POKER_WEB_ROOT=... bash nginx_render.sh            # 渲染到 conf.d 并 nginx -t
#   POKER_WEB_ROOT=... bash nginx_render.sh --reload   # 校验通过后 reload
#
# 环境变量：
#   POKER_WEB_ROOT   静态站点根（其下有 pokerapp/ 与 pokermobile/；后者可缺省，缺省时该前缀 404）
#   POKER_API_PORT   后端端口（默认 8010）
#   NGINX_CONF_DIR   片段输出目录（默认 /usr/local/nginx/conf.d）
#   NGINX_BIN        nginx 二进制（默认 /usr/local/nginx/nginx，找不到则用 PATH 里的 nginx）
#   NGINX_MAIN       主配置（用于确认 include 已挂到 server 块；默认 /usr/local/nginx/nginx.conf）
#
# 说明：本脚本只写 poker.conf 并做 nginx -t；**不会**自动改主配置。
# 首次部署需人工在 80 与 443 的 server 块内各加一行：
#     include <NGINX_CONF_DIR>/poker.conf;
# 这样复用主机现有证书与 server，不新开端口。

set -euo pipefail

SCRIPT_DIR=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
TEMPLATE="$SCRIPT_DIR/../deploy/nginx/poker.conf.template"

die() { echo "[nginx_render] $*" >&2; exit 1; }
log() { printf '== %s\n' "$*"; }

WEB_ROOT="${POKER_WEB_ROOT:-}"
[ -n "$WEB_ROOT" ] || die "需要 POKER_WEB_ROOT"
[ -d "$WEB_ROOT/pokerapp" ] || die "找不到 $WEB_ROOT/pokerapp"

API_PORT="${POKER_API_PORT:-8010}"
CONF_DIR="${NGINX_CONF_DIR:-/usr/local/nginx/conf.d}"
MAIN_CONF="${NGINX_MAIN:-/usr/local/nginx/nginx.conf}"
if [ -n "${NGINX_BIN:-}" ]; then
  NGINX="$NGINX_BIN"
elif [ -x /usr/local/nginx/nginx ]; then
  NGINX=/usr/local/nginx/nginx
else
  NGINX=$(command -v nginx || true)
fi
[ -n "$NGINX" ] || die "找不到 nginx 二进制（用 NGINX_BIN 指定）"
[ -f "$TEMPLATE" ] || die "找不到模板 $TEMPLATE"

RELOAD=0
[ "${1:-}" = "--reload" ] && RELOAD=1

mkdir -p "$CONF_DIR"
DST="$CONF_DIR/poker.conf"
if [ -f "$DST" ]; then
  cp -a "$DST" "${DST}.bak.$(date +%Y%m%d_%H%M%S)"
fi

sed -e "s|<WEB_ROOT>|$WEB_ROOT|g" -e "s|<API_PORT>|$API_PORT|g" "$TEMPLATE" > "$DST"
chmod 644 "$DST"
log "已渲染 $DST（WEB_ROOT=$WEB_ROOT，API_PORT=$API_PORT）"

log "nginx -t"
"$NGINX" -t || die "nginx 配置校验失败，未 reload（请检查主配置是否已 include poker.conf）"

if [ -f "$MAIN_CONF" ] && ! grep -q 'poker\.conf' "$MAIN_CONF"; then
  echo "[nginx_render] 提示：$MAIN_CONF 里还没有 include poker.conf；片段已渲染但不会生效。" >&2
  echo "[nginx_render] 请在 80 与 443 的 server 块内各加：include $DST;" >&2
fi

if [ "$RELOAD" = "1" ]; then
  log "reload"
  "$NGINX" -s reload
fi

log "完成"
