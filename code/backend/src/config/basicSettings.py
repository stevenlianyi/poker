"""基础设置：版本号、默认常量、环境变量读取（前缀 `POKER_`）。

与 `config/localSettings.py` 的分工：
  本文件 —— 与部署环境无关的东西：VERSION、URL 前缀、默认值、常量；
  localSettings.py —— 按 APP_ENV 选择环境、推导运行期路径、对外暴露 `settings`。

目录纪律（勿改，运维与 .gitignore 均按此约定）：

    code/backend/src/   —— 只放代码，不产生任何运行时产物
    code/backend/log/   —— 所有日志
    code/backend/data/  —— 所有附属数据（备份、静态图片）
"""

from pathlib import Path

from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

# 唯一权威版本号：前端 package.json 与登录页镜像此值（01 §12）
VERSION = "0.2.0"

# basicSettings.py -> config -> src -> backend，即 code/backend
BACKEND_DIR = Path(__file__).resolve().parents[2]
# code
CODE_DIR = BACKEND_DIR.parent

# 运行期目录默认值：按 __file__ 推算，不随进程 cwd 漂移
DEFAULT_LOG_DIR = BACKEND_DIR / "log"
DEFAULT_DATA_DIR = BACKEND_DIR / "data"

# 前端资源基准路径（01 §11）：本地由本服务挂载 dist，生产由 Nginx 出
PUBLIC_URL = "/pokerapp"
# REST 前缀（04 §1）
API_PREFIX = "/api"

# 邀请码：6 位数字、首位非 0（02 §3.7、04 §6）
INVITE_CODE_PATTERN = r"^[1-9][0-9]{5}$"

# JWT（S3 签发，S1 只留常量）
DEFAULT_SECRET_KEY = "dev-only-insecure-key-change-me-32bytes"
DEFAULT_TOKEN_TTL_HOURS = 12

# CORS：生产同源，默认留空即关闭跨域
DEFAULT_CORS_ORIGINS = ""

# 账号服务 contentHub acis（01 §5）——账号不是本系统资产，只做客户端与档案镜像
DEFAULT_ACCOUNT_BASE_URL = "http://127.0.0.1:8160/acis"
DEFAULT_ACCOUNT_ALLOW_REGISTER = False
DEFAULT_ACCOUNT_ALLOW_PASSWORD_RESET = True
DEFAULT_ACCOUNT_TIMEOUT_SECONDS = 30
DEFAULT_ACCOUNT_DEFAULT_ROLE = "member"
# 账号服务管理员角色白名单（与 contentHub 的 USER_ADMIN_ROLE_LIST 一致）
USER_ADMIN_ROLE_LIST = ("administrator", "manager")
# 本系统角色 -> 账号服务 roleName
ROLE_ACCOUNT_ROLE = {"admin": "administrator", "member": "customer"}

# 验证码本地限流（01 §5.4、04 §2）：只记发送时间与失败次数，不存验证码
DEFAULT_AUTH_VERIFY_CODE_COOLDOWN_SECONDS = 60
DEFAULT_AUTH_VERIFY_CODE_MAX_ATTEMPTS = 5
# 账号服务侧验证码有效期（仅用于对外 expire_seconds 文案）
AUTH_VERIFY_CODE_EXPIRE_SECONDS = 600

# 出牌限时默认关闭：不下发 deadline、不显示倒计时、不自动出牌（07 §0.5）
DEFAULT_TURN_TIMEOUT_ENABLED = False
TURN_TIMEOUT_MIN_SECONDS = 10
TURN_TIMEOUT_MAX_SECONDS = 120

# 房间与座位（01 §9.2、§10）
DEFAULT_MAX_ACTIVE_ROOMS = 200
DEFAULT_SEAT_RESERVE_SECONDS = 180

# 观战：每座 10 人、全房 40、断线保留 60 秒（01 §10）
DEFAULT_SPECTATE_LIMIT_PER_SEAT = 10
DEFAULT_SPECTATE_TOTAL = 40
DEFAULT_SPECTATE_RESERVE_SECONDS = 60

# 聊天：5 秒 3 条、单条 200 字（04 §9.9）
DEFAULT_CHAT_RATE_WINDOW = 5
DEFAULT_CHAT_RATE_LIMIT = 3
CHAT_MAX_LENGTH = 200

# 分页统一口径（04 §1）
DEFAULT_PAGE_LIMIT = 20
MAX_PAGE_LIMIT = 100
DEFAULT_HISTORY_LIMIT = 30
DEFAULT_CHAT_LIMIT = 50


def intInRange(value, low: int, high: int, defaultValue: int) -> int:
    """把环境变量里的值收敛到合法区间；非法/缺失一律回退默认，启动不因此失败。"""
    try:
        number = int(value)
    except (TypeError, ValueError):
        return defaultValue
    if number < low or number > high:
        return defaultValue
    return number


class BasicSettings(BaseSettings):
    """全部来自环境变量（前缀 `POKER_`）或本地 `.env`。"""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        env_prefix="POKER_",
        extra="ignore",
        case_sensitive=False,
    )

    secret_key: str = DEFAULT_SECRET_KEY
    token_ttl_hours: int = DEFAULT_TOKEN_TTL_HOURS
    cors_origins: str = DEFAULT_CORS_ORIGINS
    log_level: str = "INFO"

    # 运行时目录：允许用 POKER_LOG_DIR / POKER_DATA_DIR 覆盖
    log_dir: Path = DEFAULT_LOG_DIR
    data_dir: Path = DEFAULT_DATA_DIR

    # 账号服务与两个开关（01 §5.1、§12）
    account_base_url: str = DEFAULT_ACCOUNT_BASE_URL
    account_allow_register: bool = DEFAULT_ACCOUNT_ALLOW_REGISTER
    account_allow_password_reset: bool = DEFAULT_ACCOUNT_ALLOW_PASSWORD_RESET
    account_timeout_seconds: int = DEFAULT_ACCOUNT_TIMEOUT_SECONDS
    account_default_role: str = DEFAULT_ACCOUNT_DEFAULT_ROLE

    # 验证码限流：冷却秒数与连续失败锁定次数（进程内计数）
    auth_verify_code_cooldown_seconds: int = DEFAULT_AUTH_VERIFY_CODE_COOLDOWN_SECONDS
    auth_verify_code_max_attempts: int = DEFAULT_AUTH_VERIFY_CODE_MAX_ATTEMPTS

    # 实时层上限
    max_active_rooms: int = DEFAULT_MAX_ACTIVE_ROOMS
    seat_reserve_seconds: int = DEFAULT_SEAT_RESERVE_SECONDS

    spectate_limit_per_seat: int = DEFAULT_SPECTATE_LIMIT_PER_SEAT
    spectate_total: int = DEFAULT_SPECTATE_TOTAL
    spectate_reserve_seconds: int = DEFAULT_SPECTATE_RESERVE_SECONDS

    chat_rate_window: int = DEFAULT_CHAT_RATE_WINDOW
    chat_rate_limit: int = DEFAULT_CHAT_RATE_LIMIT

    @field_validator(
        "max_active_rooms",
        "seat_reserve_seconds",
        "spectate_limit_per_seat",
        "spectate_total",
        "spectate_reserve_seconds",
        "chat_rate_window",
        "chat_rate_limit",
        "account_timeout_seconds",
        "auth_verify_code_cooldown_seconds",
        "auth_verify_code_max_attempts",
        mode="before",
    )
    @classmethod
    def _rangeFallback(cls, value, info):
        ranges = {
            "max_active_rooms": (1, 5000, DEFAULT_MAX_ACTIVE_ROOMS),
            "seat_reserve_seconds": (0, 3600, DEFAULT_SEAT_RESERVE_SECONDS),
            "spectate_limit_per_seat": (1, 10, DEFAULT_SPECTATE_LIMIT_PER_SEAT),
            "spectate_total": (1, 100, DEFAULT_SPECTATE_TOTAL),
            "spectate_reserve_seconds": (0, 3600, DEFAULT_SPECTATE_RESERVE_SECONDS),
            "chat_rate_window": (1, 60, DEFAULT_CHAT_RATE_WINDOW),
            "chat_rate_limit": (1, 30, DEFAULT_CHAT_RATE_LIMIT),
            "account_timeout_seconds": (1, 60, DEFAULT_ACCOUNT_TIMEOUT_SECONDS),
            "auth_verify_code_cooldown_seconds": (
                0,
                3600,
                DEFAULT_AUTH_VERIFY_CODE_COOLDOWN_SECONDS,
            ),
            "auth_verify_code_max_attempts": (1, 20, DEFAULT_AUTH_VERIFY_CODE_MAX_ATTEMPTS),
        }
        low, high, defaultValue = ranges.get(info.field_name, (0, 0, 0))
        if value is None or value == "":
            return defaultValue
        return intInRange(value, low, high, defaultValue)

    @property
    def account_register_enabled(self) -> bool:
        return bool(self.account_allow_register)

    @property
    def account_password_reset_enabled(self) -> bool:
        return bool(self.account_allow_password_reset)
