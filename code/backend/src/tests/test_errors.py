"""统一错误体（S1 验收：未知 `/api/*` 返回 JSON 404，不是 HTML）。"""

import pytest

from common.bizCommon import BizError, httpStatusOf, messageOf
from main.deps import current_user


def test_unknown_api_path_returns_json_404(client):
    response = client.get("/api/nope")
    assert response.status_code == 404
    assert response.headers["content-type"].startswith("application/json")
    body = response.json()
    assert body["code"] == "NOT_FOUND"
    assert body["detail"]
    assert set(body.keys()) == {"code", "detail"}


def test_unknown_api_path_with_nested_segments(client):
    response = client.get("/api/rooms/code/999999")
    assert response.status_code == 404
    assert response.json()["code"] == "NOT_FOUND"


def test_biz_error_carries_code_and_status():
    error = BizError("UNAUTHORIZED")
    assert error.code == "UNAUTHORIZED"
    assert error.httpStatus == 401
    assert error.message == messageOf("UNAUTHORIZED")


def test_biz_error_detail_overrides_message():
    error = BizError("RULE_PARAM_UNKNOWN", "不支持的规则参数：foo")
    assert error.message == "不支持的规则参数：foo"
    assert error.httpStatus == httpStatusOf("RULE_PARAM_UNKNOWN")


def test_current_user_placeholder_rejects_anonymous():
    with pytest.raises(BizError) as excinfo:
        current_user(None)
    assert excinfo.value.code == "UNAUTHORIZED"
