"""战绩、统计、排行与回放路由（04 §7，5 个端点）。

分层纪律（01 §2）：本文件只做「解析参数 → 调 historyService → 套响应模型」。
权限（参与者本人 / 群成员 / 客队）、分页收敛、快照摘要与回放可用性判定都在
`processor/historyService.py`；本文件不出现 SQL、不判断场次归属。

与 04 的差异：`GET /api/history/games` 增加 `is_mine` 字段——`scope=group` 时前端
只能对「我参与过」的场次点开详情（详情仅参与者可看，见 S12 验收清单）。
"""

from fastapi import APIRouter, Depends

from config.basicSettings import DEFAULT_HISTORY_LIMIT
from main.deps import CurrentUser, current_user
from processor import historyService
from schemas.history import (
    GameDetailResponse,
    GameListResponse,
    RankingResponse,
    ReplayResponse,
    StatsResponse,
)

router = APIRouter(prefix="/history", tags=["history"])


@router.get("/games", response_model=GameListResponse, summary="我的场次 / 本群场次")
def list_games(
    group_code: str = "",
    limit: int = DEFAULT_HISTORY_LIMIT,
    before_id: int = 0,
    scope: str = historyService.SCOPE_MINE,
    user: CurrentUser = Depends(current_user),
) -> dict:
    """`scope=mine`（默认）跨群返回本人参与的场次；`scope=group` 仅本群成员。"""
    return historyService.listGames(
        user.login_id,
        scope=scope,
        groupCode=group_code,
        beforeID=before_id,
        limit=limit,
    )


@router.get("/games/{game_id}", response_model=GameDetailResponse, summary="场次详情")
def get_game(game_id: int, user: CurrentUser = Depends(current_user)) -> dict:
    """仅参与者本人可读；非参与者 403 `HISTORY_FORBIDDEN`。"""
    return historyService.getGameDetail(game_id, user.login_id)


@router.get(
    "/games/{game_id}/rounds/{round_no}/events",
    response_model=ReplayResponse,
    summary="单局事件回放",
)
def get_replay(
    game_id: int,
    round_no: int,
    from_seq: int = 0,
    user: CurrentUser = Depends(current_user),
) -> dict:
    """按 `seq` 升序返回事件；`replay_available=false` 时 `events=[]`（04 §7）。"""
    return historyService.getReplay(game_id, round_no, user.login_id, fromSeq=from_seq)


@router.get("/stats", response_model=StatsResponse, summary="个人统计")
def get_stats(
    group_code: str = "",
    user: CurrentUser = Depends(current_user),
) -> dict:
    """只统计本人；`group_games` 需要是本群成员（客队拿不到群场次数）。"""
    return historyService.getMyStats(user.login_id, group_code)


@router.get("/ranking", response_model=RankingResponse, summary="群排行")
def get_ranking(
    group_code: str = "",
    limit: int = DEFAULT_HISTORY_LIMIT,
    user: CurrentUser = Depends(current_user),
) -> dict:
    """客队 / 非成员 403 `HISTORY_FORBIDDEN`；排序口径由历史服务按族固定。"""
    return historyService.getGroupRanking(user.login_id, group_code, limit=limit)
