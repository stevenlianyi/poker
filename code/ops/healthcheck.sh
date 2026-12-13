#!/usr/bin/env bash
# 好友扑克 · 健康检查（进程 + /api/health + MySQL + 账号服务）
#
# 用法（服务器上）：
#   POKER_APP_ROOT=... bash healthcheck.sh
#
# 退出码：0 全部通过（账号服务降级只告警）；1 存在硬失败。
# 输出只含状态与耗时，不打印口令、JWT 与连接串。

set -uo pipefail

APP_ROOT="${POKER_APP_ROOT:-}"
SERVICE="${POKER_SERVICE:-poker}"
API_PORT="${POKER_API_PORT:-8010}"
HEALTH_URL="${POKER_HEALTH_URL:-http://127.0.0.1:${API_PORT}/api/health}"

FAIL=0
WARN=0

ok() { printf '  [OK]   %s\n' "$*"; }
bad() { printf '  [FAIL] %s\n' "$*"; FAIL=1; }
warn() { printf '  [WARN] %s\n' "$*"; WARN=1; }

echo "== 好友扑克健康检查 =="

# 1) 进程
if systemctl is-active --quiet "$SERVICE" 2>/dev/null; then
  ok "systemd $SERVICE active"
else
  bad "systemd $SERVICE 未运行"
fi

# 进程数只统计本应用（同机其他服务也用 `main.app:app`，不能用裸模式）
UVICORN_PATTERN="${POKER_PYTHON:-$APP_ROOT/venv/bin/python} -m uvicorn main.app:app"
WORKERS=$(pgrep -fc "$UVICORN_PATTERN" 2>/dev/null)
WORKERS=${WORKERS:-0}
if [ "$WORKERS" -ge 1 ] && [ "$WORKERS" -le 1 ]; then
  ok "uvicorn 进程数 = $WORKERS（单进程约束）"
elif [ "$WORKERS" -gt 1 ]; then
  bad "uvicorn 进程数 = $WORKERS，违反 --workers 1"
else
  warn "未匹配到 uvicorn 进程（可能以其他方式启动）"
fi

# 2) /api/health
BODY=$(curl -fsS -m 5 "$HEALTH_URL" 2>/dev/null || true)
if printf '%s' "$BODY" | grep -q '"ok"[[:space:]]*:[[:space:]]*true'; then
  ok "health 200 $HEALTH_URL"
else
  bad "health 不可用 $HEALTH_URL"
fi

# 3) MySQL 与账号服务：连接信息只从 .env 读取
ENV_FILE="$APP_ROOT/src/.env"
if [ -n "$APP_ROOT" ] && [ -r "$ENV_FILE" ]; then
  set -a
  # shellcheck disable=SC1090
  . "$ENV_FILE"
  set +a

  DB_HOST="${POKER_DB_HOST:-127.0.0.1}"
  DB_PORT="${POKER_DB_PORT:-3306}"
  DB_NAME="${POKER_DB_NAME:-poker_data}"
  DB_USER="${POKER_DB_USER:-pkapp}"
  MYSQL_PWD="${POKER_DB_PASSWORD:-}" mysql --connect-timeout=5 \
    -h"$DB_HOST" -P"$DB_PORT" -u"$DB_USER" -N -B "$DB_NAME" -e "select 1" >/dev/null 2>&1 \
    && ok "MySQL $DB_NAME 可连接" || bad "MySQL $DB_NAME 不可连接"

  PYTHON="${POKER_PYTHON:-$APP_ROOT/venv/bin/python}"
  if [ -x "$PYTHON" ] && [ -d "$APP_ROOT/src" ]; then
    if (cd "$APP_ROOT/src" && "$PYTHON" -c 'from processor import accountService; ok, note = accountService.checkService(); print(note); raise SystemExit(0 if ok else 1)' >/dev/null 2>&1); then
      ok "账号服务可达"
    else
      warn "账号服务不可达（已登录会话不受影响，登录/注册会 503）"
    fi
  else
    warn "跳过账号服务探测（找不到 venv/python）"
  fi
else
  warn "跳过 MySQL/账号服务探测（POKER_APP_ROOT 或 .env 不可读）"
fi

# 4) 磁盘余量（低于 5% 告警）
if [ -n "$APP_ROOT" ] && [ -d "$APP_ROOT" ]; then
  USE=$(df -P "$APP_ROOT" | awk 'NR==2 {gsub("%","",$5); print $5}')
  if [ -n "$USE" ] && [ "$USE" -ge 95 ]; then
    warn "磁盘使用率 ${USE}%"
  else
    ok "磁盘使用率 ${USE:-?}%"
  fi
fi

echo "== 结果：$([ "$FAIL" -eq 0 ] && echo PASS || echo FAIL)$([ "$WARN" -eq 1 ] && echo '（含告警）') =="
exit "$FAIL"
