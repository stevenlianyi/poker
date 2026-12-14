"""战绩域服务：我的场次、场次详情、个人统计、群排行与事件日志回放（04 §7）。

职责边界（01 §2）：
  - 路由只解析参数、调本模块、套响应模型；
  - 本模块负责权限（参与者本人 / 群成员）、分页收敛、快照摘要与回放可用性判定；
  - 所有 SQL 都在 `common/mysqlCommon.py` 的手写 query_* 里（S12 区），
    聚合一律交给 SQL，**不在 Python 里逐场回查玩家**（04 §7「禁止 N+1」）。

口径（04 §7、05 §4.6）：
  - 「我的场次」按 `pk_game_player.loginID` 命中，**跨群**返回，客队场次也在这里，
    并用 `is_guest=true` 标注；这是群域查询必带 groupID 的显式例外；
  - 场次详情只对**参与者本人**开放：非参与者一律 403 `HISTORY_FORBIDDEN`
    （04 §7 #34 原文写「参与者本人或同群成员」，S12 任务书与验收清单收紧为仅参与者，
    差异记入交付说明的遗留问题）；
  - 群排行只统计本群、本群成员、非客队的 FINISHED 场次，客队与已退出成员都不进榜；
  - 回放只读：按 `seq` 升序返回事件日志，绝不重新计算随机，也不提供任何写入口；
  - 缺日志的老场次返回 `replay_available=false` + `events=[]`，不报错、不猜牌面。
"""

from __future__ import annotations

from common import miscCommon as misc
from common import mysqlCommon
from common.bizCommon import BizError
from common.loggingCommon import get_logger
from config.basicSettings import DEFAULT_HISTORY_LIMIT, MAX_PAGE_LIMIT
from game.families import registry
from processor import groupService
from processor.ruleService import SNAPSHOT_VERSION

logger = get_logger("poker.history")

# 场次列表的范围（04 §7 #33）
SCOPE_MINE = "mine"
SCOPE_GROUP = "group"

# 排行排序口径：拱猪按累计分降序（分高者优，07 §2.11），其余族按「场次胜率 → 总级数」降序
ORDER_POINTS = "points"
ORDER_WIN_RATE = "winrate"
POINTS_FAMILY_CODES = ("gongzhu",)

# 需要转成 403 的群域错误（客队访问群战绩/排行，04 §10.1）
_GROUP_FORBIDDEN_CODES = ("NOT_GROUP_MEMBER", "GROUP_NOT_FOUND")

__all__ = [
    "HistoryServiceError",
    "SCOPE_GROUP",
    "SCOPE_MINE",
    "getGameDetail",
    "getGroupRanking",
    "getMyStats",
    "getReplay",
    "listGames",
]


class HistoryServiceError(BizError):
    """战绩域业务异常（HTTP 状态 + 错误码 + 中文提示）。"""


# ---------------------------------------------------------------- 小工具


def _text(row: dict, key: str) -> str:
    value = (row or {}).get(key)
    return "" if value is None else str(value).strip()


def _int(row: dict, key: str) -> int:
    return mysqlCommon.toIntSafe((row or {}).get(key))


def _iso(ymdhms) -> str:
    value = str(ymdhms or "").strip()
    return misc.ymdhmsToIso(value) if value else ""


def _flag(value) -> bool:
    return str(value or "").strip() in ("1", "true", "True")


def _familyName(ruleFamilyCode: str) -> str:
    """玩法族展示名：优先 registry（引擎已接入），否则回回落编码本身。"""
    code = str(ruleFamilyCode or "").strip()
    plugin = registry.get(code) if code else None
    if plugin is not None:
        return plugin.display_name
    return code


def _jsonList(value) -> list:
    """JSON 列归一：`dataFormatConvert` 已把文本转对象，这里只挡 None/脏数据。"""
    if isinstance(value, list):
        return value
    return []


def _jsonDict(value) -> dict:
    if isinstance(value, dict):
        return value
    return {}


def _displayName(displayName, loginID) -> str:
    name = str(displayName or "").strip()
    return name or misc.maskLogin(loginID)


def _clampLimit(limit) -> int:
    """战绩列表默认 30、上限 100（02 §8）。"""
    value = mysqlCommon.toIntSafe(limit, DEFAULT_HISTORY_LIMIT)
    if value <= 0:
        value = DEFAULT_HISTORY_LIMIT
    return min(value, MAX_PAGE_LIMIT)


# ---------------------------------------------------------------- 权限


def _groupScope(loginID: str, groupCode: str) -> dict:
    """解析群上下文（必须为 ACTIVE 成员）；客队 / 非成员 → 403 HISTORY_FORBIDDEN。"""
    code = str(groupCode or "").strip() or groupService.defaultGroupCode(loginID)
    if not code:
        raise HistoryServiceError("BAD_REQUEST", "请先选择一个好友群")
    try:
        return groupService.resolveGroupContext(loginID, code)
    except BizError as error:
        if error.code in _GROUP_FORBIDDEN_CODES:
            raise HistoryServiceError("HISTORY_FORBIDDEN") from error
        raise


def _groupIDOfCode(groupCode: str) -> int:
    """按群编码取 groupID（不做成员校验）：`scope=mine` 里当过滤条件用。"""
    code = str(groupCode or "").strip()
    if not code:
        return 0
    row = mysqlCommon.query_pk_group_by_code(code)
    return _int(row, "recID")


def _gameOrError(gameID: int) -> dict:
    row = mysqlCommon.query_pk_game_by_id(gameID)
    if not row:
        raise HistoryServiceError("HISTORY_GAME_NOT_FOUND")
    return row


def _myPlayerRow(gameID: int, loginID: str) -> dict:
    """该场次里本人的座位行；不是参与者返回 {}。"""
    loginID = str(loginID or "").strip()
    if not loginID:
        return {}
    for row in mysqlCommon.query_pk_game_player_by_game(gameID):
        if _text(row, "loginID") == loginID:
            return row
    return {}


def _requireParticipant(gameID: int, loginID: str) -> dict:
    """场次详情/回放只对参与者本人开放（S12 验收：非参与者 403）。"""
    row = _myPlayerRow(gameID, loginID)
    if not row:
        raise HistoryServiceError("HISTORY_FORBIDDEN")
    return row


# ---------------------------------------------------------------- 出参


def _listItem(row: dict, loginID: str) -> dict:
    """场次列表项（04 §7 的 game 形状 + `is_mine` / 累计字段）。"""
    mine = _text(row, "myLoginID") or ""
    isMine = bool(mine) and mine == str(loginID or "").strip()
    hasMyRow = isMine or _text(row, "mySeatNo") != "" or _text(row, "myFinalRank") != ""
    myRank = _int(row, "myFinalRank")
    return {
        "rec_id": _int(row, "recID"),
        "room_code": _text(row, "roomCode"),
        "group_code": _text(row, "groupCode"),
        "group_name": _text(row, "groupName"),
        "rule_family_code": _text(row, "ruleFamilyCode"),
        "rule_family_name": _familyName(_text(row, "ruleFamilyCode")),
        "game_status": _text(row, "gameStatus"),
        "started_at": _iso(_text(row, "startedYMDHMS")),
        "ended_at": _iso(_text(row, "endedYMDHMS")),
        "round_count": _int(row, "roundCount"),
        "player_count": _int(row, "playerCount"),
        "is_mine": bool(hasMyRow),
        "is_guest": _flag(_text(row, "myGuestFlag")),
        "my_seat": _int(row, "mySeatNo"),
        "my_rank": myRank,
        "my_team_no": _int(row, "myTeamNo"),
        "my_total_score": _int(row, "myTotalScore"),
        "my_win_count": _int(row, "myWinCount"),
        "won": myRank == 1,
    }


def _snapshotOf(game: dict) -> tuple[dict, dict]:
    """`(原样快照, 快照摘要)`：快照五键保持 camelCase 原样透传（03 §6.1、04 §1 注）。"""
    snapshot = _jsonDict(game.get("ruleSnapshot"))
    params = _jsonDict(snapshot.get("params"))
    summary = {
        "snapshot_version": mysqlCommon.toIntSafe(snapshot.get("snapshotVersion")),
        "rule_family_code": str(snapshot.get("ruleFamilyCode") or _text(game, "ruleFamilyCode")),
        "template_id": mysqlCommon.toIntSafe(snapshot.get("templateID")),
        "template_name": str(snapshot.get("templateName") or ""),
        "frozen_at": _iso(snapshot.get("frozenAt")),
        "params": params,
        "seed_present": _int(game, "seed") > 0,
    }
    return snapshot, summary


def _replayAvailable(game: dict, events: list) -> bool:
    """回放可用性（01 §7.5）：快照 / 种子 / 事件日志 / 快照版本四项缺一不可。"""
    snapshot = _jsonDict(game.get("ruleSnapshot"))
    if not snapshot:
        return False
    version = mysqlCommon.toIntSafe(snapshot.get("snapshotVersion"))
    if version <= 0 or version > SNAPSHOT_VERSION:
        return False
    if _int(game, "seed") <= 0:
        return False
    return bool(events)


def _scoreUnit(ruleFamilyCode: str, detail: dict) -> str:
    """本局记分单位（`point` / `level`）：优先用明细里的，缺省回落到族能力的 `scoring.score_unit`。

    S8/S10 只把 `detail` 落到 `detailJson`，`score_unit` 是 `RoundSettlement` 的顶层字段，
    老场次因此可能缺这一项；能力声明是同一份冻结口径（03 §2.3），可安全兜底。
    """
    unit = str((detail or {}).get("score_unit") or "").strip()
    if unit:
        return unit
    plugin = registry.get(str(ruleFamilyCode or "").strip())
    if plugin is None:
        return ""
    scoring = (plugin.capability or {}).get("scoring") or {}
    return str(scoring.get("score_unit") or "")


def _roundOut(row: dict, replayOk: bool, seqs: list[int], ruleFamilyCode: str) -> dict:
    """逐局得分（04 §7：详情里按局展开）。"""
    detail = _jsonDict(row.get("detailJson"))
    return {
        "round_no": _int(row, "roundNo"),
        "dealer_seat": _int(row, "dealerSeat"),
        "level_no": _int(row, "levelNo"),
        "trump_suit": _text(row, "trumpSuit") or None,
        "winner_team_no": _int(row, "winnerTeamNo"),
        "winner_seat": _int(row, "winnerSeat"),
        "score_unit": _scoreUnit(ruleFamilyCode, detail),
        "score_delta": [mysqlCommon.toIntSafe(item) for item in _jsonList(row.get("scoreDeltaJson"))],
        "detail": detail,
        "summary": str(detail.get("summary") or ""),
        "finished_at": _iso(_text(row, "finishedYMDHMS")),
        "replay_available": bool(replayOk and seqs),
        "event_count": len(_jsonList(row.get("eventsJson"))),
        "seq_from": min(seqs) if seqs else 0,
        "seq_to": max(seqs) if seqs else 0,
    }


def _eventSeqs(row: dict) -> list[int]:
    seqs = []
    for item in _jsonList(row.get("eventsJson")):
        if isinstance(item, dict):
            seq = mysqlCommon.toIntSafe(item.get("seq"))
            if seq > 0:
                seqs.append(seq)
    return sorted(seqs)


# ---------------------------------------------------------------- 我的场次


def listGames(
    loginID: str,
    scope: str = SCOPE_MINE,
    groupCode: str = "",
    beforeID: int = 0,
    limit: int = DEFAULT_HISTORY_LIMIT,
) -> dict:
    """场次列表（04 §7 #33）。

    - `scope=mine`（默认）：跨群返回本人参与的场次（含客队场次），可带 `group_code` 收敛到一个群；
    - `scope=group`：本群场次，仅 ACTIVE 成员可用（客队 `HISTORY_FORBIDDEN`）。
    """
    loginID = str(loginID or "").strip()
    if not loginID:
        raise HistoryServiceError("UNAUTHORIZED")

    limit = _clampLimit(limit)
    beforeID = mysqlCommon.toIntSafe(beforeID)
    mode = str(scope or SCOPE_MINE).strip().lower()
    if mode not in (SCOPE_MINE, SCOPE_GROUP):
        raise HistoryServiceError("BAD_REQUEST", "scope 只支持 mine 或 group")

    if mode == SCOPE_GROUP:
        context = _groupScope(loginID, groupCode)
        rows = mysqlCommon.query_pk_group_game_list(
            context["group_id"], loginID, limitNum=limit, beforeID=beforeID
        )
        # `scope=group` 的行里 `myLoginID` 用 LEFT JOIN 的登录号补齐（未参与时为空）
        for row in rows:
            row["myLoginID"] = loginID if _text(row, "myFinalRank") != "" or _text(row, "mySeatNo") != "" else ""
        return {"games": [_listItem(row, loginID) for row in rows], "scope": mode}

    groupID = _groupIDOfCode(groupCode) if str(groupCode or "").strip() else 0
    rows = mysqlCommon.query_pk_game_list_by_login(
        loginID, limitNum=limit, beforeID=beforeID, groupID=groupID
    )
    for row in rows:
        row["myLoginID"] = loginID
    return {"games": [_listItem(row, loginID) for row in rows], "scope": mode}


# ---------------------------------------------------------------- 场次详情


def getGameDetail(gameID: int, loginID: str) -> dict:
    """场次详情（04 §7 #34）：快照摘要 + 参与者 + 逐局得分 + 回放游标。"""
    gameID = mysqlCommon.toIntSafe(gameID)
    if gameID <= 0:
        raise HistoryServiceError("HISTORY_GAME_NOT_FOUND")

    game = _gameOrError(gameID)
    myRow = _requireParticipant(gameID, loginID)

    snapshot, summary = _snapshotOf(game)
    room = mysqlCommon.query_pk_room_by_id(_int(game, "roomID"))
    group = mysqlCommon.query_pk_group_by_id(_int(game, "groupID"))
    rounds = mysqlCommon.query_pk_game_round_list(gameID)
    # 只要有一局带事件日志就算「本场可回放」；具体到某一局再由 _roundOut 收一道
    replayOk = _replayAvailable(game, [row for row in rounds if _jsonList(row.get("eventsJson"))])

    players = []
    for row in mysqlCommon.query_pk_game_player_by_game(gameID):
        seatLoginID = _text(row, "loginID")
        players.append(
            {
                "seat": _int(row, "seatNo"),
                "login_id": seatLoginID,
                "display_name": _displayName(row.get("displayName"), seatLoginID),
                "team_no": _int(row, "teamNo"),
                "is_guest": _flag(row.get("guestFlag")),
                "is_me": seatLoginID == str(loginID or "").strip(),
                "total_score": _int(row, "totalScore"),
                "win_count": _int(row, "winCount"),
                "final_rank": _int(row, "finalRank"),
            }
        )

    roundList = []
    cursors = []
    familyCode = _text(game, "ruleFamilyCode")
    for row in rounds:
        seqs = _eventSeqs(row)
        item = _roundOut(row, replayOk, seqs, familyCode)
        roundList.append(item)
        cursors.append(
            {
                "round_no": item["round_no"],
                "replay_available": item["replay_available"],
                "event_count": item["event_count"],
                "seq_from": item["seq_from"],
                "seq_to": item["seq_to"],
            }
        )

    gameItem = _listItem(
        {
            **game,
            "myLoginID": _text(myRow, "loginID"),
            "mySeatNo": myRow.get("seatNo"),
            "myTeamNo": myRow.get("teamNo"),
            "myGuestFlag": myRow.get("guestFlag"),
            "myTotalScore": myRow.get("totalScore"),
            "myWinCount": myRow.get("winCount"),
            "myFinalRank": myRow.get("finalRank"),
            "roundCount": len(roundList),
            "playerCount": len(players),
            "roomCode": _text(room, "roomCode"),
            "groupCode": _text(group, "groupCode"),
            "groupName": _text(group, "groupName"),
        },
        loginID,
    )

    return {
        "game": gameItem,
        "rule_snapshot": snapshot,
        "snapshot_summary": summary,
        "players": players,
        "rounds": roundList,
        "replay": {
            "available": replayOk,
            "rounds_available": sum(1 for item in roundList if item["replay_available"]),
            "rounds": cursors,
        },
    }


# ---------------------------------------------------------------- 个人统计


def getMyStats(loginID: str, groupCode: str = "") -> dict:
    """个人统计（04 §7 #36）：场次、胜场、各玩法分布；`group_games` 供大厅统计条。

    只统计本人、只统计 FINISHED；`group_code` 缺省或不是本群成员时 `group_games=0`
    （客队不泄露群场次数）。
    """
    loginID = str(loginID or "").strip()
    if not loginID:
        raise HistoryServiceError("UNAUTHORIZED")

    rows = mysqlCommon.query_pk_history_my_stats(loginID)
    families = []
    totalGames = 0
    totalWins = 0
    recentWin = ""
    for row in rows:
        code = _text(row, "ruleFamilyCode")
        games = _int(row, "games")
        wins = _int(row, "wins")
        totalGames += games
        totalWins += wins
        winAt = _text(row, "recentWinAt")
        recentWin = max(recentWin, winAt)
        families.append(
            {
                "rule_family_code": code,
                "rule_family_name": _familyName(code),
                "games": games,
                "wins": wins,
                "win_rate": round(wins / games, 4) if games else 0.0,
                "total_score": _int(row, "totalScore"),
                "win_count": _int(row, "winCount"),
            }
        )

    groupGames = 0
    code = str(groupCode or "").strip()
    if code:
        try:
            context = _groupScope(loginID, code)
        except HistoryServiceError:
            context = {}
        groupID = mysqlCommon.toIntSafe((context or {}).get("group_id"))
        if groupID > 0:
            groupGames = mysqlCommon.count_pk_group_finished_games(groupID)

    return {
        "my_games": totalGames,
        "my_wins": totalWins,
        "win_rate": round(totalWins / totalGames, 4) if totalGames else 0.0,
        "recent_win": _isoDate(recentWin),
        "group_games": groupGames,
        "families": families,
    }


def _isoDate(ymdhms: str) -> str:
    """`20261212210500` → `2026-12-12`（大厅「最近胜场」只展示到日）。"""
    value = str(ymdhms or "").strip()
    if len(value) < 8:
        return ""
    return f"{value[0:4]}-{value[4:6]}-{value[6:8]}"


# ---------------------------------------------------------------- 群排行


def getGroupRanking(loginID: str, groupCode: str = "", limit: int = DEFAULT_HISTORY_LIMIT) -> dict:
    """群排行（04 §7 #37）：本群 + 本群成员 + 非客队 + FINISHED，单条聚合 SQL。

    排序口径按玩法族固定（接口不暴露排序参数）：
      - 拱猪：累计分降序（分高者优，07 §2.11）；
      - 升级(双扣) / 掼蛋：场次胜率降序 → 总级数降序。
    族的选择：优先群默认玩法族（有场次时），否则取本群场次最多的族。
    """
    context = _groupScope(loginID, groupCode)
    groupID = mysqlCommon.toIntSafe(context.get("group_id"))
    familyRows = mysqlCommon.query_pk_group_family_stats(groupID)

    playedCodes = [_text(row, "ruleFamilyCode") for row in familyRows]
    defaultCode = str(context.get("default_rule_family_code") or "").strip()
    if defaultCode and defaultCode in playedCodes:
        familyCode = defaultCode
    elif playedCodes:
        familyCode = playedCodes[0]
    else:
        familyCode = defaultCode

    orderMode = ORDER_POINTS if familyCode in POINTS_FAMILY_CODES else ORDER_WIN_RATE
    rows = mysqlCommon.query_pk_group_ranking(
        groupID, familyCode, orderMode=orderMode, limitNum=_clampLimit(limit)
    )

    ranking = []
    for index, row in enumerate(rows):
        games = _int(row, "games")
        wins = _int(row, "wins")
        ranking.append(
            {
                "rank": index + 1,
                "login_id": _text(row, "loginID"),
                "display_name": _displayName(row.get("displayName"), _text(row, "loginID")),
                "games": games,
                "wins": wins,
                "win_rate": round(wins / games, 4) if games else 0.0,
                "total_score": _int(row, "totalScore"),
                "win_count": _int(row, "winCount"),
                "is_me": _text(row, "loginID") == str(loginID or "").strip(),
            }
        )

    return {
        "group_code": str(context.get("group_code") or ""),
        "group_name": str(context.get("group_name") or ""),
        "rule_family_code": familyCode,
        "rule_family_name": _familyName(familyCode),
        "sort_mode": orderMode,
        "ranking": ranking,
    }


# ---------------------------------------------------------------- 回放


def getReplay(gameID: int, roundNo: int, loginID: str, fromSeq: int = 0) -> dict:
    """单局事件回放（04 §7 #35）：按 `seq` 升序返回，可 `from_seq` 续读。

    回放只读：不重算随机、不写库、不返回任何动作入口。
    `replay_available=false` 时 `events=[]`（缺快照/种子/日志/版本不支持，01 §7.5）。
    """
    gameID = mysqlCommon.toIntSafe(gameID)
    roundNo = mysqlCommon.toIntSafe(roundNo)
    if gameID <= 0 or roundNo <= 0:
        raise HistoryServiceError("HISTORY_GAME_NOT_FOUND")

    game = _gameOrError(gameID)
    _requireParticipant(gameID, loginID)

    row = mysqlCommon.query_pk_game_round_by_no(gameID, roundNo)
    if not row:
        raise HistoryServiceError("HISTORY_GAME_NOT_FOUND", "该局不存在或尚未结算")

    rawEvents = [item for item in _jsonList(row.get("eventsJson")) if isinstance(item, dict)]
    available = _replayAvailable(game, rawEvents)
    snapshot = _jsonDict(game.get("ruleSnapshot"))
    fromSeq = max(0, mysqlCommon.toIntSafe(fromSeq))

    events = []
    if available:
        for item in sorted(rawEvents, key=lambda event: mysqlCommon.toIntSafe(event.get("seq"))):
            seq = mysqlCommon.toIntSafe(item.get("seq"))
            if seq <= fromSeq:
                continue
            seat = item.get("seat")
            events.append(
                {
                    "seq": seq,
                    "seat": mysqlCommon.toIntSafe(seat) if seat is not None else None,
                    "action": str(item.get("action") or ""),
                    "cards": [str(card) for card in _jsonList(item.get("cards"))],
                    "declaredWild": _jsonList(item.get("declaredWild")),
                    "ts": mysqlCommon.toIntSafe(item.get("ts")),
                }
            )

    return {
        "round_no": roundNo,
        "replay_available": available,
        "snapshot_version": mysqlCommon.toIntSafe(snapshot.get("snapshotVersion")),
        "from_seq": fromSeq,
        "events": events,
    }
