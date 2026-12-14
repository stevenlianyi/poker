"""战绩、统计、排行与回放的协议模型（04 §7）。

字段一律 snake_case；`rule_snapshot` 是唯一例外——五个键
`snapshotVersion`/`ruleFamilyCode`/`templateID`/`params`/`frozenAt` 原样透传
（03 §6.1、04 §1 注），因此用 `dict` 接收，不逐字段建模。

数值列不做范围校验：`limit` 收敛（默认 30、上限 100）与 `scope` 取值都在
`processor/historyService.py` 判定，保证返回 04 §10.1 的冻结错误码而不是 422。
"""

from pydantic import BaseModel, Field

__all__ = [
    "GameDetailResponse",
    "GameListResponse",
    "GameRoundOut",
    "HistoryGameOut",
    "ReplayEventOut",
    "ReplayResponse",
    "RankingResponse",
    "RankingRow",
    "ReplayCursorOut",
    "RoundCursor",
    "StatsResponse",
]


class HistoryGameOut(BaseModel):
    """04 §7 的 game 形状（列表项与详情共用）。"""

    rec_id: int = 0
    room_code: str = ""
    group_code: str = ""
    group_name: str = ""
    rule_family_code: str = ""
    rule_family_name: str = ""
    game_status: str = ""
    started_at: str = ""
    ended_at: str = ""
    round_count: int = 0
    player_count: int = 0
    # `scope=group` 里标出「我参与过」，前端据此决定详情是否可点（详情仅参与者可看）
    is_mine: bool = False
    is_guest: bool = False
    my_seat: int = 0
    my_rank: int = 0
    my_team_no: int = 0
    my_total_score: int = 0
    my_win_count: int = 0
    won: bool = False


class GameListResponse(BaseModel):
    games: list[HistoryGameOut] = Field(default_factory=list)
    scope: str = "mine"


class GameRoundOut(BaseModel):
    """逐局得分 + 回放游标（事件日志不在这里返回，按需取 #35）。"""

    round_no: int = 0
    dealer_seat: int = 0
    level_no: int = 0
    trump_suit: str | None = None
    winner_team_no: int = 0
    winner_seat: int = 0
    score_unit: str = ""
    score_delta: list[int] = Field(default_factory=lambda: [0, 0, 0, 0])
    detail: dict = Field(default_factory=dict)
    summary: str = ""
    finished_at: str = ""
    replay_available: bool = False
    event_count: int = 0
    seq_from: int = 0
    seq_to: int = 0


class RoundCursor(BaseModel):
    """事件日志游标：前端按 `round_no` 拉 #35，`seq_from` 只作展示与续读起点。"""

    round_no: int = 0
    replay_available: bool = False
    event_count: int = 0
    seq_from: int = 0
    seq_to: int = 0


class ReplayCursorOut(BaseModel):
    available: bool = False
    rounds_available: int = 0
    rounds: list[RoundCursor] = Field(default_factory=list)


class GameDetailResponse(BaseModel):
    game: HistoryGameOut
    rule_snapshot: dict = Field(default_factory=dict)
    snapshot_summary: dict = Field(default_factory=dict)
    players: list[dict] = Field(default_factory=list)
    rounds: list[GameRoundOut] = Field(default_factory=list)
    replay: ReplayCursorOut = Field(default_factory=ReplayCursorOut)


class ReplayEventOut(BaseModel):
    """04 §7 的事件形状：`{seq, seat, action, cards, declaredWild, ts}`。"""

    seq: int = 0
    seat: int | None = None
    action: str = ""
    cards: list[str] = Field(default_factory=list)
    declaredWild: list = Field(default_factory=list)
    ts: int = 0


class ReplayResponse(BaseModel):
    round_no: int = 0
    replay_available: bool = False
    snapshot_version: int = 0
    from_seq: int = 0
    events: list[ReplayEventOut] = Field(default_factory=list)


class StatsResponse(BaseModel):
    """04 §7 #36：只统计本人；`group_games` 供大厅统计条。"""

    my_games: int = 0
    my_wins: int = 0
    win_rate: float = 0.0
    recent_win: str = ""
    group_games: int = 0
    families: list[dict] = Field(default_factory=list)


class RankingRow(BaseModel):
    rank: int = 0
    login_id: str = ""
    display_name: str = ""
    games: int = 0
    wins: int = 0
    win_rate: float = 0.0
    total_score: int = 0
    win_count: int = 0
    is_me: bool = False


class RankingResponse(BaseModel):
    group_code: str = ""
    group_name: str = ""
    rule_family_code: str = ""
    rule_family_name: str = ""
    # `points`（拱猪累计分降序，分高者优）/ `winrate`（升级、掼蛋胜率→总级数降序）
    sort_mode: str = "winrate"
    ranking: list[RankingRow] = Field(default_factory=list)
