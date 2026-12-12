"""路由依赖：JWT -> 用户上下文（S1 占位，S3 实现）。

S1 只固定签名与失败口径：未带有效凭证一律 `UNAUTHORIZED`（401），避免各路由自行判断。
"""

from fastapi import Request

from common.bizCommon import BizError

__all__ = ["current_user"]


def current_user(request: Request) -> dict:
    """解析 `Authorization: Bearer <JWT>` 并返回用户上下文。

    S3 之前没有签发链路，此处固定抛 401；调用方不必关心鉴权细节。
    返回形状：`{"login_id": str, "role": str}`（S3 再补 `groups` 等字段）。
    """
    raise BizError("UNAUTHORIZED")
