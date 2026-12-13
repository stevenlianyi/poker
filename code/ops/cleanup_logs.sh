#!/usr/bin/env bash
# 好友扑克 · 日志清理（应用日志 + 可选 journald）
#
# 用法（服务器上）：
#   POKER_APP_ROOT=... bash cleanup_logs.sh                 # 清理 14 天前的轮转日志
#   POKER_APP_ROOT=... bash cleanup_logs.sh --days 7
#   POKER_APP_ROOT=... bash cleanup_logs.sh --dry-run
#   POKER_APP_ROOT=... bash cleanup_logs.sh --journal       # 同时 vacuum journald（需 root）
#
# 只删 *.log.* 这类历史文件，不动正在写入的 poker.log。

set -uo pipefail

APP_ROOT="${POKER_APP_ROOT:-}"
LOG_DIR="${POKER_LOG_DIR:-${APP_ROOT:+$APP_ROOT/log}}"
DAYS=14
DRY=0
JOURNAL=0

while [ $# -gt 0 ]; do
  case "$1" in
    --days) DAYS="${2:-}"; shift 2 || { echo "缺少 --days 的值" >&2; exit 1; } ;;
    --dry-run) DRY=1; shift ;;
    --journal) JOURNAL=1; shift ;;
    -h|--help) sed -n '2,12p' "$0"; exit 0 ;;
    *) echo "[cleanup_logs] 未知参数：$1" >&2; exit 1 ;;
  esac
done

case "$DAYS" in ''|*[!0-9]*) echo "[cleanup_logs] --days 必须是数字" >&2; exit 1 ;; esac
[ -n "$LOG_DIR" ] || { echo "[cleanup_logs] 需要 POKER_APP_ROOT 或 POKER_LOG_DIR" >&2; exit 1; }
[ -d "$LOG_DIR" ] || { echo "[cleanup_logs] 目录不存在：$LOG_DIR" >&2; exit 1; }

echo "== 应用日志：$LOG_DIR（保留 $DAYS 天）=="
if [ "$DRY" = "1" ]; then
  find "$LOG_DIR" -maxdepth 2 -type f -name '*.log.*' -mtime +"$DAYS" -print 2>/dev/null \
    | while read -r f; do echo "  将删除 $f"; done
  echo "  （--dry-run：仅列出，不实际删除）"
else
  find "$LOG_DIR" -maxdepth 2 -type f -name '*.log.*' -mtime +"$DAYS" -print -delete 2>/dev/null \
    | while read -r f; do echo "  删除 $f"; done
fi

LOG_SIZE=$(du -sh "$LOG_DIR" 2>/dev/null | awk '{print $1}')
echo "当前日志目录占用：${LOG_SIZE:-?}"

if [ "$JOURNAL" = "1" ]; then
  echo "== journald 保留 ${DAYS}d =="
  if [ "$DRY" = "1" ]; then
    journalctl --disk-usage || true
  else
    journalctl --vacuum-time="${DAYS}d" || echo "  跳过（需要 root 或 systemd-journald 不可用）"
  fi
fi

echo "== 完成 =="
