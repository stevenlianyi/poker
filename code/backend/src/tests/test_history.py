"""S12 战绩、统计、排行与回放用例（04 §7；05 §4.6）。

不连数据库：`common/mysqlCommon.py` 的 S12 手写查询换成内存实现，
`processor/historyService.py` 与路由走真实代码路径。

覆盖验收清单里可在无 MySQL / 无账号服务环境验证的部分：

  - 我的场次：跨群、含客队场次；`beforeID` 深翻页不重复；`limit` 默认 30、上限 100；
  - 场次详情：参与者本人可读，非参与者 403 `HISTORY_FORBIDDEN`，场次不存在 404；
  - 群排行：客队与已退出成员不进榜；拱猪按累计分降序、其余按场次胜率降序；
  - 个人统计：只统计本人、只统计 FINISHED；客队拿不到群场次数；
  - 逐局得分与 `pk_game_player` 累计一致（三族各一例，数据取自真实引擎结算）；
  - 回放：按 `seq` 升序、`from_seq` 续读、重复请求结果逐字节相同（确定性）；
  - 列表与详情涉及的场次/局查询次数为常数（N+1 检查）。
"""

from __future__ import annotations

import asyncio
import copy

import pytest

from common import mysqlCommon
from common.securityCommon import create_access_token
from realtime import persist
from realtime.room import RoomActor
from tests.game import gongzhuFixture, guandanFixture, shuangkouFixture

ALICE = "13800000001"
BOB = "13800000002"
CAROL = "13800000003"
DAVE = "13800000004"
EVE = "13800000005"   # beta 群，alpha 群的客队
FRANK = "13800000006"  # beta 群
ZOE = "13800000007"    # 哪个群都不是（纯第三方）

NICKNAMES = {
    ALICE: "老 Alice",
    BOB: "老 Bob",
    CAROL: "老 Carol",
    DAVE: "老 Dave",
    EVE: "老 Eve",
    FRANK: "老 Frank",
    ZOE: "老 Zoe",
}


# ================================================================ 假表


def _num(value) -> int:
    return mysqlCommon.toIntSafe(value)


class FakeHistoryStore:
    """内存版战绩域表：方法名/签名与 `common/mysqlCommon.py` 的 S12 手写区一致。

    返回行保持库侧形态（JSON 列已解析成对象、数值可读），由 `historyService`
    自己用 `toIntSafe` 收敛；调用次数记在 `self.calls` 里供 N+1 断言。
    """

    def __init__(self) -> None:
        self.groups: dict[int, dict] = {}
        self.members: dict[int, dict] = {}
        self.prefs: dict[str, dict] = {}
        self.users: dict[str, dict] = {}
        self.games: dict[int, dict] = {}
        self.players: dict[int, list[dict]] = {}
        self.rounds: dict[int, list[dict]] = {}
        self.rooms: dict[int, dict] = {}
        self.calls: dict[str, int] = {}
        self.limits: list[int] = []
        self._groupSeq = 0
        self._memberSeq = 0

    # ---------- 计数 ----------

    def hit(self, name: str) -> int:
        self.calls[name] = self.calls.get(name, 0) + 1
        return self.calls[name]

    def count(self, name: str) -> int:
        return self.calls.get(name, 0)

    def resetCalls(self) -> None:
        self.calls.clear()
        self.limits.clear()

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

    def addGroup(self, code: str, name: str, owner: str, members: list[tuple[str, str]],
                 defaultFamily: str = "shuangkou") -> int:
        self._groupSeq += 1
        groupID = self._groupSeq
        self.groups[groupID] = {
            "recID": str(groupID),
            "groupCode": code,
            "groupName": name,
            "ownerLoginID": owner,
            "defaultRuleFamilyCode": defaultFamily,
            "defaultSkinCode": "cc0-classic",
            "groupStatus": "ENABLED",
            "sortOrder": str(groupID),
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
                "joinedYMDHMS": "20261201000000",
                "delFlag": "0",
            }
        return groupID

    def addPref(self, loginID: str, groupID: int) -> None:
        self.prefs[loginID] = {"recID": "1", "loginID": loginID, "lastGroupID": str(groupID)}

    def addRoom(self, roomID: int, code: str) -> None:
        self.rooms[roomID] = {"recID": str(roomID), "roomCode": code}

    def addGame(
        self,
        gameID: int,
        groupID: int,
        roomID: int,
        familyCode: str,
        status: str = "FINISHED",
        snapshot: dict | None = None,
        seed: int = 42,
        started: str = "20261212193000",
        ended: str = "20261212210000",
    ) -> None:
        self.games[gameID] = {
            "recID": str(gameID),
            "groupID": str(groupID),
            "roomID": str(roomID),
            "ruleFamilyCode": familyCode,
            "ruleSnapshot": copy.deepcopy(snapshot) if snapshot is not None else {
                "snapshotVersion": 1,
                "ruleFamilyCode": familyCode,
                "templateID": 1,
                "templateName": f"{familyCode}·测试",
                "params": {"decks": 2},
                "frozenAt": "20261212190000",
            },
            "seed": str(seed),
            "teamStateJson": {},
            "gameStatus": status,
            "startedYMDHMS": started,
            "endedYMDHMS": ended if status == "FINISHED" else "",
            "delFlag": "0",
        }

    def addPlayer(self, gameID: int, seat: int, loginID: str, *, team: int = 0, guest: bool = False,
                  total: int = 0, wins: int = 0, rank: int = 0, displayName: str = "") -> None:
        self.players.setdefault(gameID, []).append(
            {
                "recID": str(len(self.players.get(gameID, [])) + 1),
                "gameID": str(gameID),
                "groupID": "",
                "seatNo": str(seat),
                "loginID": loginID,
                "displayName": displayName or NICKNAMES.get(loginID, ""),
                "teamNo": str(team),
                "guestFlag": "1" if guest else "0",
                "totalScore": str(total),
                "winCount": str(wins),
                "finalRank": str(rank),
                "delFlag": "0",
            }
        )

    def addRound(self, gameID: int, roundNo: int, *, dealer: int = 0, level: int = 0,
                 trump: str | None = None, winnerTeam: int = 0, winnerSeat: int = 0,
                 delta: list[int] | None = None, detail: dict | None = None,
                 events: list[dict] | None = None, finished: str = "20261212200000") -> None:
        self.rounds.setdefault(gameID, []).append(
            {
                "recID": str(roundNo),
                "gameID": str(gameID),
                "groupID": "",
                "roundNo": str(roundNo),
                "dealerSeat": str(dealer),
                "levelNo": str(level),
                "trumpSuit": trump,
                "winnerTeamNo": str(winnerTeam),
                "winnerSeat": str(winnerSeat),
                "scoreDeltaJson": [str(value) for value in (delta or [0, 0, 0, 0])],
                "detailJson": copy.deepcopy(detail or {}),
                "eventsJson": copy.deepcopy(events or []),
                "finishedYMDHMS": finished,
                "delFlag": "0",
            }
        )

    # ---------- 群与账号 ----------

    def queryUserBasic(self, loginID="", name="", mobile="", manualTag="", jobLabel="",
                       mode="", limitNum=100, **kwargs):
        self.hit("queryUserBasic")
        row = self.users.get(str(loginID or ""))
        return [copy.deepcopy(row)] if row else []

    def query_pk_group_by_code(self, groupCode, includeDeleted=False):
        self.hit("query_pk_group_by_code")
        for row in self.groups.values():
            if row["groupCode"] == str(groupCode or ""):
                return copy.deepcopy(row)
        return {}

    def query_pk_group_by_id(self, groupID, includeDeleted=False):
        self.hit("query_pk_group_by_id")
        row = self.groups.get(_num(groupID))
        return copy.deepcopy(row) if row else {}

    def query_pk_group_member(self, groupID, loginID, includeDeleted=False):
        self.hit("query_pk_group_member")
        for row in self.members.values():
            if _num(row["groupID"]) == _num(groupID) and row["loginID"] == str(loginID or "") \
                    and row["memberStatus"] == "ACTIVE":
                return copy.deepcopy(row)
        return {}

    def query_pk_group_list_by_login(self, loginID, limitNum=100):
        self.hit("query_pk_group_list_by_login")
        result = []
        for row in self.groups.values():
            if self.query_pk_group_member(row["recID"], loginID):
                result.append(copy.deepcopy(row))
        return result

    def query_pk_user_pref(self, loginID):
        self.hit("query_pk_user_pref")
        row = self.prefs.get(str(loginID or ""))
        return copy.deepcopy(row) if row else {}

    # ---------- 场次 ----------

    def _gameRow(self, gameID: int) -> dict:
        row = copy.deepcopy(self.games.get(_num(gameID)) or {})
        if not row:
            return {}
        room = self.rooms.get(_num(row.get("roomID")))
        row["roomCode"] = room["roomCode"] if room else ""
        group = self.groups.get(_num(row.get("groupID"))) or {}
        row["groupCode"] = group.get("groupCode", "")
        row["groupName"] = group.get("groupName", "")
        return row

    def _myRow(self, gameID: int, loginID: str) -> dict:
        for row in self.players.get(_num(gameID), []):
            if row["loginID"] == str(loginID or ""):
                return row
        return {}

    def _listItem(self, gameID: int, loginID: str) -> dict:
        game = self._gameRow(gameID)
        mine = self._myRow(gameID, loginID) if loginID else {}
        row = {
            "recID": game["recID"],
            "groupID": game["groupID"],
            "ruleFamilyCode": game["ruleFamilyCode"],
            "gameStatus": game["gameStatus"],
            "startedYMDHMS": game["startedYMDHMS"],
            "endedYMDHMS": game["endedYMDHMS"],
            "roomCode": game["roomCode"],
            "groupCode": game["groupCode"],
            "groupName": game["groupName"],
            "mySeatNo": mine.get("seatNo", ""),
            "myTeamNo": mine.get("teamNo", ""),
            "myGuestFlag": mine.get("guestFlag", ""),
            "myTotalScore": mine.get("totalScore", ""),
            "myWinCount": mine.get("winCount", ""),
            "myFinalRank": mine.get("finalRank", ""),
            "roundCount": str(len(self.rounds.get(_num(gameID), []))),
            "playerCount": str(len(self.players.get(_num(gameID), []))),
        }
        return row

    def query_pk_game_list_by_login(self, loginID, limitNum=30, beforeID=0, groupID=0):
        self.hit("query_pk_game_list_by_login")
        self.limits.append(_num(limitNum))
        rows = []
        for gameID in sorted(self.games, reverse=True):
            game = self.games[gameID]
            if game["gameStatus"] not in mysqlCommon.HISTORY_GAME_STATUS_LIST:
                continue
            if not self._myRow(gameID, loginID):
                continue
            if _num(groupID) > 0 and _num(game["groupID"]) != _num(groupID):
                continue
            if _num(beforeID) > 0 and gameID >= _num(beforeID):
                continue
            rows.append(self._listItem(gameID, loginID))
            if len(rows) >= _num(limitNum):
                break
        return rows

    def query_pk_group_game_list(self, groupID, loginID="", limitNum=30, beforeID=0):
        self.hit("query_pk_group_game_list")
        self.limits.append(_num(limitNum))
        rows = []
        for gameID in sorted(self.games, reverse=True):
            game = self.games[gameID]
            if game["gameStatus"] not in mysqlCommon.HISTORY_GAME_STATUS_LIST:
                continue
            if _num(game["groupID"]) != _num(groupID):
                continue
            if _num(beforeID) > 0 and gameID >= _num(beforeID):
                continue
            rows.append(self._listItem(gameID, loginID))
            if len(rows) >= _num(limitNum):
                break
        return rows

    def query_pk_game_by_id(self, gameID, includeDeleted=False):
        self.hit("query_pk_game_by_id")
        row = copy.deepcopy(self.games.get(_num(gameID)) or {})
        return row

    def query_pk_room_by_id(self, roomID, includeDeleted=False):
        self.hit("query_pk_room_by_id")
        row = self.rooms.get(_num(roomID))
        return copy.deepcopy(row) if row else {}

    def query_pk_game_player_by_game(self, gameID, limitNum=8):
        self.hit("query_pk_game_player_by_game")
        return copy.deepcopy(self.players.get(_num(gameID), []))

    def query_pk_game_round_list(self, gameID, limitNum=100):
        self.hit("query_pk_game_round_list")
        return copy.deepcopy(self.rounds.get(_num(gameID), []))

    def query_pk_game_round_by_no(self, gameID, roundNo):
        self.hit("query_pk_game_round_by_no")
        for row in self.rounds.get(_num(gameID), []):
            if _num(row["roundNo"]) == _num(roundNo):
                return copy.deepcopy(row)
        return {}

    # ---------- 统计与排行 ----------

    def _finishedGames(self, groupID=0):
        for gameID in sorted(self.games, reverse=True):
            game = self.games[gameID]
            if game["gameStatus"] != "FINISHED":
                continue
            if _num(groupID) > 0 and _num(game["groupID"]) != _num(groupID):
                continue
            yield gameID, game

    def query_pk_history_my_stats(self, loginID):
        self.hit("query_pk_history_my_stats")
        buckets: dict[str, dict] = {}
        for gameID, game in self._finishedGames():
            mine = self._myRow(gameID, loginID)
            if not mine:
                continue
            code = game["ruleFamilyCode"]
            item = buckets.setdefault(
                code,
                {"ruleFamilyCode": code, "games": 0, "wins": 0, "totalScore": 0,
                 "winCount": 0, "recentWinAt": ""},
            )
            item["games"] += 1
            if _num(mine["finalRank"]) == 1:
                item["wins"] += 1
                item["recentWinAt"] = max(item["recentWinAt"], game["endedYMDHMS"])
            item["totalScore"] += _num(mine["totalScore"])
            item["winCount"] += _num(mine["winCount"])
        rows = [{**item, "games": str(item["games"]), "wins": str(item["wins"]),
                 "totalScore": str(item["totalScore"]), "winCount": str(item["winCount"])}
                for item in buckets.values()]
        return sorted(rows, key=lambda row: (-_num(row["games"]), row["ruleFamilyCode"]))

    def count_pk_group_finished_games(self, groupID):
        self.hit("count_pk_group_finished_games")
        return sum(1 for _ in self._finishedGames(groupID))

    def query_pk_group_family_stats(self, groupID):
        self.hit("query_pk_group_family_stats")
        buckets: dict[str, int] = {}
        for _gameID, game in self._finishedGames(groupID):
            code = game["ruleFamilyCode"]
            buckets[code] = buckets.get(code, 0) + 1
        rows = [{"ruleFamilyCode": code, "games": str(count)} for code, count in buckets.items()]
        return sorted(rows, key=lambda row: (-_num(row["games"]), row["ruleFamilyCode"]))

    def query_pk_group_ranking(self, groupID, ruleFamilyCode, orderMode="winrate", limitNum=30):
        self.hit("query_pk_group_ranking")
        self.limits.append(_num(limitNum))
        buckets: dict[str, dict] = {}
        for gameID, game in self._finishedGames(groupID):
            if game["ruleFamilyCode"] != str(ruleFamilyCode or ""):
                continue
            for row in self.players.get(gameID, []):
                if row["guestFlag"] != "0":
                    continue
                if not self.query_pk_group_member(groupID, row["loginID"]):
                    continue
                item = buckets.setdefault(
                    row["loginID"],
                    {"loginID": row["loginID"], "displayName": row["displayName"],
                     "games": 0, "wins": 0, "totalScore": 0, "winCount": 0},
                )
                item["games"] += 1
                item["wins"] += 1 if _num(row["finalRank"]) == 1 else 0
                item["totalScore"] += _num(row["totalScore"])
                item["winCount"] += _num(row["winCount"])
        rows = []
        for item in buckets.values():
            rows.append({
                "loginID": item["loginID"],
                "displayName": item["displayName"],
                "games": str(item["games"]),
                "wins": str(item["wins"]),
                "totalScore": str(item["totalScore"]),
                "winCount": str(item["winCount"]),
                "winRate": item["wins"] / item["games"],
            })
        if orderMode == "points":
            rows.sort(key=lambda row: (-_num(row["totalScore"]), -_num(row["games"]), row["loginID"]))
        else:
            rows.sort(key=lambda row: (-row["winRate"], -_num(row["totalScore"]),
                                       -_num(row["games"]), row["loginID"]))
        return rows[: _num(limitNum)]


MYSQL_COMMON_PATCHES = (
    "queryUserBasic",
    "query_pk_group_by_code",
    "query_pk_group_by_id",
    "query_pk_group_member",
    "query_pk_group_list_by_login",
    "query_pk_user_pref",
    "query_pk_game_list_by_login",
    "query_pk_group_game_list",
    "query_pk_game_by_id",
    "query_pk_room_by_id",
    "query_pk_game_player_by_game",
    "query_pk_game_round_list",
    "query_pk_game_round_by_no",
    "query_pk_history_my_stats",
    "count_pk_group_finished_games",
    "query_pk_group_family_stats",
    "query_pk_group_ranking",
)


@pytest.fixture
def store(monkeypatch):
    fake = FakeHistoryStore()
    for loginID in (ALICE, BOB, CAROL, DAVE, EVE, FRANK, ZOE):
        fake.addUser(loginID)
    alpha = fake.addGroup(
        "alpha", "周末牌局", ALICE,
        [(ALICE, "OWNER"), (BOB, "ADMIN"), (CAROL, "MEMBER"), (DAVE, "MEMBER")],
        defaultFamily="shuangkou",
    )
    beta = fake.addGroup(
        "beta", "邻居牌局", EVE, [(EVE, "OWNER"), (FRANK, "MEMBER")], defaultFamily="guandan"
    )
    gamma = fake.addGroup("gamma", "拱猪专场", ALICE, [(ALICE, "OWNER"), (BOB, "MEMBER")],
                          defaultFamily="gongzhu")
    fake.addPref(ALICE, alpha)
    fake.addPref(BOB, alpha)
    fake.addPref(CAROL, alpha)
    fake.addPref(DAVE, alpha)
    fake.addPref(EVE, beta)
    fake.addPref(FRANK, beta)
    fake.addPref(ZOE, alpha)  # ZOE 偏好里指向 alpha，但不是成员

    fake.addRoom(1, "428915")
    fake.addRoom(2, "528915")
    fake.addRoom(3, "628915")

    # 1) alpha 的双扣场：ALICE 头名，EVE 是客队
    fake.addGame(101, alpha, 1, "shuangkou")
    fake.addPlayer(101, 0, ALICE, team=0, total=8, wins=3, rank=1)
    fake.addPlayer(101, 1, BOB, team=1, total=5, wins=1, rank=3)
    fake.addPlayer(101, 2, CAROL, team=0, total=7, wins=2, rank=2)
    fake.addPlayer(101, 3, EVE, team=1, guest=True, total=4, wins=0, rank=4)
    fake.addRound(101, 1, level=2, trump="S", winnerTeam=0, winnerSeat=0,
                  delta=[1, 0, 1, 0], detail={"score_unit": "level", "summary": "庄家上台"})
    # 第 2 局的事件日志故意乱序落库：回放必须按 seq 重排
    fake.addRound(101, 2, level=3, trump="H", winnerTeam=0, winnerSeat=2,
                  delta=[2, 0, 2, 0], detail={"score_unit": "level", "summary": "双扣"},
                  events=[
                      {"seq": 3, "seat": 1, "action": "play", "cards": ["H5#0"], "ts": 1792900003},
                      {"seq": 1, "seat": 0, "action": "deal", "cards": [], "ts": 1792900001},
                      {"seq": 2, "seat": 0, "action": "play", "cards": ["S7#0"], "ts": 1792900002},
                  ])

    # 2) alpha 的拱猪场：BOB 分最低（rank 1）
    fake.addGame(102, alpha, 2, "gongzhu")
    fake.addPlayer(102, 0, BOB, total=-40, wins=2, rank=1)
    fake.addPlayer(102, 1, ALICE, total=120, wins=0, rank=4)
    fake.addPlayer(102, 2, CAROL, total=30, wins=1, rank=2)
    fake.addPlayer(102, 3, DAVE, total=60, wins=0, rank=3)
    fake.addRound(102, 1, level=0, winnerSeat=0, delta=[-40, -20, 10, 50],
                  detail={"score_unit": "point", "summary": "一局"})

    # 3) beta 的掼蛋场（ALICE 无关）
    fake.addGame(103, beta, 3, "guandan")
    fake.addPlayer(103, 0, EVE, team=0, total=6, wins=2, rank=1)
    fake.addPlayer(103, 1, FRANK, team=1, total=3, wins=0, rank=3)

    # 4) alpha 的中断场（ABORTED：出现在我的场次，不进统计与排行）
    fake.addGame(104, alpha, 1, "shuangkou", status="ABORTED", ended="")
    fake.addPlayer(104, 0, ALICE, team=0, total=2, wins=0, rank=0)

    # 5) gamma 的拱猪场（验证 points 排序口径）
    fake.addGame(105, gamma, 2, "gongzhu")
    fake.addPlayer(105, 0, ALICE, total=-10, wins=1, rank=1)
    fake.addPlayer(105, 1, BOB, total=0, wins=0, rank=2)
    fake.addRound(105, 1, winnerSeat=0, delta=[-10, 10, 0, 0],
                  detail={"score_unit": "point"})

    # 6) 老场次：有快照但缺事件日志（replay_available=false）
    fake.addGame(106, alpha, 1, "shuangkou", started="20261101090000", ended="20261101100000")
    fake.addPlayer(106, 0, ALICE, team=0, total=4, wins=1, rank=1)
    fake.addPlayer(106, 1, BOB, team=1, total=3, wins=0, rank=2)
    fake.addRound(106, 1, level=2, winnerTeam=1, winnerSeat=1, delta=[0, 1, 0, 1],
                  detail={"score_unit": "level"}, events=[])

    for name in MYSQL_COMMON_PATCHES:
        monkeypatch.setattr(mysqlCommon, name, getattr(fake, name))
    yield fake


@pytest.fixture
def api(store):
    from fastapi.testclient import TestClient

    from main.app import app

    with TestClient(app) as client:
        yield client


def _headers(loginID: str, role: str = "member") -> dict:
    return {"Authorization": f"Bearer {create_access_token(loginID, role)}"}


# ================================================================ 我的场次


def test_my_games_include_guest_games_across_groups(api, store):
    """我的场次跨群返回，客队场次标 `is_guest`，并带上房号与玩法族名。"""
    response = api.get("/api/history/games", headers=_headers(EVE))
    assert response.status_code == 200, response.text
    games = response.json()["games"]
    ids = [item["rec_id"] for item in games]
    assert ids == [103, 101]  # 自己群的场 + alpha 的客队场
    guest = next(item for item in games if item["rec_id"] == 101)
    assert guest["is_guest"] is True
    assert guest["is_mine"] is True
    assert guest["group_code"] == "alpha"
    assert guest["rule_family_name"] == "升级(双扣)"
    assert guest["room_code"] == "428915"
    assert guest["round_count"] == 2
    assert guest["my_rank"] == 4


def test_my_games_exclude_other_peoples_and_aborted_is_visible(api):
    games = api.get("/api/history/games", headers=_headers(ALICE)).json()["games"]
    ids = [item["rec_id"] for item in games]
    assert 103 not in ids  # beta 的场次与 ALICE 无关
    aborted = next(item for item in games if item["rec_id"] == 104)
    assert aborted["game_status"] == "ABORTED"
    assert aborted["ended_at"] == ""


def test_pagination_before_id_has_no_duplicates(api, store):
    seen: list[int] = []
    beforeID = 0
    for _ in range(5):
        query = "/api/history/games?limit=2" + (f"&before_id={beforeID}" if beforeID else "")
        page = api.get(query, headers=_headers(ALICE)).json()["games"]
        if not page:
            break
        seen.extend(item["rec_id"] for item in page)
        beforeID = page[-1]["rec_id"]
    assert seen == [106, 105, 104, 102, 101]
    assert len(seen) == len(set(seen))


def test_limit_defaults_to_30_and_clamps_to_100(api, store):
    store.resetCalls()
    api.get("/api/history/games", headers=_headers(ALICE))
    assert store.limits[-1] == 30

    store.resetCalls()
    api.get("/api/history/games?limit=500", headers=_headers(ALICE))
    assert store.limits[-1] == 100

    store.resetCalls()
    api.get("/api/history/games?limit=0", headers=_headers(ALICE))
    assert store.limits[-1] == 30


def test_group_scope_requires_membership(api):
    memberView = api.get(
        "/api/history/games?scope=group&group_code=alpha", headers=_headers(BOB)
    )
    assert memberView.status_code == 200
    assert memberView.json()["scope"] == "group"
    assert {item["rec_id"] for item in memberView.json()["games"]} >= {101, 102, 104}

    guestView = api.get(
        "/api/history/games?scope=group&group_code=alpha", headers=_headers(EVE)
    )
    assert guestView.status_code == 403
    assert guestView.json()["code"] == "HISTORY_FORBIDDEN"

    badScope = api.get("/api/history/games?scope=everyone", headers=_headers(ALICE))
    assert badScope.status_code == 400
    assert badScope.json()["code"] == "BAD_REQUEST"


def test_group_scope_marks_non_participant_games_as_not_mine(api):
    games = api.get(
        "/api/history/games?scope=group&group_code=alpha", headers=_headers(DAVE)
    ).json()["games"]
    byID = {item["rec_id"]: item for item in games}
    assert byID[101]["is_mine"] is False
    assert byID[101]["my_rank"] == 0


# ================================================================ 权限矩阵


def test_detail_permission_matrix(api):
    # 参与者本人
    ok = api.get("/api/history/games/101", headers=_headers(ALICE))
    assert ok.status_code == 200
    assert ok.json()["game"]["rec_id"] == 101
    # 同群但不是参与者 → 403（S12 验收：非参与者看详情 403）
    forbidden = api.get("/api/history/games/101", headers=_headers(DAVE))
    assert forbidden.status_code == 403
    assert forbidden.json()["code"] == "HISTORY_FORBIDDEN"
    # 客队本人可以看自己参与的场
    guest = api.get("/api/history/games/101", headers=_headers(EVE))
    assert guest.status_code == 200
    assert guest.json()["game"]["is_guest"] is True
    # 群外第三方
    outsider = api.get("/api/history/games/101", headers=_headers(ZOE))
    assert outsider.status_code == 403
    # 场次不存在
    missing = api.get("/api/history/games/999", headers=_headers(ALICE))
    assert missing.status_code == 404
    assert missing.json()["code"] == "HISTORY_GAME_NOT_FOUND"
    # 未登录
    assert api.get("/api/history/games/101").status_code == 401


def test_ranking_permission_matrix(api):
    ok = api.get("/api/history/ranking?group_code=alpha", headers=_headers(BOB))
    assert ok.status_code == 200
    # 客队（非成员）→ HISTORY_FORBIDDEN
    guest = api.get("/api/history/ranking?group_code=alpha", headers=_headers(EVE))
    assert guest.status_code == 403
    assert guest.json()["code"] == "HISTORY_FORBIDDEN"
    # 群外第三方
    outsider = api.get("/api/history/ranking?group_code=alpha", headers=_headers(ZOE))
    assert outsider.status_code == 403
    # 群编码不存在
    unknown = api.get("/api/history/ranking?group_code=nope", headers=_headers(ALICE))
    assert unknown.status_code == 403
    assert unknown.json()["code"] == "HISTORY_FORBIDDEN"


# ================================================================ 群排行


def test_ranking_excludes_guests_and_orders_by_win_rate(api):
    body = api.get("/api/history/ranking?group_code=alpha", headers=_headers(ALICE)).json()
    assert body["rule_family_code"] == "shuangkou"
    assert body["sort_mode"] == "winrate"
    loginIDs = [row["login_id"] for row in body["ranking"]]
    assert EVE not in loginIDs  # 客队不进榜
    assert ZOE not in loginIDs
    # ALICE 2 胜/2 场 = 100%；BOB、CAROL 各 0 胜（104 是 ABORTED，104 不参与）
    assert loginIDs[0] == ALICE
    assert [row["rank"] for row in body["ranking"]] == list(range(1, len(loginIDs) + 1))
    assert body["ranking"][0]["is_me"] is True
    assert body["ranking"][0]["win_rate"] == 1.0


def test_ranking_gongzhu_orders_by_points_descending(api):
    body = api.get("/api/history/ranking?group_code=gamma", headers=_headers(ALICE)).json()
    assert body["rule_family_code"] == "gongzhu"
    assert body["sort_mode"] == "points"
    totals = [row["total_score"] for row in body["ranking"]]
    assert totals == sorted(totals, reverse=True)  # 分高者优：累计分降序（07 §2.11）
    assert body["ranking"][0]["login_id"] == BOB


# ================================================================ 个人统计


def test_my_stats_only_counts_me_and_finished_games(api, store):
    body = api.get("/api/history/stats?group_code=alpha", headers=_headers(ALICE)).json()
    families = {item["rule_family_code"]: item for item in body["families"]}
    assert families["shuangkou"]["games"] == 2  # 101 + 106（104 是 ABORTED）
    assert families["gongzhu"]["games"] == 2  # 102（alpha）+ 105（gamma）
    assert body["my_games"] == 4
    assert body["my_wins"] == 3  # 101、105、106 均为头名；102 ALICE 垫底
    assert body["group_games"] == 3  # alpha 的 FINISHED：101、102、106
    assert body["recent_win"] == "2026-12-12"


def test_guest_stats_do_not_leak_group_game_count(api):
    body = api.get("/api/history/stats?group_code=alpha", headers=_headers(EVE)).json()
    assert body["group_games"] == 0
    assert body["my_games"] == 2  # beta 的掼蛋 + 客队那场双扣
    assert body["my_wins"] == 1


# ================================================================ 详情与 SQL 次数


def test_detail_returns_snapshot_rounds_and_cursors(api):
    body = api.get("/api/history/games/101", headers=_headers(ALICE)).json()
    assert body["rule_snapshot"]["snapshotVersion"] == 1
    assert body["snapshot_summary"]["template_id"] == 1
    assert [row["round_no"] for row in body["rounds"]] == [1, 2]
    assert body["rounds"][1]["score_delta"] == [2, 0, 2, 0]
    assert body["rounds"][1]["score_unit"] == "level"
    assert body["replay"]["available"] is True
    assert body["replay"]["rounds"][0]["round_no"] == 1
    assert [player["seat"] for player in body["players"]] == [0, 1, 2, 3]
    mine = next(player for player in body["players"] if player["is_me"])
    assert mine["login_id"] == ALICE
    assert mine["final_rank"] == 1


def test_detail_query_count_is_constant(api, store):
    """列表与详情都不做 N+1：场次/局/座位查询次数与场次数无关。"""
    base = {
        "query_pk_game_by_id": 1,
        "query_pk_room_by_id": 1,
        "query_pk_group_by_id": 1,
        "query_pk_game_round_list": 1,
        "query_pk_game_player_by_game": 2,  # 权限判定 + 参与者列表
        "query_pk_game_round_by_no": 0,
        "query_pk_game_list_by_login": 0,
    }
    for gameID in (101, 102, 106):
        store.resetCalls()
        assert api.get(f"/api/history/games/{gameID}", headers=_headers(ALICE)).status_code == 200
        for name, expected in base.items():
            assert store.count(name) == expected, (gameID, name, store.calls)

    store.resetCalls()
    api.get("/api/history/games?scope=group&group_code=alpha", headers=_headers(ALICE))
    assert store.count("query_pk_group_game_list") == 1
    assert store.count("query_pk_game_list_by_login") == 0
    assert store.count("query_pk_game_player_by_game") == 0

    store.resetCalls()
    api.get("/api/history/games", headers=_headers(ALICE))
    assert store.count("query_pk_game_list_by_login") == 1
    assert store.count("query_pk_group_game_list") == 0


# ================================================================ 回放


def test_replay_sorts_by_seq_and_supports_from_seq(api):
    response = api.get("/api/history/games/101/rounds/2/events", headers=_headers(ALICE))
    assert response.status_code == 200
    events = response.json()["events"]
    assert [item["seq"] for item in events] == [1, 2, 3]
    for item in events:
        assert set(item) == {"seq", "seat", "action", "cards", "declaredWild", "ts"}
    assert events[0]["action"] == "deal"
    assert events[1]["cards"] == ["S7#0"]

    tail = api.get(
        "/api/history/games/101/rounds/2/events?from_seq=2", headers=_headers(ALICE)
    ).json()
    assert [item["seq"] for item in tail["events"]] == [3]


def test_replay_is_deterministic(api):
    first = api.get("/api/history/games/101/rounds/1/events", headers=_headers(ALICE)).json()
    second = api.get("/api/history/games/101/rounds/1/events", headers=_headers(ALICE)).json()
    assert first == second


def test_replay_permissions_and_missing_round(api):
    forbidden = api.get("/api/history/games/101/rounds/1/events", headers=_headers(DAVE))
    assert forbidden.status_code == 403
    missing = api.get("/api/history/games/101/rounds/9/events", headers=_headers(ALICE))
    assert missing.status_code == 404
    assert missing.json()["code"] == "HISTORY_GAME_NOT_FOUND"
    assert api.get("/api/history/games/101/rounds/1/events").status_code == 401


def test_old_game_without_events_reports_no_replay(api):
    body = api.get("/api/history/games/106/rounds/1/events", headers=_headers(ALICE)).json()
    assert body["replay_available"] is False
    assert body["events"] == []
    detail = api.get("/api/history/games/106", headers=_headers(ALICE)).json()
    assert detail["rounds"][0]["replay_available"] is False
    assert detail["replay"]["available"] is False


def test_replay_unavailable_without_seed(api, store):
    store.games[101]["seed"] = "0"
    body = api.get("/api/history/games/101/rounds/1/events", headers=_headers(ALICE)).json()
    assert body["replay_available"] is False
    assert body["events"] == []


def test_replay_unavailable_with_unknown_snapshot_version(api, store):
    store.games[101]["ruleSnapshot"]["snapshotVersion"] = 99
    body = api.get("/api/history/games/101/rounds/1/events", headers=_headers(ALICE)).json()
    assert body["replay_available"] is False
    assert body["events"] == []


# ================================================================ 三族一致性（真实引擎结算）


class _FakeConn:
    def __init__(self) -> None:
        self.messages: list[dict] = []

    async def send_json(self, message: dict) -> None:
        self.messages.append(message)


class _Recorder:
    """把 `realtime/persist.py` 的写入换成记录器，拿到引擎真实结算与座位累计。"""

    def __init__(self, monkeypatch) -> None:
        self.rounds: list[tuple] = []
        self.players: list[list[dict]] = []
        monkeypatch.setattr(persist, "start_game", lambda *a, **k: 900)
        monkeypatch.setattr(persist, "mark_room_playing", lambda *a, **k: 1)
        monkeypatch.setattr(persist, "save_round", self._round)
        monkeypatch.setattr(persist, "save_player_totals", self._players)
        monkeypatch.setattr(persist, "update_game_state", lambda *a, **k: 1)
        monkeypatch.setattr(persist, "finish_game", lambda *a, **k: 1)
        monkeypatch.setattr(persist, "close_room", lambda *a, **k: 1)

    def _round(self, gameID, groupID, settlement, events):
        self.rounds.append((settlement, events))
        return 1

    def _players(self, gameID, groupID, players):
        self.players.append(players)
        return len(players)


def _actor(familyCode: str, snapshot: dict) -> RoomActor:
    actor = RoomActor(
        room_id=91,
        room_code="428915",
        room_name="S12 战绩测试",
        host_login_id="u0",
        group_id=1,
        group_code="alpha",
        group_name="周末牌局",
        rule_family_code=familyCode,
        rule_family_name=familyCode,
        template_id=1,
        template_name=f"{familyCode}·测试",
        rule_snapshot=snapshot,
    )
    for seat in range(4):
        loginID = f"u{seat}"
        actor.remember(loginID, f"玩家{seat}")
        actor.takeSeat(loginID, seat)
        actor.ready.add(loginID)
        actor.attach(loginID, _FakeConn())
    return actor


async def _action(actor: RoomActor, seat: int, action: str, cards) -> None:
    await actor.handle(
        f"u{seat}",
        {"type": "game.action", "data": {"action": action, "cards": list(cards or [])}},
    )


async def _playShuangkou(actor: RoomActor, maxSteps: int = 800) -> None:
    """升级(双扣)：BID 取第一个带牌的合法项，BOTTOM 埋前 N 张，其余正常出牌。"""
    while actor.status == "playing":
        maxSteps -= 1
        assert maxSteps > 0, "一局不应该超过 4×25 手 + 亮主/扣底"
        phase = actor.engine.phase
        if phase == "BID":
            seat = actor.engine.round.bidding.pendingSeats()[0]
            options = actor.engine.legal_actions(seat)["actions"]
            pick = next((item for item in options if item["cards"]), options[-1])
        elif phase == "BOTTOM":
            seat = actor.engine.currentTurn()
            size = actor.engine.round.bottom_size
            hand = sorted(actor.engine.round.hands[seat], key=lambda card: (card.rank, card.id))
            pick = {"action": "bury_bottom", "cards": [card.id for card in hand[:size]]}
        else:
            seat = actor.engine.currentTurn()
            pick = {"action": "play", "cards": actor.engine.legal_actions(seat)["actions"][0]["cards"]}
        await _action(actor, seat, pick["action"], pick.get("cards"))


async def _playGongzhu(actor: RoomActor, maxSteps: int = 500) -> None:
    """拱猪：亮牌窗口按最小动作（不出牌），其余一律出第一组合法牌。"""
    while actor.status == "playing":
        maxSteps -= 1
        assert maxSteps > 0, "一局不应该超过 4×26 步"
        seat = actor.engine.currentTurn()
        options = actor.engine.legal_actions(seat)["actions"]
        pick = next((item for item in options if item["action"] == "play"), None)
        assert pick is not None, f"座位 {seat} 没有合法出牌"
        await _action(actor, seat, pick["action"], pick.get("cards"))


async def _playGuandan(actor: RoomActor, maxSteps: int = 1200) -> None:
    """掼蛋：优先出牌，其次过/贡牌/还贡。"""
    while actor.status == "playing":
        maxSteps -= 1
        assert maxSteps > 0, "一局不应该超过 4×27 手 + 贡牌"
        seat = actor.engine.currentTurn()
        actions = actor.engine.legal_actions(seat)["actions"]
        assert actions, f"座位 {seat} 没有合法动作（phase={actor.engine.phase}）"
        pick = next((item for item in actions if item["action"] == "play"), None)
        if pick is None:
            pick = next(
                item for item in actions if item["action"] in ("pass", "tribute", "return_tribute")
            )
        await _action(actor, seat, pick["action"], pick.get("cards"))


FAMILY_FIXTURES = {
    "shuangkou": (shuangkouFixture.snapshotOf, _playShuangkou),
    "gongzhu": (gongzhuFixture.snapshotOf, _playGongzhu),
    "guandan": (guandanFixture.snapshotOf, _playGuandan),
}


@pytest.mark.parametrize("familyCode", ["shuangkou", "gongzhu", "guandan"])
def test_round_scores_match_player_totals_for_each_family(api, store, monkeypatch, familyCode):
    """详情逐局得分与 `pk_game_player` 累计一致：三族各取一次真实引擎结算。"""
    snapshotOf, player = FAMILY_FIXTURES[familyCode]
    recorder = _Recorder(monkeypatch)
    actor = _actor(familyCode, snapshotOf())

    async def run() -> None:
        await actor.handle("u0", {"type": "game.start", "data": {}})
        await player(actor)

    asyncio.run(run())

    assert recorder.rounds, "引擎必须产出一次局结算"
    settlement, events = recorder.rounds[-1]
    playerRows = recorder.players[-1]
    assert events and all(set(item) == {"seq", "seat", "action", "cards", "ts"} for item in events)

    gameID = 900
    for loginID in ("u0", "u1", "u2", "u3"):
        store.addUser(loginID)
    store.addRoom(90, "428915")
    store.addGame(
        gameID, 1, 90, familyCode,
        snapshot=snapshotOf(), seed=42,
        started="20261212193000", ended="20261212210000",
    )
    for row in playerRows:
        store.addPlayer(
            gameID, row["seat"], row["login_id"],
            team=row["team_no"], guest=row["guest_flag"],
            total=row["total_score"], wins=row["win_count"], rank=row["final_rank"],
            displayName=row["display_name"],
        )
    store.addRound(
        gameID, settlement["round_no"],
        dealer=settlement["detail"].get("dealer_seat", 0),
        level=settlement["detail"].get("level_no", 0),
        trump=settlement["detail"].get("trump_suit"),
        winnerTeam=settlement.get("winner_team_no", 0),
        winnerSeat=settlement.get("winner_seat", 0),
        delta=settlement["score_delta"],
        detail=settlement["detail"],
        events=events,
    )

    detail = api.get(f"/api/history/games/{gameID}", headers=_headers("u0")).json()
    roundRow = detail["rounds"][0]
    assert roundRow["score_delta"] == list(settlement["score_delta"])
    assert roundRow["score_unit"] == settlement["score_unit"]

    players = {item["seat"]: item for item in detail["players"]}
    for row in playerRows:
        assert players[row["seat"]]["total_score"] == row["total_score"]
        assert players[row["seat"]]["final_rank"] == row["final_rank"]
        assert players[row["seat"]]["win_count"] == row["win_count"]

    if familyCode == "gongzhu":
        # 拱猪的 score_delta 是分数变化：单局累加必须等于座位累计分
        for seat in range(4):
            assert roundRow["score_delta"][seat] == players[seat]["total_score"]

    # 回放与落库事件逐条一致（按 seq 顺序）
    replay = api.get(
        f"/api/history/games/{gameID}/rounds/{settlement['round_no']}/events",
        headers=_headers("u0"),
    ).json()
    assert replay["replay_available"] is True
    ordered = sorted(events, key=lambda event: event["seq"])
    assert [item["seq"] for item in replay["events"]] == [event["seq"] for event in ordered]
    assert [item["cards"] for item in replay["events"]] == [event["cards"] for event in ordered]
    assert [item["action"] for item in replay["events"]] == [event["action"] for event in ordered]


def test_replay_does_not_offer_write_entries(api):
    """回放端点只读：GET 之外没有登记任何方法，且响应里没有动作字段。"""
    from main.app import app

    paths = {
        route.path: sorted(getattr(route, "methods", []) or [])
        for route in app.routes
        if getattr(route, "path", "").startswith("/api/history")
    }
    for path, methods in paths.items():
        assert methods == ["GET"], path.replace("/api/history", "")

    body = api.get("/api/history/games/101/rounds/1/events", headers=_headers(ALICE)).json()
    assert "legal" not in body
    for event in body["events"]:
        assert "legal" not in event
