"""皮肤路由（04 §8 #38–#39，只读两个端点）。

分层（01 §2）：路由只做「解析群上下文 → 调 skinService → 套响应模型 + 缓存头」。
一期不开放上传，因此**没有** POST/PATCH/DELETE（05 §5.5）；
后端不代理图片：`assets` 只是静态 URL，实际文件由 Nginx / 本地静态托管出。

权限（S13 验收）：清单是管理页端点，仅群主/管理员/系统管理员可读；
普通成员 403 `NOT_GROUP_ADMIN`。manifest 只要求登录（内置皮肤对所有登录用户可见）。
"""

from fastapi import APIRouter, Depends, Request, Response

from main.deps import CurrentUser, current_user
from processor import groupService, skinService
from schemas.skin import SkinListResponse, SkinManifestOut

router = APIRouter(prefix="/skins", tags=["skins"])

# 清单随群默认皮肤变化：每次回源协商（ETag 命中仍 304），不让浏览器本地缓存盖住更新。
# 04 §8 只对 manifest 规定 `public, max-age=86400`，该口径在下面单独使用。
_LIST_CACHE_CONTROL = "private, no-cache"
_MANIFEST_CACHE_CONTROL = "public, max-age=86400"


def _adminGroupID(user: CurrentUser, groupCode: str) -> int:
    """管理页的群范围：显式 group_code 优先，否则取 lastGroupID / 第一个群。

    系统管理员没有加入任何群时退回 `0`（只看全局内置皮肤），不伪造成员身份；
    普通成员（非管理角色）→ 403 NOT_GROUP_ADMIN。
    """
    code = str(groupCode or "").strip() or groupService.defaultGroupCode(user.login_id)
    if not code:
        if user.is_admin:
            return 0
        raise groupService.GroupServiceError("BAD_REQUEST", "请先选择一个好友群")

    context = groupService.resolveGroupContext(user.login_id, code)
    role = str(context.get("member_role") or "")
    if role not in groupService.MANAGE_ROLES and not user.is_admin:
        raise groupService.GroupServiceError("NOT_GROUP_ADMIN")
    return int(context.get("group_id") or 0)


def _negotiated(
    request: Request, response: Response, payload: dict, cacheControl: str
) -> Response | dict:
    """套 ETag 与缓存头；`If-None-Match` 命中返回 304（04 §8）。"""
    etag = skinService.etagOf(payload)
    headers = {"ETag": etag, "Cache-Control": cacheControl}
    if skinService.etagMatches(request.headers.get("if-none-match", ""), etag):
        return Response(status_code=304, headers=headers)
    response.headers.update(headers)
    return payload


@router.get("", response_model=SkinListResponse, summary="皮肤清单（管理页只读）")
def list_skins(
    request: Request,
    response: Response,
    group_code: str = "",
    user: CurrentUser = Depends(current_user),
) -> Response | dict:
    """04 §8 #38：内置 + 本群皮肤（本期只有 `cc0-classic`），附 `fallback`。

    响应头带 `ETag`；客户端二次请求带 `If-None-Match` 时返回 304（无响应体）。
    """
    groupID = _adminGroupID(user, group_code)
    return _negotiated(
        request, response, skinService.listSkins(groupID), _LIST_CACHE_CONTROL
    )


@router.get(
    "/{skin_code}/manifest",
    response_model=SkinManifestOut,
    summary="单皮肤资源清单",
)
def get_skin_manifest(
    skin_code: str,
    request: Request,
    response: Response,
    user: CurrentUser = Depends(current_user),
) -> Response | dict:
    """04 §8 #39：`{skin_code, card_aspect, fallback, assets}` + `ETag`。

    `assets` 恒 56 条（05 §5.1），路径固定 `/pokerapp/cards/{skin}/{key}.svg`；
    皮肤不存在或跨群不可见 → 404 `SKIN_NOT_FOUND`。
    """
    return _negotiated(
        request,
        response,
        skinService.manifest(user.login_id, skin_code),
        _MANIFEST_CACHE_CONTROL,
    )
