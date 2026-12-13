"""实时层落库（01 §7.4、§9）：聊天、房态、残留房清理。

原则：
  1. 房态只在内存，落库只负责「不可丢的事实」：聊天消息、房间状态、场次中断；
  2. 每个业务动作一个事务：收桌 = `pk_room` CLOSED + 未收口场次 ABORTED（01 §7.4）；
  3. 这些函数是**同步阻塞**的，只能在 `run_in_threadpool` 里调用（见 `realtime/room.py`），
     绝不在协程里直接触库；
  4. 落库失败不阻断对局（内存态优先），但收尾类写入（收桌）失败必须上抛
     `PersistError`，由调用方回 `CLOSE_FAILED`——不能出现「内存已关、库里还开」的幽灵房。
"""

from __future__ import annotations

from common import miscCommon as misc
from common import mysqlCommon
from common.bizCommon import BizError
from common.loggingCommon import get_logger
from processor import roomService

logger = get_logger("poker.persist")

__all__ = [
    "PersistError",
    "abort_room_games",
    "close_room",
    "close_stale_rooms",
    "finish_game",
    "load_messages",
    "mark_room_playing",
    "save_message",
    "save_player_totals",
    "save_round",
    "save_system_message",
    "start_game",
    "update_game_state",
]


class PersistError(BizError):
    """落库失败（收尾类写入失败时上抛，由 WS 回 `CLOSE_FAILED`）。"""


def _writeFailed(action: str) -> PersistError:
    return PersistError("DB_WRITE_FAILED", f"数据保存失败（{action}），请重试", 500)


# ---------------------------------------------------------------- 聊天


def save_message(roomID: int, groupID: int, loginID: str | None, kind: str, content: str) -> dict:
    """写一条聊天/系统播报，返回 04 §9.4 的 chat.message 结构。"""
    now = misc.getTime()
    recID = mysqlCommon.insert_pk_room_message(
        mysqlCommon.PK_ROOM_MESSAGE_TABLE,
        {
            "roomID": mysqlCommon.toIntSafe(roomID),
            "groupID": mysqlCommon.toIntSafe(groupID),
            "loginID": loginID or None,
            "messageKind": kind or "chat",
            "content": (content or "")[:500],
            "createdYMDHMS": now,
            "regID": loginID or "system",
            "regYMDHMS": now,
            "delFlag": "0",
        },
    )
    if recID <= 0:
        raise _writeFailed("聊天")
    return roomService.messageOut(
        {
            "recID": recID,
            "roomID": roomID,
            "loginID": loginID or "",
            "userName": "",
            "messageKind": kind or "chat",
            "content": content,
            "createdYMDHMS": now,
        }
    )


def save_system_message(roomID: int, groupID: int, content: str) -> dict:
    """系统播报：`loginID=NULL`、`messageKind='system'`（02 §3.11）。"""
    return save_message(roomID, groupID, None, "system", content)


def load_messages(roomID: int, limit: int = 50) -> list[dict]:
    """最近聊天（按时间正序）；查询必带 LIMIT。"""
    rows = mysqlCommon.query_pk_room_message_list(roomID, limitNum=limit)
    rows.reverse()
    return [roomService.messageOut(row) for row in rows]


# ---------------------------------------------------------------- 房态


def mark_room_playing(roomID: int, ruleSnapshot: dict | None = None, operatorLoginID: str = "") -> int:
    """开局落 `pk_room.roomStatus='PLAYING'`（01 §7.4 开局事务的房态侧）。

    引擎接入后由 `RoomActor._begin_game` 调用；S6 里 `game.start` 恒返回
    `RULE_ENGINE_NOT_READY`，因此这条路径暂时不会触发。
    """
    affected = mysqlCommon.update_pk_room_status(
        roomID, roomService.ROOM_PLAYING, operatorLoginID=operatorLoginID
    )
    if affected < 0:
        raise _writeFailed("开局房态")
    return affected


def close_room(roomID: int, operatorLoginID: str = "") -> int:
    """收桌落 `pk_room.roomStatus='CLOSED'` + `closedYMDHMS`（幂等）。"""
    if not mysqlCommon.toIntSafe(roomID):
        raise PersistError("ROOM_NOT_FOUND", "房间不存在", 404)
    affected = mysqlCommon.update_pk_room_status(
        roomID,
        roomService.ROOM_CLOSED,
        closedYMDHMS=misc.getTime(),
        operatorLoginID=operatorLoginID or "system",
    )
    if affected < 0:
        raise _writeFailed("收桌")
    logger.info("收桌落库 room=%s by=%s", roomID, operatorLoginID or "system")
    return affected


def abort_room_games(roomID: int) -> int:
    """把房间内未收口的场次置 `ABORTED`（不产生结算行，03 §5.4 / 01 §9.2）。"""
    now = misc.getTime()
    aborted = 0
    for row in mysqlCommon.query_pk_game_playing_by_room(roomID):
        gameID = mysqlCommon.toIntSafe(row.get("recID"))
        if mysqlCommon.update_pk_game_status(gameID, roomService.GAME_ABORTED, now) < 0:
            raise _writeFailed("场次中断")
        aborted += 1
    return aborted


# ---------------------------------------------------------------- 场次（S8 引擎接入）


def start_game(
    roomID: int,
    groupID: int,
    ruleFamilyCode: str,
    ruleSnapshot: dict,
    seed: int,
    teamStateJson: dict | None = None,
    operatorLoginID: str = "",
) -> int:
    """开局落 `pk_game`：冻结快照 + 洗牌种子（03 §5.3、07 §0.3）。"""
    now = misc.getTime()
    recID = mysqlCommon.insert_pk_game(
        mysqlCommon.PK_GAME_TABLE,
        {
            "groupID": mysqlCommon.toIntSafe(groupID),
            "roomID": mysqlCommon.toIntSafe(roomID),
            "ruleFamilyCode": str(ruleFamilyCode or ""),
            "ruleSnapshot": ruleSnapshot or {},
            "seed": mysqlCommon.toIntSafe(seed),
            "teamStateJson": teamStateJson or {},
            "gameStatus": roomService.GAME_PLAYING,
            "startedYMDHMS": now,
            "regID": operatorLoginID or "system",
            "regYMDHMS": now,
            "delFlag": "0",
        },
    )
    if recID <= 0:
        raise _writeFailed("开局")
    logger.info("开局落库 room=%s game=%s seed=%s", roomID, recID, seed)
    return recID


def update_game_state(gameID: int, teamStateJson: dict) -> int:
    """覆盖写跨局状态（拱猪的累计分），供历史页与断线恢复读取。"""
    affected = mysqlCommon.update_pk_game_team_state(gameID, teamStateJson)
    if affected < 0:
        raise _writeFailed("场次状态")
    return affected


def save_round(
    gameID: int,
    groupID: int,
    settlement: dict,
    events: list[dict],
    operatorLoginID: str = "",
) -> int:
    """一局结算落 `pk_game_round`（含不可变事件日志 `eventsJson`）。

    `settlement` 是 03 §5.3 的 `RoundSettlement`：`score_delta → scoreDeltaJson`、
    `detail → detailJson`、`winner_team_no/winner_seat` 原样落列。
    `levelNo` / `trumpSuit` 取自 `detail`（升级(双扣) 的级牌与主花色，无主局 `trumpSuit`
    为 null，02 §3 冻结列名；其余玩法没有这两个概念，落 0 / null）。
    """
    roundNo = mysqlCommon.toIntSafe((settlement or {}).get("round_no"))
    if mysqlCommon.toIntSafe(gameID) <= 0 or roundNo <= 0:
        raise _writeFailed("局结算")
    now = misc.getTime()
    detail = dict((settlement or {}).get("detail") or {})
    trumpSuit = detail.get("trump_suit")
    recID = mysqlCommon.insert_pk_game_round(
        mysqlCommon.PK_GAME_ROUND_TABLE,
        {
            "roundKey": f"{mysqlCommon.toIntSafe(gameID)}_{roundNo}",
            "gameID": mysqlCommon.toIntSafe(gameID),
            "groupID": mysqlCommon.toIntSafe(groupID),
            "roundNo": roundNo,
            "dealerSeat": mysqlCommon.toIntSafe(detail.get("dealer_seat")),
            "levelNo": mysqlCommon.toIntSafe(detail.get("level_no")),
            "trumpSuit": str(trumpSuit) if trumpSuit else None,
            "winnerTeamNo": mysqlCommon.toIntSafe((settlement or {}).get("winner_team_no")),
            "winnerSeat": mysqlCommon.toIntSafe((settlement or {}).get("winner_seat")),
            "scoreDeltaJson": (settlement or {}).get("score_delta") or [],
            "detailJson": detail,
            "eventsJson": list(events or []),
            "finishedYMDHMS": now,
            "regID": operatorLoginID or "system",
            "regYMDHMS": now,
            "delFlag": "0",
        },
    )
    if recID <= 0:
        raise _writeFailed("局结算")
    logger.info(
        "局结算落库 game=%s round=%s events=%s", gameID, roundNo, len(events or [])
    )
    return recID


def save_player_totals(
    gameID: int,
    groupID: int,
    players: list[dict],
    operatorLoginID: str = "",
) -> int:
    """按座位覆盖写 `pk_game_player`（座位幂等键 `gameSeatKey`）。

    `players` 每项：`{seat, login_id, display_name, team_no, guest_flag, total_score,
    win_count, final_rank}`；已存在则覆盖累计分，不存在则插入。
    """
    gameID = mysqlCommon.toIntSafe(gameID)
    if gameID <= 0:
        raise _writeFailed("座位累计")
    now = misc.getTime()
    existing = {
        mysqlCommon.toIntSafe(row.get("seatNo")): row
        for row in mysqlCommon.query_pk_game_player_by_game(gameID)
    }
    written = 0
    for item in players or []:
        seat = mysqlCommon.toIntSafe(item.get("seat"))
        payload = {
            "totalScore": mysqlCommon.toIntSafe(item.get("total_score")),
            "winCount": mysqlCommon.toIntSafe(item.get("win_count")),
            "finalRank": mysqlCommon.toIntSafe(item.get("final_rank")),
            "modifyID": operatorLoginID or "system",
            "modifyYMDHMS": now,
        }
        row = existing.get(seat)
        if row:
            recID = mysqlCommon.toIntSafe(row.get("recID"))
            if mysqlCommon.update_pk_game_player_score(recID, payload) < 0:
                raise _writeFailed("座位累计")
        else:
            payload.update(
                {
                    "gameSeatKey": f"{gameID}_{seat}",
                    "gameID": gameID,
                    "groupID": mysqlCommon.toIntSafe(groupID),
                    "seatNo": seat,
                    "loginID": str(item.get("login_id") or ""),
                    "displayName": str(item.get("display_name") or "")[:40],
                    "teamNo": mysqlCommon.toIntSafe(item.get("team_no")),
                    "guestFlag": "1" if item.get("guest_flag") else "0",
                    "regID": operatorLoginID or "system",
                    "regYMDHMS": now,
                    "delFlag": "0",
                }
            )
            if mysqlCommon.insert_pk_game_player(mysqlCommon.PK_GAME_PLAYER_TABLE, payload) <= 0:
                raise _writeFailed("座位累计")
        written += 1
    return written


def finish_game(gameID: int, operatorLoginID: str = "") -> int:
    """本场正常收口：`gameStatus='FINISHED'`（区别于收桌中断的 `ABORTED`）。"""
    affected = mysqlCommon.update_pk_game_status(
        mysqlCommon.toIntSafe(gameID), roomService.GAME_FINISHED, misc.getTime()
    )
    if affected < 0:
        raise _writeFailed("场次收口")
    logger.info("场次收口 game=%s by=%s", gameID, operatorLoginID or "system")
    return affected


# ---------------------------------------------------------------- 启动清理


def close_stale_rooms() -> dict:
    """进程启动清理（S6 验收：重启后不得留「能进不能玩」的幽灵房）。

    内存房态（座位、连接、局内手牌）随进程消失，`pk_room` 里残留的 `OPEN`/`PLAYING`
    房既没有座位也没有对局，继续对外可见就是幽灵房，因此统一：

      1. 未收口的场次 → `gameStatus='ABORTED'`（02 §3.8，不补算、不判负）；
      2. 房间 → `roomStatus='CLOSED'` + `closedYMDHMS=进程启动时刻`。

    > 与 01 §9.2 的差异：那里写的是「房间回 OPEN 并通知客户端重建房间」。S6 的座位
    > 只在内存，重启后没有任何座位可恢复，回 OPEN 的房等于「能进不能玩」；按 S6
    > 任务书与验收口径取 CLOSED。差异记录在 S6 交付说明的遗留问题里。

    本函数是系统级维护，是「群域查询必须带 groupID」的两处例外之一（另一处是按码取房）：
    它必须跨群把所有残留房清干净，否则幽灵房会一直留在大厅里。
    """
    result = {"rooms": 0, "games": 0, "failed": 0}
    try:
        rows = mysqlCommon.query_pk_room_active_all(limitNum=5000)
    except Exception as error:  # noqa: BLE001 启动期数据库不可用不能拖住进程
        logger.warning("启动清理跳过（房间读取失败）：%s", error)
        return result

    now = misc.getTime()
    for row in rows:
        roomID = mysqlCommon.toIntSafe(row.get("recID"))
        code = str(row.get("roomCode") or "")
        try:
            with mysqlCommon.transaction():
                for gameRow in mysqlCommon.query_pk_game_playing_by_room(roomID):
                    gameID = mysqlCommon.toIntSafe(gameRow.get("recID"))
                    if mysqlCommon.update_pk_game_status(gameID, roomService.GAME_ABORTED, now) < 0:
                        raise _writeFailed("场次中断")
                    result["games"] += 1
                if mysqlCommon.update_pk_room_status(
                    roomID,
                    roomService.ROOM_CLOSED,
                    closedYMDHMS=now,
                    operatorLoginID="system",
                ) < 0:
                    raise _writeFailed("残留房关闭")
            result["rooms"] += 1
            logger.warning(
                "启动清理：残留房已关闭 room=%s code=%s（原状态 %s）",
                roomID,
                code,
                str(row.get("roomStatus") or ""),
            )
        except Exception as error:  # noqa: BLE001 单房失败不阻断其余房间
            result["failed"] += 1
            logger.error("启动清理失败 room=%s code=%s：%s", roomID, code, error)

    if result["rooms"] or result["games"] or result["failed"]:
        logger.warning(
            "启动清理完成：关闭房间 %s 个，场次中断 %s 个，失败 %s 个",
            result["rooms"],
            result["games"],
            result["failed"],
        )
    return result
