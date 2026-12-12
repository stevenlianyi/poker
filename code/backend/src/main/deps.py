"""路由依赖：JWT -> 当前用户；系统管理员判定。

S3 口径（01 §5、04 §2）：
  - JWT 由本系统签发：`sub` = loginID（字符串），`role` = admin/member；
  - `current_user` 解出 JWT 后回查 `USER_BASIC` 得到摘要（昵称/头像/角色名/启用标记），
    **好友群信息不进 JWT**；
  - 任何一环不成立（缺头、篡改、过期、档案不存在）一律 401 `UNAUTHORIZED`，
    文案统一，不区分原因；账号停用 → 403 `FORBIDDEN`。
"""

from dataclasses import dataclass

from fastapi import Depends, Header

from common.securityCommon import decode_access_token, role_from_payload
from processor import accountService

_UNAUTHORIZED_MESSAGE = "登录已失效，请重新登录"

__all__ = [
    "CurrentUser",
    "current_user",
    "current_user_from_token",
    "require_admin",
]


@dataclass(frozen=True)
class CurrentUser:
    """登录用户摘要（只含 USER_BASIC 的安全列，绝不含 passwd）。"""

    login_id: str
    role: str
    role_name: str
    nick_name: str
    avatar_id: str
    active_flag: str

    @property
    def is_admin(self) -> bool:
        return self.role == accountService.ROLE_ADMIN

    @property
    def display_name(self) -> str:
        return self.nick_name or self.login_id

    def public(self) -> dict:
        """04 §2 的 user 形状。"""
        return {
            "login_id": self.login_id,
            "nick_name": self.nick_name or self.login_id,
            "avatar_id": self.avatar_id,
            "role_name": self.role_name,
            "role": self.role,
            "active_flag": self.active_flag or "1",
        }


def _extract_token(authorization: str | None) -> str | None:
    if authorization and authorization.lower().startswith("bearer "):
        token = authorization[7:].strip()
        return token or None
    return None


def current_user_from_token(token: str) -> CurrentUser | None:
    """校验 JWT 并回查 USER_BASIC；任何一环不成立都返回 None（由调用方映射 401）。"""
    payload = decode_access_token(token)
    if not payload:
        return None

    loginID = str(payload.get("sub") or "").strip()
    if not loginID:
        return None

    row = accountService.loadUserRow(loginID)
    if not row:
        return None

    return CurrentUser(
        login_id=loginID,
        role=role_from_payload(payload),
        role_name=str(row.get("roleName") or ""),
        nick_name=str(row.get("nickName") or ""),
        avatar_id=str(row.get("avatarID") or ""),
        active_flag=str(row.get("activeFlag") or "1"),
    )


def current_user(authorization: str | None = Header(default=None)) -> CurrentUser:
    """REST 鉴权依赖：`Authorization: Bearer <JWT>`。

    失败一律 401 `UNAUTHORIZED`（04 §10.1）：篡改、过期、缺头、档案不存在同一文案。
    """
    token = _extract_token(authorization)
    if not token:
        raise accountService.AccountServiceError("UNAUTHORIZED", _UNAUTHORIZED_MESSAGE)

    user = current_user_from_token(token)
    if user is None:
        raise accountService.AccountServiceError("UNAUTHORIZED", _UNAUTHORIZED_MESSAGE)
    if user.active_flag == "0":
        raise accountService.AccountServiceError("FORBIDDEN", "该账号已被停用")
    return user


def require_admin(user: CurrentUser = Depends(current_user)) -> CurrentUser:
    """系统管理员（本系统全局角色 admin），与「好友群管理员」无关。"""
    if not user.is_admin:
        raise accountService.AccountServiceError("FORBIDDEN")
    return user
