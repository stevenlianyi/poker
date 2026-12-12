"""路由依赖：JWT -> 当前用户；群上下文；系统管理员 / 群管理员判定。

S3 口径（01 §5、04 §2）：
  - JWT 由本系统签发：`sub` = loginID（字符串），`role` = admin/member；
  - `current_user` 解出 JWT 后回查 `USER_BASIC` 得到摘要（昵称/头像/角色名/启用标记），
    **好友群信息不进 JWT**；
  - 任何一环不成立（缺头、篡改、过期、档案不存在）一律 401 `UNAUTHORIZED`，
    文案统一，不区分原因；账号停用 → 403 `FORBIDDEN`。

S4 口径（01 §6）：
  - `current_group` 解析「路径参数 group_code → query 参数 group_code → pk_user_pref.lastGroupID」，
    再校验成员资格与群状态，结果固化为 `GroupContext` 注入路由；
  - 群不存在 / 非成员 / 跨群一律 403 `NOT_GROUP_MEMBER`（统一文案，不泄露群是否存在）；
  - 群 `groupStatus != ENABLED` → 403 `GROUP_DISABLED`；
  - `require_group_admin` 管「群主/群管理员」，`require_system_admin` 管「系统管理员」，两者互不替代。
"""

from dataclasses import dataclass

from fastapi import Depends, Header, Request

from common.securityCommon import decode_access_token, role_from_payload
from processor import accountService, groupService

_UNAUTHORIZED_MESSAGE = "登录已失效，请重新登录"

__all__ = [
    "CurrentUser",
    "GroupContext",
    "current_group",
    "current_user",
    "current_user_from_token",
    "current_user_optional",
    "require_admin",
    "require_group_admin",
    "require_system_admin",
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


def current_user_optional(authorization: str | None = Header(default=None)) -> CurrentUser | None:
    """可选鉴权（S6）：`GET /api/rooms/code/{room_code}` 是公开端点（邀请码即凭证）。

    区别只在「缺头」：没带 token 视为匿名访客（is_member=false），
    带了一个坏 token 仍然 401——客户端 bug 不能被静默降级成匿名。
    """
    token = _extract_token(authorization)
    if not token:
        return None
    return current_user(authorization)


def require_admin(user: CurrentUser = Depends(current_user)) -> CurrentUser:
    """系统管理员（本系统全局角色 admin），与「好友群管理员」无关。"""
    if not user.is_admin:
        raise accountService.AccountServiceError("FORBIDDEN")
    return user


def require_system_admin(user: CurrentUser = Depends(current_user)) -> CurrentUser:
    """系统管理员依赖的显式别名：与 `require_group_admin`（群主/群管理员）区分。"""
    return require_admin(user)


@dataclass(frozen=True)
class GroupContext:
    """群上下文（01 §6.2）：已校验成员资格与群状态的不可变快照。"""

    group_id: int
    group_code: str
    group_name: str
    owner_login_id: str
    member_role: str
    group_status: str = groupService.GROUP_ENABLED
    default_rule_family_code: str = ""
    default_skin_code: str = ""

    @property
    def is_owner(self) -> bool:
        return self.member_role == groupService.ROLE_OWNER

    @property
    def can_manage(self) -> bool:
        return self.member_role in groupService.MANAGE_ROLES

    def asDict(self) -> dict:
        return {
            "group_id": self.group_id,
            "group_code": self.group_code,
            "group_name": self.group_name,
            "owner_login_id": self.owner_login_id,
            "member_role": self.member_role,
            "group_status": self.group_status,
            "default_rule_family_code": self.default_rule_family_code,
            "default_skin_code": self.default_skin_code,
        }

    def public(self) -> dict:
        """01 §6.2 的 viewer 形状。"""
        return {
            "group_id": self.group_id,
            "group_code": self.group_code,
            "member_role": self.member_role,
            "can_manage": self.can_manage,
        }


def current_group(
    request: Request, user: CurrentUser = Depends(current_user)
) -> GroupContext:
    """解析群上下文：路径参数优先，其次 query 参数，最后 pk_user_pref.lastGroupID。

    群域接口缺 `group_code` 且无 lastGroupID → 400（01 §7.3：不返回全库数据）。
    """
    rawCode = request.path_params.get("group_code") or request.query_params.get("group_code") or ""
    groupCode = str(rawCode or "").strip()

    if not groupCode:
        groupCode = groupService.defaultGroupCode(user.login_id)
        if not groupCode:
            raise groupService.GroupServiceError("BAD_REQUEST", "请先选择一个好友群")

    groupContext = groupService.resolveGroupContext(user.login_id, groupCode)
    return GroupContext(**groupContext)


def require_group_admin(groupContext: GroupContext = Depends(current_group)) -> GroupContext:
    """群主或群管理员（OWNER / ADMIN）；普通成员 403 NOT_GROUP_ADMIN。"""
    if not groupContext.can_manage:
        raise groupService.GroupServiceError("NOT_GROUP_ADMIN")
    return groupContext
