"""pytest 公共夹具：把 `code/backend/src` 加入 sys.path，默认不连数据库。

`MYSQL_SKIP_CONNECT=1` 保证 S1 阶段（以及无库的 CI）导入整条链路不会建连；
S2 起的库相关用例用 `pytest.mark.skipif` 自行判断。
"""

import os
import sys
from pathlib import Path

import pytest

SRC_DIR = Path(__file__).resolve().parents[1]
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

os.environ.setdefault("POKER_APP_ENV", "local")
os.environ.setdefault("MYSQL_SKIP_CONNECT", "1")
# 单测绝不触达真实账号服务：空地址让探活立即返回「未配置」，用例里用 monkeypatch 假实现
os.environ.setdefault("POKER_ACCOUNT_BASE_URL", "")


@pytest.fixture(scope="session")
def client():
    """FastAPI 测试客户端（走完整 lifespan，含日志初始化）。"""
    from fastapi.testclient import TestClient

    from main.app import app

    with TestClient(app) as testClient:
        yield testClient
