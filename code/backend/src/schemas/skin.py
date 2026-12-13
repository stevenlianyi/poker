"""皮肤协议模型（04 §8 #38–#39）。

字段一律 snake_case：`skin_code`、`card_aspect`、`assets{card_key: url}`。
`assets` 恒 56 条（05 §5.1），一期只有内置 `cc0-classic`（05 §5.5）。
"""

from pydantic import BaseModel, Field

__all__ = [
    "SkinManifestOut",
    "SkinListResponse",
    "SkinOut",
]


class SkinOut(BaseModel):
    """皮肤摘要 + 资源映射；`builtin=true` 表示随代码发布的内置牌组。"""

    skin_code: str
    skin_name: str
    group_id: int = 0
    builtin: bool = False
    card_aspect: float = 0.7143
    is_default: bool = False
    asset_count: int = 0
    preview_url: str = ""
    assets: dict[str, str] = Field(default_factory=dict)


class SkinListResponse(BaseModel):
    """04 §8 #38：本群可见皮肤清单；`fallback` 是整皮肤不可用时的兜底编码。"""

    skins: list[SkinOut] = Field(default_factory=list)
    fallback: str = "cc0-classic"


class SkinManifestOut(BaseModel):
    """04 §8 #39：单皮肤资源清单（带 ETag / 304）。"""

    skin_code: str
    card_aspect: float = 0.7143
    fallback: str = "cc0-classic"
    assets: dict[str, str] = Field(default_factory=dict)
