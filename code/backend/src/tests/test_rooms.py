"""S6 房间与实时骨架用例（04 §6、§9；01 §9、§10）。

覆盖验收清单里可在无 MySQL / 无账号服务环境验证的部分：

  - 群大厅只列本群房、跨群 403；`GET /api/rooms/code/{code}` 与 WS 握手不要求群成员；
  - 邀请码 6 位格式校验、创建即落 `pk_room` + 审计、同群重复开桌 `ROOM_PLAYING`；
  - 4 座满后第 5 人自动观战、观战只能跟 1 个目标、每座第 11 人 `SPECTATE_TARGET_FULL`；
  - `seat.take` 占座冲突 `SEAT_TAKEN`、越界 `SEAT_INVALID`；
  - 全部 ready 后 `game.start` → `RULE_ENGINE_NOT_READY`，房间仍 waiting、不落 `pk_game`；
  - `game.action` 无引擎 → `NO_ENGINE`；聊天超长/限流/落库；
  - 收桌：房主、群主/管理员（不要求入座）均可，重复收桌幂等；
  - 断线重连 `last_seq`：缓冲命中给 `state.delta`，过旧给整包快照；
  - 默认关闭限时时 `deadline=null` 且不建定时器；
  - 进程重启后残留房被关闭、未收口场次 ABORTED（无幽灵房）。

`mysqlCommon` 用内存假表（函数名/签名与手写查询区一致），账号服务不参与本域。
"""

from __future__ import annotations

import asyncio
import copy
import re
from contextlib import ExitStack, contextmanager

import pytest

from common import mysqlCommon
from common.securityCommon import create_access_token
from config.localSettings import settings
from processor import roomService
from realtime import persist
from realtime.manager import room_manager
from realtime.room import RoomActor
from realtime.snapshot import buildSnapshot
from tools import seedPresets

ALICE = "13800000001"
BOB = "13800000002"
CAROL = "13800000003"
DAVE = "13800000004"
EVE = "13800000005"
FRANK = "13800000006"
SPECTATORS = [f"1390000{index:04d}" for index in range(1, 14)]

NICKNAMES = {
    ALICE: "老 Alice",
    BOB: "老 Bob",
    CAROL: "老 Carol",
    DAVE: "老 Dave",
    EVE: "老 Eve",
    FRANK: "老 Frank",
}

CODE_PATTERN = re.compile(r"^[1-9][0-9]{5}$")


# ================================================================ 假表


class FakeRoomStore:
    """内存版房间域表：方法名/签名与 `common/mysqlCommon.py` 手写区一致。"""

    def __init__(self) -> None:
        self.rooms: dict[int, dict] = {}
        self.messages: dict[int, dict] = {}
        self.games: dict[int, dict] = {}
        self.audits: list[dict] = []
        self.templates: dict[int, dict] = {}
        self.groups: dict[int, dict] = {}
        self.members: dict[int, dict] = {}
        self.prefs: dict[str, dict] = {}
        self.users: dict[str, dict] = {}
        self._roomSeq = 0
        self._messageSeq = 0
        self._gameSeq = 0
        self._templateSeq = 0
        self._groupSeq = 0
        self._memberSeq = 0

    # ---------- 事务 ----------

    @contextmanager
    def transaction(self):
        snapshot = copy.deepcopy(
            {
                "rooms": self.rooms,
                "messages": self.messages,
                "games": self.games,
                "audits": self.audits,
            }
        )
        try:
            yield self
        except Exception:
            self.rooms = snapshot["rooms"]
            self.messages = snapshot["messages"]
            self.games = snapshot["games"]
            self.audits = snapshot["audits"]
            raise

    # ---------- 种子 ----------

    def addUser(self, loginID: str) -> None:
        self.users[loginID] = {
            "loginID": loginID,
            "nickName": NICKNAMES.get(loginID, loginID),
            "avatarID": "",
            "roleName": "customer",
            "activeFlag": "1",
            "delFlag": "0",
        }

    def addGroup(self, code: str, name: str, owner: str, members: list[tuple[str, str]]) -> int:
        self._groupSeq += 1
        groupID = self._groupSeq
        self.groups[groupID] = {
            "recID": str(groupID),
            "groupCode": code,
            "groupName": name,
            "ownerLoginID": owner,
            "defaultRuleFamilyCode": "",
            "defaultSkinCode": "",
            "groupStatus": "ENABLED",
            "sortOrder": "0",
            "delFlag": "0",
        }
        for loginID, role in members:
            self._memberSeq += 1
            self.members[self._memberSeq] = {
                "recID": str(self._memberSeq),
                "groupID": str(groupID),
                "loginID": loginID,
                "memberRole": role,
                "memberStatus": "ACTIVE",
                "joinedYMDHMS": "20261201090000",
                "delFlag": "0",
            }
        return groupID

    def addPref(self, loginID: str, lastGroupID: int) -> None:
        self.prefs[loginID] = {
            "recID": str(len(self.prefs) + 1),
            "loginID": loginID,
            "lastGroupID": str(lastGroupID),
            "delFlag": "0",
        }

    def groupID(self, code: str) -> int:
        for groupID, row in self.groups.items():
            if row["groupCode"] == code:
                return groupID
        raise AssertionError(f"群不存在: {code}")

    def seedPresetTemplates(self) -> None:
        for row in seedPresets.RULE_TEMPLATE_ROWS:
            self._templateSeq += 1
            self.templates[self._templateSeq] = {
                "recID": str(self._templateSeq),
                "templateCode": row["templateCode"],
                "groupID": "0",
                "ruleFamilyCode": row["ruleFamilyCode"],
                "templateName": row["templateName"],
                "description": row["description"],
                "configJson": copy.deepcopy(row["configJson"]),
                "presetFlag": "1",
                "ownerLoginID": "",
                "activeFlag": "1",
                "sortOrder": str(row["sortOrder"]),
                "regYMDHMS": "20261201090000",
                "modifyYMDHMS": "",
                "delFlag": "0",
            }

    def presetID(self, templateCode: str = "shuangkou_standard") -> int:
        for recID, row in self.templates.items():
            if row["templateCode"] == templateCode:
                return recID
        raise AssertionError(f"预置模板不存在: {templateCode}")

    def addGroupTemplate(self, groupID: int, familyCode: str, name: str) -> int:
        self._templateSeq += 1
        recID = self._templateSeq
        self.templates[recID] = {
            "recID": str(recID),
            "templateCode": f"{familyCode}_g{groupID}_{recID}",
            "groupID": str(groupID),
            "ruleFamilyCode": familyCode,
            "templateName": name,
            "description": "",
            "configJson": {"decks": 2},
            "presetFlag": "0",
            "ownerLoginID": "",
            "activeFlag": "1",
            "sortOrder": "100",
            "regYMDHMS": "20261201090000",
            "modifyYMDHMS": "",
            "delFlag": "0",
        }
        return recID

    def addRoom(
        self,
        groupID: int,
        host: str,
        code: str = "",
        status: str = "OPEN",
        familyCode: str = "shuangkou",
        snapshot: dict | None = None,
    ) -> int:
        self._roomSeq += 1
        recID = self._roomSeq
        self.rooms[recID] = {
            "recID": str(recID),
            "roomCode": code or f"{400000 + recID}",
            "groupID": str(groupID),
            "roomName": f"房间{recID}",
            "hostLoginID": host,
            "templateID": str(self.presetID()),
            "ruleFamilyCode": familyCode,
            "ruleSnapshot": copy.deepcopy(snapshot or {"params": {}}),
            "guestAllowFlag": "1",
            "spectateAllowFlag": "1",
            "roomStatus": status,
            "createdYMDHMS": "20261212120000",
            "closedYMDHMS": "",
            "delFlag": "0",
        }
        return recID

    def addGame(self, roomID: int, groupID: int, status: str = "PLAYING") -> int:
        self._gameSeq += 1
        recID = self._gameSeq
        self.games[recID] = {
            "recID": str(recID),
            "groupID": str(groupID),
            "roomID": str(roomID),
            "ruleFamilyCode": "shuangkou",
            "ruleSnapshot": {"params": {}},
            "seed": "12345",
            "teamStateJson": [],
            "gameStatus": status,
            "startedYMDHMS": "20261212121000",
            "endedYMDHMS": "",
            "delFlag": "0",
        }
        return recID

    # ---------- pk_room ----------

    def query_pk_room_by_code(self, roomCode, includeDeleted=False):
        for row in self.rooms.values():
            if row["roomCode"] == roomCode and (includeDeleted or row["delFlag"] == "0"):
                return copy.deepcopy(row)
        return {}

    def query_pk_room_by_id(self, roomID, includeDeleted=False):
        row = self.rooms.get(mysqlCommon.toIntSafe(roomID))
        if not row or (not includeDeleted and row["delFlag"] != "0"):
            return {}
        return copy.deepcopy(row)

    def _activeRooms(self, statusList=None):
        statuses = tuple(statusList or mysqlCommon.ROOM_VISIBLE_STATUS_LIST)
        return [
            copy.deepcopy(row)
            for row in self.rooms.values()
            if row["roomStatus"] in statuses and row["delFlag"] == "0"
        ]

    def query_pk_room_list(self, groupID, statusList=None, limitNum=20, beforeID=0):
        groupID = mysqlCommon.toIntSafe(groupID)
        rows = [row for row in self._activeRooms(statusList) if mysqlCommon.toIntSafe(row["groupID"]) == groupID]
        rows.sort(key=lambda item: mysqlCommon.toIntSafe(item["recID"]), reverse=True)
        if mysqlCommon.toIntSafe(beforeID) > 0:
            rows = [row for row in rows if mysqlCommon.toIntSafe(row["recID"]) < mysqlCommon.toIntSafe(beforeID)]
        return rows[: mysqlCommon.clampLimit(limitNum, maxNum=mysqlCommon._DEF_QUERY_LIMIT_MAX)]

    def query_pk_room_active_by_host(self, groupID, hostLoginID):
        for row in self._activeRooms():
            if (
                mysqlCommon.toIntSafe(row["groupID"]) == mysqlCommon.toIntSafe(groupID)
                and row["hostLoginID"] == hostLoginID
            ):
                return row
        return {}

    def query_pk_room_active_all(self, limitNum=5000):
        return self._activeRooms()

    def update_pk_room_status(self, roomID, roomStatus, closedYMDHMS="", operatorLoginID=""):
        row = self.rooms.get(mysqlCommon.toIntSafe(roomID))
        if row is None:
            return -1
        row["roomStatus"] = roomStatus
        if closedYMDHMS:
            row["closedYMDHMS"] = closedYMDHMS
        row["modifyID"] = operatorLoginID
        row["modifyYMDHMS"] = "20261212130000"
        return 1

    def insert_pk_room(self, tableName, dataSet):
        if any(row["roomCode"] == dataSet.get("roomCode") for row in self.rooms.values()):
            return 0  # 唯一键冲突
        self._roomSeq += 1
        recID = self._roomSeq
        self.rooms[recID] = {
            "recID": str(recID),
            "roomCode": dataSet.get("roomCode", ""),
            "groupID": str(mysqlCommon.toIntSafe(dataSet.get("groupID"))),
            "roomName": dataSet.get("roomName", ""),
            "hostLoginID": dataSet.get("hostLoginID", ""),
            "templateID": str(mysqlCommon.toIntSafe(dataSet.get("templateID"))),
            "ruleFamilyCode": dataSet.get("ruleFamilyCode", ""),
            "ruleSnapshot": copy.deepcopy(dataSet.get("ruleSnapshot") or {}),
            "guestAllowFlag": dataSet.get("guestAllowFlag", "1"),
            "spectateAllowFlag": dataSet.get("spectateAllowFlag", "1"),
            "roomStatus": dataSet.get("roomStatus", "OPEN"),
            "createdYMDHMS": dataSet.get("createdYMDHMS", ""),
            "closedYMDHMS": dataSet.get("closedYMDHMS", ""),
            "delFlag": dataSet.get("delFlag", "0"),
        }
        return recID

    # ---------- pk_room_message ----------

    def insert_pk_room_message(self, tableName, dataSet):
        self._messageSeq += 1
        recID = self._messageSeq
        self.messages[recID] = {
            "recID": str(recID),
            "roomID": str(mysqlCommon.toIntSafe(dataSet.get("roomID"))),
            "groupID": str(mysqlCommon.toIntSafe(dataSet.get("groupID"))),
            "loginID": dataSet.get("loginID") or "",
            "messageKind": dataSet.get("messageKind", "chat"),
            "content": dataSet.get("content", ""),
            "createdYMDHMS": dataSet.get("createdYMDHMS", ""),
            "delFlag": dataSet.get("delFlag", "0"),
        }
        return recID

    def query_pk_room_message_list(self, roomID, limitNum=50, beforeID=0):
        rows = [
            copy.deepcopy(row)
            for row in self.messages.values()
            if mysqlCommon.toIntSafe(row["roomID"]) == mysqlCommon.toIntSafe(roomID)
            and row["delFlag"] == "0"
        ]
        rows.sort(key=lambda item: mysqlCommon.toIntSafe(item["recID"]), reverse=True)
        if mysqlCommon.toIntSafe(beforeID) > 0:
            rows = [row for row in rows if mysqlCommon.toIntSafe(row["recID"]) < mysqlCommon.toIntSafe(beforeID)]
        return rows[: mysqlCommon.clampLimit(limitNum, maxNum=mysqlCommon._DEF_QUERY_LIMIT_MAX)]

    # ---------- pk_game ----------

    def query_pk_game_playing_by_room(self, roomID, limitNum=100):
        return [
            copy.deepcopy(row)
            for row in self.games.values()
            if mysqlCommon.toIntSafe(row["roomID"]) == mysqlCommon.toIntSafe(roomID)
            and row["gameStatus"] == "PLAYING"
        ]

    def query_pk_game_current(self, roomID):
        rows = [
            copy.deepcopy(row)
            for row in self.games.values()
            if mysqlCommon.toIntSafe(row["roomID"]) == mysqlCommon.toIntSafe(roomID)
        ]
        if not rows:
            return {}
        rows.sort(key=lambda item: (item["gameStatus"] == "PLAYING", mysqlCommon.toIntSafe(item["recID"])), reverse=True)
        return rows[0]

    def update_pk_game_status(self, gameID, gameStatus, endedYMDHMS=""):
        row = self.games.get(mysqlCommon.toIntSafe(gameID))
        if row is None:
            return -1
        row["gameStatus"] = gameStatus
        if endedYMDHMS:
            row["endedYMDHMS"] = endedYMDHMS
        return 1

    # ---------- 审计 ----------

    def insert_pk_audit_log(self, tableName, dataSet):
        self.audits.append(copy.deepcopy(dataSet))
        return 1

    # ---------- 群 / 用户 / 模板 ----------

    def query_pk_group_by_code(self, groupCode, includeDeleted=False):
        for row in self.groups.values():
            if row["groupCode"] == groupCode and (includeDeleted or row["delFlag"] == "0"):
                return dict(row)
        return {}

    def query_pk_group_by_id(self, groupID, includeDeleted=False):
        row = self.groups.get(mysqlCommon.toIntSafe(groupID))
        if not row or (not includeDeleted and row["delFlag"] != "0"):
            return {}
        return dict(row)

    def query_pk_group_member(self, groupID, loginID, includeDeleted=False):
        groupID = mysqlCommon.toIntSafe(groupID)
        if groupID <= 0 or not loginID:
            return {}
        for row in self.members.values():
            if (
                mysqlCommon.toIntSafe(row["groupID"]) == groupID
                and row["loginID"] == loginID
                and row["memberStatus"] == "ACTIVE"
                and (includeDeleted or row["delFlag"] == "0")
            ):
                return dict(row)
        return {}

    def query_pk_group_list_by_login(self, loginID, limitNum=100):
        result = []
        for row in self.groups.values():
            if row["delFlag"] != "0":
                continue
            member = self.query_pk_group_member(row["recID"], loginID)
            if not member:
                continue
            item = dict(row)
            item["memberRole"] = member["memberRole"]
            item["memberCount"] = "1"
            result.append(item)
        return result

    def query_pk_user_pref(self, loginID):
        row = self.prefs.get(loginID)
        return dict(row) if row else {}

    def queryUserBasic(self, loginID="", **kwargs):
        row = self.users.get(loginID)
        return [dict(row)] if row else []

    def query_pk_rule_template_by_id(self, templateID, includeDeleted=False):
        row = self.templates.get(mysqlCommon.toIntSafe(templateID))
        if not row or (not includeDeleted and row["delFlag"] != "0"):
            return {}
        return copy.deepcopy(row)

    def query_pk_rule_template_list(self, groupID, ruleFamilyCode="", limitNum=100):
        groupID = mysqlCommon.toIntSafe(groupID)
        return [
            copy.deepcopy(row)
            for row in self.templates.values()
            if mysqlCommon.toIntSafe(row["groupID"]) in (0, groupID)
            and row["activeFlag"] == "1"
            and row["delFlag"] == "0"
        ]

    def query_pk_rule_template_next_sort(self, groupID, ruleFamilyCode):
        return 100


MYSQL_COMMON_PATCHES = (
    "transaction",
    "query_pk_room_by_code",
    "query_pk_room_by_id",
    "query_pk_room_list",
    "query_pk_room_active_by_host",
    "query_pk_room_active_all",
    "update_pk_room_status",
    "insert_pk_room",
    "insert_pk_room_message",
    "query_pk_room_message_list",
    "query_pk_game_playing_by_room",
    "query_pk_game_current",
    "update_pk_game_status",
    "insert_pk_audit_log",
    "query_pk_group_by_code",
    "query_pk_group_by_id",
    "query_pk_group_member",
    "query_pk_group_list_by_login",
    "query_pk_user_pref",
    "queryUserBasic",
    "query_pk_rule_template_by_id",
    "query_pk_rule_template_list",
    "query_pk_rule_template_next_sort",
)


@pytest.fixture
def store(monkeypatch):
    fake = FakeRoomStore()
    for loginID in (ALICE, BOB, CAROL, DAVE, EVE, FRANK, *SPECTATORS):
        fake.addUser(loginID)
    fake.addGroup(
        "alpha",
        "周末牌局",
        ALICE,
        [(ALICE, "OWNER"), (BOB, "ADMIN"), (CAROL, "MEMBER"), (DAVE, "MEMBER")],
    )
    fake.addGroup("beta", "邻居牌局", EVE, [(EVE, "OWNER"), (FRANK, "MEMBER")])
    fake.addPref(ALICE, fake.groupID("alpha"))
    fake.addPref(BOB, fake.groupID("alpha"))
    fake.addPref(CAROL, fake.groupID("alpha"))
    fake.addPref(DAVE, fake.groupID("alpha"))
    fake.addPref(EVE, fake.groupID("beta"))
    fake.addPref(FRANK, fake.groupID("beta"))
    for loginID in SPECTATORS:
        fake.addPref(loginID, fake.groupID("beta"))
    fake.seedPresetTemplates()

    for name in MYSQL_COMMON_PATCHES:
        monkeypatch.setattr(mysqlCommon, name, getattr(fake, name))
    room_manager.reset()
    yield fake
    room_manager.reset()


@pytest.fixture
def api(store):
    """本域专用 TestClient：每次进入都跑一遍 lifespan（含启动清理）。"""
    from fastapi.testclient import TestClient

    from main.app import app

    with TestClient(app) as client:
        yield client


# ================================================================ 小工具


def _headers(loginID: str, role: str = "member") -> dict:
    return {"Authorization": f"Bearer {create_access_token(loginID, role)}"}


class FakeWS:
    """最小 WebSocket 替身：收集下行消息，便于直接驱动 RoomActor。"""

    def __init__(self) -> None:
        self.messages: list[dict] = []

    async def send_json(self, message: dict) -> None:
        self.messages.append(message)

    def last(self, msg_type: str) -> dict | None:
        for message in reversed(self.messages):
            if message["type"] == msg_type:
                return message
        return None

    def snapshot(self) -> dict:
        message = self.last("state.snapshot")
        return message["data"] if message else {}


def buildActor(*, host: str = ALICE, groupID: int = 1, **overrides) -> RoomActor:
    payload = {
        "room_id": 1,
        "room_code": "428915",
        "room_name": "S6 测试房",
        "host_login_id": host,
        "group_id": groupID,
        "group_code": "alpha",
        "group_name": "周末牌局",
        "rule_family_code": "shuangkou",
        "rule_family_name": "升级(双扣)",
        "template_id": 1,
        "template_name": "升级(双扣)·标准 2 副",
        "rule_snapshot": {
            "snapshotVersion": 1,
            "ruleFamilyCode": "shuangkou",
            "templateID": 1,
            "templateName": "升级(双扣)·标准 2 副",
            "params": {"decks": 2, "turn_timeout": {"enabled": False, "seconds": 0}},
            "frozenAt": "20261212120000",
        },
    }
    payload.update(overrides)
    return RoomActor(**payload)


async def seatAll(actor: RoomActor, logins: list[str]) -> dict[str, FakeWS]:
    sockets: dict[str, FakeWS] = {}
    for loginID in logins:
        ws = FakeWS()
        sockets[loginID] = ws
        actor.remember(loginID, NICKNAMES.get(loginID, loginID), "MEMBER", True)
        actor.attach(loginID, ws)
        assert actor.takeSeat(loginID) == "ok"
    return sockets


def lastError(ws: FakeWS) -> dict:
    message = ws.last("error") or {"data": {}}
    return message["data"]


def waitFor(ws, types, limit: int = 200) -> dict:
    """按顺序读取，直到出现指定 type（其它消息丢弃）。"""
    wanted = (types,) if isinstance(types, str) else tuple(types)
    for _ in range(limit):
        message = ws.receive_json()
        if message.get("type") in wanted:
            return message
    raise AssertionError(f"没等到 {wanted}")


# ================================================================ REST：邀请码与大厅


def test_invite_code_format_is_rejected(api, store):
    room = _createRoomFor(api, store)
    for bad in ("012345", "12345", "1234567", "abcdef"):
        response = api.get(f"/api/rooms/code/{bad}")
        assert response.status_code == 400, bad
        assert response.json()["code"] == "INVITE_CODE_FORMAT"
    # 合法但不存在 → ROOM_NOT_FOUND（不是格式错）
    response = api.get("/api/rooms/code/999999")
    assert response.status_code == 404
    assert response.json()["code"] == "ROOM_NOT_FOUND"
    assert CODE_PATTERN.match(room["room_code"])


def _createRoomFor(client, store, **overrides) -> dict:
    payload = {"group_code": "alpha", "room_name": "周六下午", "template_id": store.presetID()}
    payload.update(overrides)
    response = client.post("/api/rooms", json=payload, headers=_headers(ALICE))
    assert response.status_code == 200, response.text
    return response.json()["room"]


def test_room_code_lookup_is_public_and_shows_join(api, store):
    room = _createRoomFor(api, store)
    # 不带 token（公开端点）：客队视角
    response = api.get(f"/api/rooms/code/{room['room_code']}")
    assert response.status_code == 200
    body = response.json()
    assert body["join"]["is_member"] is False
    assert body["join"]["can_join"] is True
    assert body["join"]["need_guest_allow"] is False
    assert body["room"]["room_code"] == room["room_code"]
    # 群成员视角
    response = api.get(f"/api/rooms/code/{room['room_code']}", headers=_headers(CAROL))
    assert response.json()["join"]["is_member"] is True


def test_closed_room_by_code_returns_room_closed(api, store):
    room = _createRoomFor(api, store)
    response = api.post(f"/api/rooms/{room['rec_id']}/close", json={}, headers=_headers(ALICE))
    assert response.status_code == 200
    assert store.rooms[room["rec_id"]]["roomStatus"] == "CLOSED"

    response = api.get(f"/api/rooms/code/{room['room_code']}")
    assert response.status_code == 409
    assert response.json()["code"] == "ROOM_CLOSED"


def test_hall_lists_only_own_group_rooms(api, store):
    alphaRoom = _createRoomFor(api, store)
    # beta 群自己的房
    betaGroupID = store.groupID("beta")
    store.addRoom(betaGroupID, EVE, code="512345")

    response = api.get("/api/rooms", headers=_headers(ALICE))
    assert response.status_code == 200
    codes = [item["room_code"] for item in response.json()["rooms"]]
    assert codes == [alphaRoom["room_code"]]

    response = api.get("/api/rooms", headers=_headers(EVE))
    assert [item["room_code"] for item in response.json()["rooms"]] == ["512345"]

    # 跨群：Alice 请求 beta 的群房列表 → 403
    response = api.get("/api/rooms?group_code=beta", headers=_headers(ALICE))
    assert response.status_code == 403
    assert response.json()["code"] == "NOT_GROUP_MEMBER"

    # 关闭的房不出现在大厅
    store.rooms[alphaRoom["rec_id"]]["roomStatus"] = "CLOSED"
    response = api.get("/api/rooms", headers=_headers(ALICE))
    assert response.json()["rooms"] == []


def test_create_room_freezes_snapshot_and_writes_audit(api, store):
    room = _createRoomFor(api, store)
    assert CODE_PATTERN.match(room["room_code"])
    assert room["room_status"] == "OPEN"
    assert room["guest_allow"] is True and room["spectate_allow"] is True
    snapshot = room["rule_snapshot"]
    assert set(snapshot) >= {"snapshotVersion", "ruleFamilyCode", "templateID", "params", "frozenAt"}
    assert snapshot["ruleFamilyCode"] == "shuangkou"
    assert store.rooms[room["rec_id"]]["roomStatus"] == "OPEN"
    assert [item["actionCode"] for item in store.audits] == ["ROOM_CREATE"]
    # 创建即注册演员
    assert room_manager.get(room["room_code"]) is not None


def test_create_room_applies_deck_override(api, store):
    room = _createRoomFor(api, store, decks=3)
    assert room["rule_snapshot"]["params"]["decks"] == 3
    assert store.rooms[room["rec_id"]]["ruleSnapshot"]["params"]["decks"] == 3

    api.post(f"/api/rooms/{room['rec_id']}/close", json={}, headers=_headers(ALICE))
    bad = api.post(
        "/api/rooms",
        json={
            "group_code": "alpha",
            "room_name": "副数越界",
            "template_id": store.presetID(),
            "decks": 5,
        },
        headers=_headers(ALICE),
    )
    assert bad.status_code == 400
    assert bad.json()["code"] == "RULE_DECKS_INVALID"


def test_create_room_rejects_other_group_template(api, store):
    betaTemplateID = store.addGroupTemplate(store.groupID("beta"), "shuangkou", "邻居的模板")
    response = api.post(
        "/api/rooms",
        json={"group_code": "alpha", "room_name": "借用模板", "template_id": betaTemplateID},
        headers=_headers(ALICE),
    )
    assert response.status_code == 403
    assert response.json()["code"] == "NOT_GROUP_MEMBER"


def test_duplicate_open_room_returns_room_playing(api, store):
    _createRoomFor(api, store)
    response = api.post(
        "/api/rooms",
        json={"group_code": "alpha", "room_name": "第二桌", "template_id": store.presetID()},
        headers=_headers(ALICE),
    )
    assert response.status_code == 409
    assert response.json()["code"] == "ROOM_PLAYING"


def test_guest_room_denied_when_guest_allow_false(api, store):
    room = _createRoomFor(api, store, guest_allow=False)
    response = api.get(f"/api/rooms/code/{room['room_code']}")
    assert response.status_code == 200
    join = response.json()["join"]
    assert join["can_join"] is False
    assert join["need_guest_allow"] is True
    assert join["deny_code"] == "ROOM_GUEST_FORBIDDEN"


# ================================================================ WS：5 人进房与观战


def test_five_people_join_and_fifth_becomes_spectator(api, store, monkeypatch):
    # 三族引擎到 S11 全部接入；这里把掼蛋临时标为未实现，验证「引擎未就绪时不落场次」
    room = _createRoomFor(api, store, template_id=store.presetID("guandan_standard"))
    code = room["room_code"]
    tokens = {loginID: create_access_token(loginID, "member") for loginID in (ALICE, BOB, CAROL, DAVE, EVE)}

    with ExitStack() as stack:
        sockets = {}
        for index, loginID in enumerate((ALICE, BOB, CAROL, DAVE)):
            ws = stack.enter_context(api.websocket_connect(f"/ws/rooms/{code}?token={tokens[loginID]}"))
            welcome = ws.receive_json()
            assert welcome["type"] == "room.welcome"
            assert welcome["data"]["room"]["room_code"] == code
            snapshot = ws.receive_json()
            assert snapshot["type"] == "state.snapshot"
            assert snapshot["data"]["self_seat"] == index
            assert snapshot["data"]["legal"]["actions"] == []
            sockets[loginID] = ws

        # 第 5 人（客队，凭码直接进）：满座 → 观战
        guest = stack.enter_context(api.websocket_connect(f"/ws/rooms/{code}?token={tokens[EVE]}"))
        welcome = guest.receive_json()
        assert welcome["type"] == "room.welcome"
        assert welcome["data"]["self_seat"] is None
        assert welcome["data"]["can_spectate"] is True
        snapshot = waitFor(guest, "state.snapshot")
        data = snapshot["data"]
        assert data["self_seat"] is None
        assert data["spectate"] is None
        assert data["hand"] == []
        assert data["legal"]["actions"] == []
        assert [seat["occupied"] for seat in data["seats"]] == [True] * 4
        assert data["viewer"]["is_guest"] is True

        # 选择目标：只拿到该座位的信息（无引擎时只有 hand_count）
        guest.send_json({"v": 1, "type": "spectate.target", "data": {"seat": 1}})
        selected = None
        for _ in range(60):
            message = guest.receive_json()
            if message.get("type") != "state.snapshot":
                continue
            if message["data"].get("spectate") is not None:
                selected = message
                break
        assert selected is not None
        spectate = selected["data"]["spectate"]
        assert spectate["target_seat"] == 1
        assert selected["data"]["seats"][1]["hand_count"] == 0
        assert selected["data"]["hand"] == []
        assert selected["data"]["deadline"] is None

        # 观战者不能准备/开局
        guest.send_json({"v": 1, "type": "seat.ready", "data": {"ready": True}})
        assert waitFor(guest, "error")["data"]["code"] == "NO_SEAT"
        guest.send_json({"v": 1, "type": "game.start", "data": {}})
        assert waitFor(guest, "error")["data"]["code"] == "NO_SEAT"

        # 4 人全部准备后房主开局：引擎未就绪
        markEngineNotReady(monkeypatch, "guandan")
        for loginID in (ALICE, BOB, CAROL, DAVE):
            sockets[loginID].send_json({"v": 1, "type": "seat.ready", "data": {"ready": True}})
        sockets[ALICE].send_json({"v": 1, "type": "game.start", "data": {}})
        error = waitFor(sockets[ALICE], "error")
        assert error["data"]["code"] == "RULE_ENGINE_NOT_READY"
        actor = room_manager.get(code)
        assert actor.status == "waiting"
        assert store.games == {}  # 不落 pk_game

        # 无引擎出牌 → NO_ENGINE
        sockets[ALICE].send_json(
            {"v": 1, "type": "game.action", "data": {"action": "play", "cards": ["S7#0"]}}
        )
        assert waitFor(sockets[ALICE], "error")["data"]["code"] == "NO_ENGINE"


def test_spectate_target_full_on_eleventh_viewer():
    actor = buildActor()
    sockets = asyncio.run(_spectate_eleven(actor))
    try:
        codes = [lastError(ws)["code"] for ws in sockets[-1:]]
        assert codes == ["SPECTATE_TARGET_FULL"]
        assert actor.viewerCountOf(ALICE) == settings.spectate_limit_per_seat
    finally:
        actor.dispose()


async def _spectate_eleven(actor: RoomActor) -> list[FakeWS]:
    await seatAll(actor, [ALICE])
    sockets = []
    for loginID in SPECTATORS[:11]:
        ws = FakeWS()
        actor.remember(loginID, loginID, "", False)
        actor.attach(loginID, ws)
        sockets.append(ws)
        await actor.handle(loginID, {"v": 1, "type": "spectate.target", "data": {"seat": 0}})
    return sockets


def test_seat_take_conflict_and_invalid():
    actor = buildActor()
    try:
        asyncio.run(_seat_take_scenario(actor))
    finally:
        actor.dispose()


async def _seat_take_scenario(actor: RoomActor) -> None:
    await seatAll(actor, [ALICE, BOB, CAROL, DAVE])
    guest = FakeWS()
    actor.remember(EVE, "老 Eve", "", False)
    actor.attach(EVE, guest)

    await actor.handle(EVE, {"v": 1, "type": "seat.take", "data": {"seat": 0}})
    assert lastError(guest)["code"] == "SEAT_TAKEN"
    await actor.handle(EVE, {"v": 1, "type": "seat.take", "data": {"seat": 9}})
    assert lastError(guest)["code"] == "SEAT_INVALID"
    await actor.handle(EVE, {"v": 1, "type": "seat.take", "data": {}})
    assert lastError(guest)["code"] == "ROOM_FULL"

    # 有人离座后可以接管那个座位
    await actor.handle(DAVE, {"v": 1, "type": "seat.leave", "data": {}})
    assert actor.seat_of_login(DAVE) is None
    await actor.handle(EVE, {"v": 1, "type": "seat.take", "data": {"seat": 3}})
    assert actor.seat_of_login(EVE) == 3
    assert actor.slot_of_login(EVE).is_guest is True
    assert guest.last("state.snapshot") is not None


def test_seat_take_can_switch_to_empty_seat_while_waiting():
    actor = buildActor()
    try:
        asyncio.run(_seat_switch_scenario(actor))
    finally:
        actor.dispose()


async def _seat_switch_scenario(actor: RoomActor) -> None:
    sockets = await seatAll(actor, [ALICE, BOB])
    bob = sockets[BOB]
    actor.ready.add(BOB)

    await actor.handle(BOB, {"v": 1, "type": "seat.take", "data": {"seat": 3}})
    assert actor.seat_of_login(BOB) == 3
    assert actor.slots[1] is None
    assert BOB not in actor.ready  # 换座后准备状态复位
    assert bob.last("state.snapshot") is not None

    await actor.handle(BOB, {"v": 1, "type": "seat.take", "data": {"seat": 0}})
    assert lastError(bob)["code"] == "SEAT_TAKEN"
    assert actor.seat_of_login(BOB) == 3


def test_first_and_fourth_cannot_switch_seat():
    actor = buildActor()
    try:
        asyncio.run(_seat_restriction_scenario(actor))
    finally:
        actor.dispose()


async def _seat_restriction_scenario(actor: RoomActor) -> None:
    sockets = await seatAll(actor, [ALICE, BOB])
    alice, bob = sockets[ALICE], sockets[BOB]
    assert actor.canPickSeat(ALICE) is False
    assert actor.canPickSeat(BOB) is True

    await actor.handle(ALICE, {"v": 1, "type": "seat.take", "data": {"seat": 2}})
    assert lastError(alice)["code"] == "SEAT_NOT_SELECTABLE"
    assert actor.seat_of_login(ALICE) == 0

    more = await seatAll(actor, [CAROL, DAVE])
    dave = more[DAVE]
    assert actor.canPickSeat(CAROL) is True
    assert actor.canPickSeat(DAVE) is False

    await actor.handle(ALICE, {"v": 1, "type": "seat.leave", "data": {}})
    await actor.handle(DAVE, {"v": 1, "type": "seat.take", "data": {"seat": 0}})
    assert lastError(dave)["code"] == "SEAT_NOT_SELECTABLE"
    assert actor.seat_of_login(DAVE) == 3

    await actor.handle(BOB, {"v": 1, "type": "seat.take", "data": {"seat": 0}})
    assert actor.seat_of_login(BOB) == 0


def test_disconnected_seat_is_kept_without_expiry():
    actor = buildActor()
    try:
        asyncio.run(_disconnected_seat_stays(actor))
    finally:
        actor.dispose()


async def _disconnected_seat_stays(actor: RoomActor) -> None:
    sockets = await seatAll(actor, [ALICE])
    actor.detach(ALICE, sockets[ALICE])
    await asyncio.sleep(0.01)
    assert actor.seat_of_login(ALICE) == 0
    slot = actor.slot_of_login(ALICE)
    assert slot is not None and slot.connected is False
    assert not hasattr(actor, "_seat_tasks")  # 座位到期回收任务已移除


# ================================================================ WS：聊天


def test_chat_limits_and_persistence(api, store):
    room = _createRoomFor(api, store)
    token = create_access_token(ALICE, "member")
    with api.websocket_connect(f"/ws/rooms/{room['room_code']}?token={token}") as ws:
        ws.receive_json()  # room.welcome
        ws.receive_json()  # state.snapshot

        ws.send_json({"v": 1, "type": "chat.send", "data": {"content": "x" * 201}})
        assert waitFor(ws, "error")["data"]["code"] == "CHAT_TOO_LONG"

        ws.send_json({"v": 1, "type": "chat.send", "data": {"content": "   "}})
        assert waitFor(ws, "error")["data"]["code"] == "CHAT_EMPTY"

        for index in range(3):
            ws.send_json({"v": 1, "type": "chat.send", "data": {"content": f"第{index}条"}})
            message = waitFor(ws, "chat.message")
            assert message["data"]["content"] == f"第{index}条"
            assert message["data"]["kind"] == "chat"

        ws.send_json({"v": 1, "type": "chat.send", "data": {"content": "第四条"}})
        assert waitFor(ws, "error")["data"]["code"] == "CHAT_TOO_FAST"

    persisted = [row for row in store.messages.values() if row["messageKind"] == "chat"]
    assert len(persisted) == 3
    assert all(row["loginID"] == ALICE for row in persisted)
    assert len("x" * 201) == 201 and all(len(row["content"]) <= 200 for row in persisted)


# ================================================================ REST：收桌权限


def test_close_room_permissions_and_idempotency(api, store):
    room = _createRoomFor(api, store)
    roomID = room["rec_id"]

    # 普通成员 → FORBIDDEN
    response = api.post(f"/api/rooms/{roomID}/close", json={}, headers=_headers(CAROL))
    assert response.status_code == 403
    assert response.json()["code"] == "FORBIDDEN"

    # 群管理员（未入座）→ 可收桌
    response = api.post(f"/api/rooms/{roomID}/close", json={"reason": "有人要走"}, headers=_headers(BOB))
    assert response.status_code == 200
    assert response.json()["ok"] is True
    assert store.rooms[roomID]["roomStatus"] == "CLOSED"
    assert store.rooms[roomID]["closedYMDHMS"]
    assert [item["actionCode"] for item in store.audits].count("ROOM_CLOSE") == 1

    # 重复收桌：幂等，不重复写审计
    response = api.post(f"/api/rooms/{roomID}/close", json={}, headers=_headers(ALICE))
    assert response.status_code == 200
    assert response.json()["ok"] is True
    assert [item["actionCode"] for item in store.audits].count("ROOM_CLOSE") == 1


def test_ws_close_broadcasts_room_closed(api, store):
    room = _createRoomFor(api, store)
    token = create_access_token(ALICE, "member")
    with api.websocket_connect(f"/ws/rooms/{room['room_code']}?token={token}") as ws:
        ws.receive_json()
        ws.receive_json()
        ws.send_json({"v": 1, "type": "room.close", "data": {}})
        closed = waitFor(ws, "event.room_closed")
        assert closed["data"]["room_code"] == room["room_code"]
        assert closed["data"]["by"] == ALICE
    assert store.rooms[room["rec_id"]]["roomStatus"] == "CLOSED"
    assert room_manager.get(room["room_code"]) is None


def test_close_room_by_ws_rejects_non_host_member():
    actor = buildActor()
    try:
        asyncio.run(_close_forbidden(actor))
    finally:
        actor.dispose()


async def _close_forbidden(actor: RoomActor) -> None:
    sockets = await seatAll(actor, [ALICE, CAROL])
    await actor.handle(CAROL, {"v": 1, "type": "room.close", "data": {}})
    assert lastError(sockets[CAROL])["code"] == "FORBIDDEN"
    assert actor.closed is False


# ================================================================ WS：重连 last_seq


def test_reconnect_with_last_seq_gets_delta_then_snapshot(api, store):
    room = _createRoomFor(api, store)
    code = room["room_code"]
    tokens = {loginID: create_access_token(loginID, "member") for loginID in (ALICE, BOB)}

    with api.websocket_connect(f"/ws/rooms/{code}?token={tokens[ALICE]}") as host:
        assert host.receive_json()["type"] == "room.welcome"
        assert host.receive_json()["type"] == "state.snapshot"
        actor = room_manager.get(code)
        lastSeq = actor.seq

    # 掉线期间另一人准备：产生 event.ready_changed，进环形缓冲
    with api.websocket_connect(f"/ws/rooms/{code}?token={tokens[BOB]}") as bob:
        bob.receive_json()
        bob.receive_json()
        bob.send_json({"v": 1, "type": "seat.ready", "data": {"ready": True}})

        with api.websocket_connect(f"/ws/rooms/{code}?token={tokens[ALICE]}") as host:
            assert host.receive_json()["type"] == "room.welcome"
            first = host.receive_json()
            assert first["type"] == "state.snapshot"
            assert first["data"]["self_seat"] == 0  # 座位保留期内重连回原座

            host.send_json({"v": 1, "type": "state.resync", "data": {"last_seq": lastSeq}})
            # 可能先收到握手时排队的一版快照，这里只认增量（它必然排在快照之后）
            delta = waitFor(host, "state.delta")
            assert delta["data"]["from_seq"] == lastSeq + 1
            assert any(item["type"] == "event.ready_changed" for item in delta["data"]["events"])
            assert delta["data"]["to_seq"] >= delta["data"]["from_seq"]

            # 过旧的 last_seq（缓冲外的 0）→ 整包快照
            host.send_json({"v": 1, "type": "state.resync", "data": {"last_seq": 0}})
            snapshot = waitFor(host, "state.snapshot")
            data = snapshot["data"]
            assert data["self_seat"] == 0
            assert data["last_seq"] >= lastSeq
            assert [seat["occupied"] for seat in data["seats"]] == [True, True, False, False]
            assert data["hand"] == []
            assert data["deadline"] is None


# ================================================================ 限时：默认关闭


def test_disabled_turn_timeout_has_no_deadline_and_no_timer():
    actor = buildActor()
    try:
        snapshot = buildSnapshot(actor, None, "")
        assert snapshot["deadline"] is None
        assert actor.currentDeadline() is None
        assert actor._turn_task is None

        actor.startTurnTimer(0)  # 关闭态：不建定时器（同步路径也不会碰事件循环）
        assert actor._turn_task is None
        assert actor.currentDeadline() is None

        asyncio.run(_enabled_then_disabled_timer(actor))
        assert buildSnapshot(actor, None, "")["deadline"] is None
    finally:
        actor.dispose()


async def _enabled_then_disabled_timer(actor: RoomActor) -> None:
    actor.applyTurnTimeout({"enabled": True, "seconds": 10})
    actor.startTurnTimer(0)
    assert actor._turn_task is not None
    assert actor.currentDeadline() is not None

    actor.applyTurnTimeout({"enabled": False, "seconds": 0})
    await asyncio.sleep(0)
    assert actor._turn_task is None
    assert actor.currentDeadline() is None


def test_game_start_rejects_invalid_turn_timeout():
    actor = buildActor()
    try:
        asyncio.run(_invalid_timeout(actor))
    finally:
        actor.dispose()


async def _invalid_timeout(actor: RoomActor) -> None:
    sockets = await seatAll(actor, [ALICE, BOB, CAROL, DAVE])
    for loginID in sockets:
        await actor.handle(loginID, {"v": 1, "type": "seat.ready", "data": {"ready": True}})
    await actor.handle(
        ALICE,
        {"v": 1, "type": "game.start", "data": {"turn_timeout": {"enabled": True, "seconds": 5}}},
    )
    assert lastError(sockets[ALICE])["code"] == "RULE_TURN_TIMEOUT_INVALID"
    assert actor.status == "waiting"


def test_game_start_not_ready_lists_seats():
    """`NOT_READY` 带上未准备的座位号（对外 1 起，和界面「座位 N」一致）。"""
    actor = buildActor()
    try:
        asyncio.run(_not_ready_lists_seats(actor))
    finally:
        actor.dispose()


async def _not_ready_lists_seats(actor: RoomActor) -> None:
    sockets = await seatAll(actor, [ALICE, BOB, CAROL, DAVE])
    for loginID in (ALICE, CAROL):  # 只准备 1、3 号座
        await actor.handle(loginID, {"v": 1, "type": "seat.ready", "data": {"ready": True}})
    await actor.handle(ALICE, {"v": 1, "type": "game.start", "data": {}})
    error = lastError(sockets[ALICE])
    assert error["code"] == "NOT_READY"
    assert error["message"] == "还有玩家没有点准备：座位 2、4"
    assert actor.status == "waiting"
    assert actor.live_counts() == (4, 0)  # 准备状态不因报错被清掉


def markEngineNotReady(monkeypatch, familyCode: str) -> None:
    """把某族临时标为「引擎未实现」，验证 `RULE_ENGINE_NOT_READY` 守卫（S11 起三族都已接入）。"""
    from dataclasses import replace

    from game.families import registry as familyRegistry

    plugin = familyRegistry.get(familyCode)
    realGet = familyRegistry.get

    def _get(code: str):
        if code == familyCode:
            return replace(plugin, engine_implemented=False)
        return realGet(code)

    monkeypatch.setattr(familyRegistry, "get", _get)


def test_game_start_records_turn_timeout_in_memory_only(monkeypatch):
    # 掼蛋引擎 S11 已接入：临时标为未实现，这里要的是「引擎未就绪 → 房间保持 waiting、不落场次」
    markEngineNotReady(monkeypatch, "guandan")
    actor = buildActor(
        rule_family_code="guandan",
        rule_family_name="掼蛋",
        template_name="掼蛋·标准 2 副",
        rule_snapshot={
            "snapshotVersion": 1,
            "ruleFamilyCode": "guandan",
            "templateID": 1,
            "templateName": "掼蛋·标准 2 副",
            "params": {"decks": 2, "turn_timeout": {"enabled": False, "seconds": 0}},
            "frozenAt": "20261212120000",
        },
    )
    try:
        asyncio.run(_start_with_timeout(actor))
    finally:
        actor.dispose()


async def _start_with_timeout(actor: RoomActor) -> None:
    sockets = await seatAll(actor, [ALICE, BOB, CAROL, DAVE])
    for loginID in sockets:
        await actor.handle(loginID, {"v": 1, "type": "seat.ready", "data": {"ready": True}})
    await actor.handle(
        ALICE,
        {"v": 1, "type": "game.start", "data": {"turn_timeout": {"enabled": True, "seconds": 30}}},
    )
    assert lastError(sockets[ALICE])["code"] == "RULE_ENGINE_NOT_READY"
    # 限时已记入本场内存快照，但房间仍是 waiting、没有落场次
    assert actor.turn_timeout == {"enabled": True, "seconds": 30}
    assert actor.status == "waiting"
    assert buildSnapshot(actor, 0, ALICE)["deadline"] is None
    assert actor._turn_task is None


# ================================================================ 启动清理（重启无幽灵房）


def test_startup_closes_stale_rooms_and_aborts_games(store):
    from fastapi.testclient import TestClient

    from main.app import app

    alphaID = store.groupID("alpha")
    openRoom = store.addRoom(alphaID, ALICE, code="611111", status="OPEN")
    playingRoom = store.addRoom(alphaID, BOB, code="622222", status="PLAYING")
    gameID = store.addGame(playingRoom, alphaID, status="PLAYING")
    closedRoom = store.addRoom(alphaID, CAROL, code="633333", status="CLOSED")

    with TestClient(app):
        pass

    assert store.rooms[openRoom]["roomStatus"] == "CLOSED"
    assert store.rooms[playingRoom]["roomStatus"] == "CLOSED"
    assert store.rooms[playingRoom]["closedYMDHMS"]
    assert store.games[gameID]["gameStatus"] == "ABORTED"
    assert store.games[gameID]["endedYMDHMS"]
    assert store.rooms[closedRoom]["roomStatus"] == "CLOSED"
    assert room_manager.active_count() == 0


def test_room_service_meta_has_no_seat_state(store):
    alphaID = store.groupID("alpha")
    roomID = store.addRoom(alphaID, ALICE, code="644444")
    meta = roomService.metaOf(store.query_pk_room_by_id(roomID))
    assert meta["room_code"] == "644444"
    assert meta["group_code"] == "alpha"
    assert "slots" not in meta and "conns" not in meta
    # 落库前的中断计数在无场次时是 0
    assert persist.abort_room_games(roomID) == 0
