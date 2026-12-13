"""玩法族与规则模板的协议模型（04 §5）。

字段一律 snake_case；快照的五个键名是唯一例外（camelCase，03 §6.1 / 04 §1 注），
由 `processor/ruleService.buildSnapshot()` 直接产出 dict，本文件不再映射。

`config` 用 `dict` 接收而不是逐字段建模：族内参数由 capability 动态声明，
校验失败必须回 `RULE_PARAM_UNKNOWN` 等业务错误码，不能变成 FastAPI 的 422。
"""

from pydantic import BaseModel, Field

__all__ = [
    "RuleFamilyListResponse",
    "RuleFamilyOut",
    "RuleSnapshotOut",
    "RuleSnapshotPreviewRequest",
    "RuleSnapshotResponse",
    "RuleTemplateCopyRequest",
    "RuleTemplateCreateRequest",
    "RuleTemplateListResponse",
    "RuleTemplateOut",
    "RuleTemplateResponse",
    "RuleTemplateUpdateRequest",
]


class RuleFamilyOut(BaseModel):
    """04 §5 的 family 形状；`ready` 是引擎自检值，不是数据库列。"""

    rule_family_code: str
    rule_family_name: str
    deck_set_code: str = ""
    status: str = "ENABLED"
    sort_order: int = 0
    ready: bool = False
    capability: dict = Field(default_factory=dict)


class RuleFamilyListResponse(BaseModel):
    families: list[RuleFamilyOut] = Field(default_factory=list)


class RuleTemplateOut(BaseModel):
    """04 §5 的 template 形状（`config` 已按族默认值补齐）。"""

    rec_id: int
    template_code: str
    rule_family_code: str
    group_id: int = 0
    template_name: str
    description: str = ""
    preset: bool = False
    owner_login_id: str | None = None
    active: bool = True
    config: dict = Field(default_factory=dict)
    created_at: str = ""
    updated_at: str = ""


class RuleTemplateListResponse(BaseModel):
    templates: list[RuleTemplateOut] = Field(default_factory=list)


class RuleTemplateResponse(BaseModel):
    template: RuleTemplateOut


class RuleTemplateCreateRequest(BaseModel):
    """04 §5 #21；`group_code` 缺省用当前群。"""

    group_code: str = ""
    rule_family_code: str = Field(min_length=1, max_length=32)
    template_name: str = Field(default="", max_length=64)
    description: str = Field(default="", max_length=400)
    config: dict = Field(default_factory=dict)


class RuleTemplateUpdateRequest(BaseModel):
    """04 §5 #23（PATCH 语义：只处理显式给出的字段）。

    `rule_family_code` 不接受修改，仅用于识别越权改族（`TEMPLATE_FAMILY_MISMATCH`）。
    """

    template_name: str | None = Field(default=None, max_length=64)
    description: str | None = Field(default=None, max_length=400)
    config: dict | None = None
    active_flag: bool | None = None
    rule_family_code: str | None = Field(default=None, max_length=32)


class RuleTemplateCopyRequest(BaseModel):
    """04 §5 #25：复制为群模板。"""

    group_code: str = ""
    template_name: str | None = Field(default=None, max_length=64)


class RuleSnapshotPreviewRequest(BaseModel):
    """快照预览：只允许覆盖 `scope="room"` 的参数（副数、出牌限时）。"""

    turn_timeout: dict | None = None
    decks: int | None = None


class RuleSnapshotOut(BaseModel):
    """03 §6.1 的冻结快照：五个键名保持 camelCase。"""

    snapshotVersion: int = 1
    ruleFamilyCode: str
    templateID: int
    templateName: str = ""
    params: dict = Field(default_factory=dict)
    frozenAt: str = ""


class RuleSnapshotResponse(BaseModel):
    rule_snapshot: RuleSnapshotOut
