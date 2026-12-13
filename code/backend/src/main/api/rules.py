"""玩法族与规则模板路由（04 §5，8 个端点）。

分层纪律（01 §2）：本文件只做「解析参数 → 群上下文 → 调 ruleService → 套响应模型」。
权限、族能力校验、事务、快照冻结与错误码都在 `processor/ruleService.py`；
族差异只走 capability，本文件不出现按族名分支的判断（03 §7）。

与 04 的差异（S5 任务书要求）：
  - 新增 `POST /api/rules/templates/{template_id}/snapshot`：开桌前预览冻结快照，
    与 S6 开桌用的是同一个 `buildSnapshot()`，不写任何表；
  - `DELETE` 为软删（`delFlag='1'`），「停用」走 `PATCH {active_flag:false}`（`activeFlag='0'`）。
"""

from fastapi import APIRouter, Depends

from main.deps import (
    CurrentUser,
    GroupContext,
    current_group,
    current_user,
)
from processor import groupService, ruleService
from schemas.auth import OkResponse
from schemas.rule import (
    RuleFamilyListResponse,
    RuleSnapshotPreviewRequest,
    RuleSnapshotResponse,
    RuleTemplateCopyRequest,
    RuleTemplateCreateRequest,
    RuleTemplateListResponse,
    RuleTemplateResponse,
    RuleTemplateUpdateRequest,
)

router = APIRouter(prefix="/rules", tags=["rules"])


def _groupOf(user: CurrentUser, groupCode: str, fallback: GroupContext) -> GroupContext:
    """请求体里的 group_code 优先；缺省用当前群（04 §1 的解析顺序）。"""
    code = (groupCode or "").strip()
    if not code or code == fallback.group_code:
        return fallback
    return GroupContext(**groupService.resolveGroupContext(user.login_id, code))


@router.get("/families", response_model=RuleFamilyListResponse, summary="玩法族清单")
def list_families(user: CurrentUser = Depends(current_user)) -> dict:
    """03 §2 的 3 个族；`ready=false` 的族可列模板但不可开局。"""
    return {"families": ruleService.listFamilies(user.login_id)}


@router.get("/templates", response_model=RuleTemplateListResponse, summary="规则模板列表")
def list_templates(
    rule_family_code: str = "",
    user: CurrentUser = Depends(current_user),
    context: GroupContext = Depends(current_group),
) -> dict:
    """本群模板 + 全局预置，只列启用项（04 §5 #20）。"""
    return {
        "templates": ruleService.listTemplates(
            user.login_id, context.group_id, rule_family_code
        )
    }


@router.post("/templates", response_model=RuleTemplateResponse, summary="新建规则模板")
def create_template(
    payload: RuleTemplateCreateRequest,
    user: CurrentUser = Depends(current_user),
    context: GroupContext = Depends(current_group),
) -> dict:
    """群成员可建模板；`config` 按族 capability 逐项校验（04 §5 #21）。"""
    group = _groupOf(user, payload.group_code, context)
    return {
        "template": ruleService.createTemplate(
            user.login_id,
            group.group_id,
            payload.rule_family_code,
            payload.template_name,
            payload.description,
            payload.config,
        )
    }


@router.get(
    "/templates/{template_id}", response_model=RuleTemplateResponse, summary="规则模板详情"
)
def get_template(
    template_id: int,
    user: CurrentUser = Depends(current_user),
    context: GroupContext = Depends(current_group),
) -> dict:
    """本群成员或全局预置可见；跨群 403（04 §5 #22）。"""
    return {
        "template": ruleService.getTemplate(user.login_id, context.group_id, template_id)
    }


@router.patch(
    "/templates/{template_id}", response_model=RuleTemplateResponse, summary="修改规则模板"
)
def update_template(
    template_id: int,
    payload: RuleTemplateUpdateRequest,
    user: CurrentUser = Depends(current_user),
    context: GroupContext = Depends(current_group),
) -> dict:
    """创建者或群主/管理员可改；预置模板 403 `TEMPLATE_PRESET_READONLY`（04 §5 #23）。"""
    return {
        "template": ruleService.updateTemplate(
            user.login_id,
            context.group_id,
            template_id,
            templateName=payload.template_name,
            description=payload.description,
            rawConfig=payload.config,
            activeFlag=payload.active_flag,
            ruleFamilyCode=payload.rule_family_code,
        )
    }


@router.delete("/templates/{template_id}", response_model=OkResponse, summary="删除规则模板")
def delete_template(
    template_id: int,
    user: CurrentUser = Depends(current_user),
    context: GroupContext = Depends(current_group),
) -> dict:
    """软删（`delFlag='1'`）；仅群主/管理员，预置不可删（04 §5 #24）。"""
    return ruleService.deleteTemplate(user.login_id, context.group_id, template_id)


@router.post(
    "/templates/{template_id}/copy", response_model=RuleTemplateResponse, summary="复制规则模板"
)
def copy_template(
    template_id: int,
    payload: RuleTemplateCopyRequest,
    user: CurrentUser = Depends(current_user),
    context: GroupContext = Depends(current_group),
) -> dict:
    """复制为群模板（预置模板的「另存为」入口，04 §5 #25）。"""
    group = _groupOf(user, payload.group_code, context)
    return {
        "template": ruleService.copyTemplate(
            user.login_id, group.group_id, template_id, payload.template_name
        )
    }


@router.post(
    "/templates/{template_id}/snapshot",
    response_model=RuleSnapshotResponse,
    summary="预览规则快照",
)
def preview_snapshot(
    template_id: int,
    payload: RuleSnapshotPreviewRequest | None = None,
    user: CurrentUser = Depends(current_user),
    context: GroupContext = Depends(current_group),
) -> dict:
    """按开桌口径冻结一份快照（只读预览，不写表；03 §6.1、§6.2）。"""
    overrides = {}
    if payload is not None and payload.turn_timeout is not None:
        overrides["turn_timeout"] = payload.turn_timeout
    if payload is not None and payload.decks is not None:
        overrides["decks"] = payload.decks
    return {
        "rule_snapshot": ruleService.previewSnapshot(
            user.login_id, context.group_id, template_id, overrides
        )
    }
