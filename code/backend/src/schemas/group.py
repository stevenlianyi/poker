"""好友群与用户偏好的请求/响应模型（协议口径见 04 §3、§4）。

字段一律 snake_case，与 DB 的 camelCase 列由 processor/groupService 映射；
成员角色只暴露 OWNER / ADMIN / MEMBER，`member_role` 入参只接受 ADMIN / MEMBER。
"""

from typing import Literal

from pydantic import BaseModel

MemberRole = Literal["OWNER", "ADMIN", "MEMBER"]
AssignableRole = Literal["ADMIN", "MEMBER"]
MemberStatus = Literal["ACTIVE", "DISABLED"]


class GroupOut(BaseModel):
    """04 §3 的 group 形状。"""

    rec_id: int
    group_code: str
    group_name: str
    owner_login_id: str
    default_rule_family_code: str = ""
    default_skin_code: str = ""
    group_status: str = "ENABLED"
    member_count: int = 0
    my_role: MemberRole = "MEMBER"


class ViewerOut(BaseModel):
    """01 §6.2 的 viewer 形状（当前登录人的群身份）。"""

    group_id: int
    group_code: str
    member_role: MemberRole = "MEMBER"
    can_manage: bool = False


class GroupListResponse(BaseModel):
    groups: list[GroupOut] = []


class GroupResponse(BaseModel):
    group: GroupOut


class GroupDetailResponse(BaseModel):
    group: GroupOut
    viewer: ViewerOut


class CreateGroupRequest(BaseModel):
    group_name: str = ""
    group_code: str = ""


class UpdateGroupRequest(BaseModel):
    group_name: str | None = None
    default_rule_family_code: str | None = None
    default_skin_code: str | None = None


class MemberOut(BaseModel):
    """04 §3 的 member 形状。"""

    login_id: str
    nick_name: str = ""
    member_role: MemberRole = "MEMBER"
    member_status: str = "ACTIVE"
    joined_at: str = ""


class MemberListResponse(BaseModel):
    members: list[MemberOut] = []


class MemberResponse(BaseModel):
    member: MemberOut


class AddMemberRequest(BaseModel):
    login_id: str = ""
    member_role: AssignableRole = "MEMBER"


class UpdateMemberRequest(BaseModel):
    member_role: AssignableRole | None = None
    member_status: MemberStatus | None = None
    # owner/admin 代改成员昵称（写本地 USER_BASIC.nickName）
    nick_name: str | None = None


class TransferOwnerRequest(BaseModel):
    login_id: str = ""


class PrefsOut(BaseModel):
    """04 §4 的 prefs 形状。"""

    last_group_id: int | None = None
    skin_code: str = ""
    sound_enabled: bool = True
    sound_volume: int = 70
    chat_sound: bool = True
    card_sort_mode: str = "rank"


class PrefsResponse(BaseModel):
    prefs: PrefsOut


class UpdatePrefsRequest(BaseModel):
    last_group_id: int | None = None
    skin_code: str | None = None
    sound_enabled: bool | None = None
    sound_volume: int | None = None
    chat_sound: bool | None = None
    # 用 str 而非 Literal：越界必须落到 PREF_SORT_MODE_INVALID（04 §4），不能变成 BAD_REQUEST
    card_sort_mode: str | None = None
