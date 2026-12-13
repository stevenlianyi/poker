"""本地环境设置：按 APP_ENV 选择环境、推导运行期路径，并对外暴露 `settings`。

环境（`POKER_APP_ENV`，默认 local）：
    local        —— 本机开发：日志落 code/backend/log，附属数据落 code/backend/data
    test_server  —— 测试服：目录同构，地址与口令全部由 .env 给出
    server_01    —— 生产：目录由部署位置决定（code/backend 对应 <APP_ROOT>）

职责边界：
    本文件只做「环境选择 + 派生路径 + 只读属性」；
    常量、默认值与 .env 字段读取在 `config/basicSettings.py`。
"""

import os
from functools import lru_cache
from pathlib import Path

from config.basicSettings import CODE_DIR, PUBLIC_URL, BasicSettings

DEFAULT_APP_ENV = "local"
_RAW_APP_ENV = (os.getenv("POKER_APP_ENV") or DEFAULT_APP_ENV).strip().lower()

# 生产环境别名：部署文档与运维习惯用 prod，代码内统一归一到 server_01
APP_ENV_ALIASES = {"prod": "server_01", "production": "server_01"}
APP_ENV = APP_ENV_ALIASES.get(_RAW_APP_ENV, _RAW_APP_ENV)

# 环境映射：只放「必须按环境区分、又不适合写进 .env」的项。
ENV_PRESETS: dict[str, dict[str, object]] = {
    "local": {"cors_origins": "*"},
    "test_server": {"cors_origins": ""},
    "server_01": {"cors_origins": ""},
}

# 前端构建产物：config -> src -> backend -> code，即 code/frontend/dist。
# 仅本地开发时由后端托管；生产由 Nginx 平铺到 <WEB_ROOT>/pokerapp。
FRONTEND_DIST = CODE_DIR / "frontend" / "dist"


class Settings(BasicSettings):
    """基础设置 + 环境名 + 派生路径（派生项都是只读属性）。"""

    app_env: str = APP_ENV

    @property
    def cors_origin_list(self) -> list[str]:
        raw = (self.cors_origins or "").strip()
        if not raw:
            return []
        if raw == "*":
            return ["*"]
        return [item.strip() for item in raw.split(",") if item.strip()]

    @property
    def log_level_value(self) -> str:
        return (self.log_level or "INFO").strip().upper()

    @property
    def frontend_dist(self) -> Path:
        """前端产物目录，目录不存在时调用方跳过静态挂载。"""
        return FRONTEND_DIST

    @property
    def public_url(self) -> str:
        return PUBLIC_URL

    def ensure_dirs(self) -> None:
        """启动时保证 log/ 与 data/ 骨架存在，缺目录不能让服务起不来。"""
        for path in (self.log_dir, self.data_dir, self.data_dir / "backup"):
            try:
                path.mkdir(parents=True, exist_ok=True)
            except OSError:
                continue


def _preset_values() -> dict[str, object]:
    """取当前环境映射，环境变量优先——.env 永远压过这里的默认值。"""
    preset = ENV_PRESETS.get(APP_ENV, {})
    return {key: value for key, value in preset.items() if f"POKER_{key.upper()}" not in os.environ}


@lru_cache
def get_settings() -> Settings:
    return Settings(**_preset_values())


settings = get_settings()

__all__ = [
    "APP_ENV",
    "ENV_PRESETS",
    "FRONTEND_DIST",
    "PUBLIC_URL",
    "Settings",
    "get_settings",
    "settings",
]
