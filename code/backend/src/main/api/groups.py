"""好友群、成员与用户偏好路由（协议口径见 04 §3、§4）。

分层纪律（01 §2）：本文件只做 HTTP 转换（鉴权依赖 + Pydantic + 错误码），
权限判定与写库编排全部在 `processor/groupService.py`。
群上下文由 `main/deps.current_group` 解析（路径 / query / lastGroupID），
群域写操作再经 `require_group_admin` 收一道口子。

与 04 的差异（S4 任务书要求）：
  - 新增 `POST /api/groups/{group_code}/transfer-owner`（04 原文称 OWNER 不可转让）；
  - 成员重复添加按验收清单返回 400 `MEMBER_ALREADY_EXISTS`（04 §10.1 记 409）。
"""

from fastapi import APIRouter, Depends
from pydantic import BaseModel

from main.deps import (
    CurrentUser,
    GroupContext,
    current_group,
    current_user,
    require_group_admin,
)
from processor import groupService
from schemas.auth import OkResponse
from schemas.group import (
    AddMemberRequest,
    CreateGroupRequest,
    GroupDetailResponse,
    GroupListResponse,
    GroupResponse,
    MemberListResponse,
    MemberResponse,
    PrefsResponse,
    TransferOwnerRequest,
    UpdateGroupRequest,
    UpdateMemberRequest,
    UpdatePrefsRequest,
)

router = APIRouter(tags=["groups"])


def _providedFields(payload: BaseModel) -> dict:
    """PATCH 语义：只处理显式给出的字段（JSON 里没出现或为 null 的键不写库）。"""
    return {
        name: getattr(payload, name)
        for name in payload.model_fields_set
        if getattr(payload, name) is not None
    }


# ---------------------------------------------------------------- 群


@router.get("/groups", response_model=GroupListResponse, summary="我的好友群")
def list_groups(user: CurrentUser = Depends(current_user)) -> dict:
    return {"groups": groupService.listMyGroups(user.login_id)}


@router.post("/groups", response_model=GroupResponse, summary="创建好友群")
def create_group(payload: CreateGroupRequest, user: CurrentUser = Depends(current_user)) -> dict:
    group = groupService.createGroup(user.login_id, payload.group_name, payload.group_code)
    return {"group": group}


@router.get("/groups/{group_code}", response_model=GroupDetailResponse, summary="好友群详情")
def get_group(groupContext: GroupContext = Depends(current_group)) -> dict:
    return {
        "group": groupService.groupOut(groupContext.asDict()),
        "viewer": groupContext.public(),
    }


@router.patch("/groups/{group_code}", response_model=GroupResponse, summary="修改好友群资料")
def patch_group(
    payload: UpdateGroupRequest,
    user: CurrentUser = Depends(current_user),
    groupContext: GroupContext = Depends(require_group_admin),
) -> dict:
    fields = _providedFields(payload)
    return {
        "group": groupService.updateGroup(user.login_id, groupContext.group_id, fields)
    }


@router.post(
    "/groups/{group_code}/transfer-owner",
    response_model=GroupResponse,
    summary="转让群主",
)
def transfer_owner(
    payload: TransferOwnerRequest,
    user: CurrentUser = Depends(current_user),
    groupContext: GroupContext = Depends(current_group),
) -> dict:
    return {
        "group": groupService.transferOwner(
            user.login_id, groupContext.group_id, payload.login_id
        )
    }


# ---------------------------------------------------------------- 成员


@router.get(
    "/groups/{group_code}/members",
    response_model=MemberListResponse,
    summary="群成员列表",
)
def list_members(
    user: CurrentUser = Depends(current_user),
    groupContext: GroupContext = Depends(current_group),
) -> dict:
    return {"members": groupService.listMembers(user.login_id, groupContext.group_id)}


@router.post(
    "/groups/{group_code}/members",
    response_model=MemberResponse,
    summary="添加群成员",
)
def add_member(
    payload: AddMemberRequest,
    user: CurrentUser = Depends(current_user),
    groupContext: GroupContext = Depends(require_group_admin),
) -> dict:
    return {
        "member": groupService.addMember(
            user.login_id,
            groupContext.group_id,
            payload.login_id,
            payload.member_role,
        )
    }


@router.patch(
    "/groups/{group_code}/members/{login_id}",
    response_model=MemberResponse,
    summary="修改群成员角色、状态或昵称",
)
def update_member(
    login_id: str,
    payload: UpdateMemberRequest,
    user: CurrentUser = Depends(current_user),
    groupContext: GroupContext = Depends(require_group_admin),
) -> dict:
    return {
        "member": groupService.updateMember(
            user.login_id,
            groupContext.group_id,
            login_id,
            payload.member_role,
            payload.member_status,
            payload.nick_name,
        )
    }


@router.delete(
    "/groups/{group_code}/members/{login_id}",
    response_model=OkResponse,
    summary="移除群成员",
)
def remove_member(
    login_id: str,
    user: CurrentUser = Depends(current_user),
    groupContext: GroupContext = Depends(require_group_admin),
) -> OkResponse:
    groupService.removeMember(user.login_id, groupContext.group_id, login_id)
    return OkResponse(ok=True)


# ---------------------------------------------------------------- 用户偏好


@router.get("/prefs", response_model=PrefsResponse, summary="我的偏好")
def get_prefs(user: CurrentUser = Depends(current_user)) -> dict:
    return {"prefs": groupService.getPrefs(user.login_id)}


@router.patch("/prefs", response_model=PrefsResponse, summary="修改我的偏好")
def patch_prefs(payload: UpdatePrefsRequest, user: CurrentUser = Depends(current_user)) -> dict:
    return {"prefs": groupService.updatePrefs(user.login_id, _providedFields(payload))}
