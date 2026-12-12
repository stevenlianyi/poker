"""公共 schema：错误体与分页形状（04 §1）。

错误体固定 `{"detail": "中文提示", "code": "ERROR_CODE"}`；
`ApiError` 只用于 OpenAPI 文档声明，运行期由 `main/app.py` 的异常处理器直接构造 JSON。
"""

from pydantic import BaseModel, Field

__all__ = ["ApiError", "apiErrorContent"]


class ApiError(BaseModel):
    """统一错误响应。"""

    code: str = Field(description="错误码，取值见 04 §10.1")
    detail: str = Field(default="", description="中文提示，可直接展示给用户")


def apiErrorContent(code: str, detail: str = "") -> dict[str, str]:
    """构造错误体内容（供异常处理器使用）。"""
    from common.bizCommon import messageOf

    return {"code": code, "detail": (detail or "").strip() or messageOf(code)}
