"""房间与聊天的协议模型（04 §6）。

字段一律 snake_case，DB 的 camelCase 列由 `processor/roomService.py` 映射。
`rule_snapshot` 是唯一例外：五个键 `snapshotVersion`/`ruleFamilyCode`/`templateID`/
`params`/`frozenAt` 原样透传（03 §6.1、04 §1 注），因此这里用 `dict` 接收，不逐字段建模。

`template_id` 用 int（缺省 0）而不是必填校验：模板不存在要回 `TEMPLATE_NOT_FOUND`，
不能变成 FastAPI 的 422 `BAD_REQUEST`（04 §10.1）。
"""

from pydantic import BaseModel, Field

__all__ = [
    "CloseRoomRequest",
    "CreateRoomRequest",
    "RoomDetailResponse",
    "RoomJoinOut",
    "RoomJoinResponse",
    "RoomListResponse",
    "RoomMessageCreateRequest",
    "RoomMessageListResponse",
    "RoomMessageOut",
    "RoomMessageResponse",
    "RoomOut",
    "RoomResponse",
]


class RoomOut(BaseModel):
    """04 §6 的 room 形状（`seated_count` / `spectator_count` 取内存实时值）。"""

    rec_id: int
    room_code: str
    room_name: str
    group_code: str = ""
    group_name: str = ""
    host_login_id: str = ""
    host_name: str = ""
    rule_family_code: str = ""
    rule_family_name: str = ""
    template_id: int | None = None
    template_name: str = ""
    rule_snapshot: dict = Field(default_factory=dict)
    guest_allow: bool = True
    spectate_allow: bool = True
    room_status: str = "OPEN"
    seated_count: int = 0
    spectator_count: int = 0
    created_at: str = ""
    closed_at: str | None = None


class RoomJoinOut(BaseModel):
    """`GET /api/rooms/code/{room_code}` 的 join 段（04 §6）。"""

    can_join: bool = False
    can_spectate: bool = False
    is_member: bool = False
    need_guest_allow: bool = False
    message: str = ""
    # 客队禁入时给出错误码，前端据此显示 04 §10.1 的冻结文案
    deny_code: str | None = None
    seated_count: int = 0
    spectator_count: int = 0
    spectate_limit_per_seat: int = 10
    seat_viewer_counts: list[int] = Field(default_factory=lambda: [0, 0, 0, 0])


class RoomListResponse(BaseModel):
    rooms: list[RoomOut] = Field(default_factory=list)


class RoomResponse(BaseModel):
    room: RoomOut


class RoomJoinResponse(BaseModel):
    room: RoomOut
    join: RoomJoinOut


class RoomDetailResponse(BaseModel):
    """04 §6 #29：`current_game` 无进行中场次时为 null。"""

    room: RoomOut
    current_game: dict | None = None


class CreateRoomRequest(BaseModel):
    """04 §6 #27：选模板并可覆盖 room-scope 参数，不得提交完整 config / rule_snapshot。"""

    group_code: str = ""
    room_name: str = ""
    template_id: int = 0
    guest_allow: bool | None = None
    spectate_allow: bool | None = None
    decks: int | None = None


class CloseRoomRequest(BaseModel):
    """收桌原因只进审计，不参与判定（04 §6）。"""

    reason: str = Field(default="", max_length=200)


class RoomMessageOut(BaseModel):
    """04 §9.4 的 chat.message 结构（REST 与 WS 共用）。"""

    id: int
    room_id: int
    login_id: str | None = None
    user_name: str = ""
    kind: str = "chat"
    content: str = ""
    created_at: str = ""


class RoomMessageListResponse(BaseModel):
    messages: list[RoomMessageOut] = Field(default_factory=list)


class RoomMessageCreateRequest(BaseModel):
    """内容长度由 processor 判定（超长要回 CHAT_TOO_LONG，不是 422）。"""

    content: str = ""


class RoomMessageResponse(BaseModel):
    message: RoomMessageOut
