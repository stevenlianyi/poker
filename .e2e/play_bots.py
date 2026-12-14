"""S9 联调：用 N 个 WS 机器人占座并按服务端 legal 出牌（浏览器可同时占一个座位）。

用法：
    python .e2e/play_bots.py --room 832518 --players 3          # 3 个机器人（座位 1-3）
    python .e2e/play_bots.py --room 832518 --players 4 --host   # 纯机器人整场（1 号当房主）
    python .e2e/play_bots.py --room 832518 --players 3 --spectator

口径：机器人只做两件事——把 `legal.actions` 里的第一个出牌动作原样发回去、
轮到自己时按服务端给的 `seat.ready` 准备；不推断任何规则。
"""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import sys
import time

import websockets

BASE_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
STATE_PATH = os.environ.get("POKER_STATE", os.path.join(os.path.dirname(__file__), "state.json"))
WS = os.environ.get("POKER_WS", "ws://127.0.0.1:8010/ws")

RESYNC_MS = 120
ACT_EVENTS = {
    "event.turn_changed",
    "event.phase_changed",
    "event.played",
    "event.trick_settled",
    "event.dealt",
    "event.game_started",
    "event.revealed",
    "event.reveal_closed",
    "event.round_settled",
    "event.seat_changed",
    "event.ready_changed",
}


def envelope(msg_type: str, data: dict | None = None) -> str:
    return json.dumps({"v": 1, "type": msg_type, "data": data or {}}, ensure_ascii=False)


class Bot:
    def __init__(self, login: str, token: str, room: str, is_host: bool = False, spectator: bool = False, pace: float = 0.0):
        self.login = login
        self.token = token
        self.room = room
        self.is_host = is_host
        self.spectator = spectator
        self.pace = pace
        self.ws = None
        self.seat: int | None = None
        self.snapshot: dict | None = None
        self.actKey = ""
        self.lastResync = 0.0
        self.played = 0
        self.revealed = 0
        self.errors: list[str] = []
        self.done = False
        self.final: dict | None = None

    # ---------------------------------------------------------------- 连接

    async def run(self) -> None:
        url = f"{WS}?token={self.token}&code={self.room}"
        async with websockets.connect(url, ping_interval=None, max_size=8 * 1024 * 1024) as ws:
            self.ws = ws
            ticker = asyncio.create_task(self._ticker())
            try:
                async for raw in ws:
                    self._onMessage(json.loads(raw))
                    if self.done:
                        break
            except websockets.ConnectionClosed:
                pass
            finally:
                ticker.cancel()

    async def _ticker(self) -> None:
        """定期取整包快照：`state.resync` 不带 last_seq → 服务端回最新状态。"""
        while not self.done:
            await asyncio.sleep(RESYNC_MS / 1000)
            if self.ws is None:
                continue
            try:
                await self.ws.send(envelope("state.resync", {}))
            except Exception:  # noqa: BLE001 连接已关就退出
                return

    def _onMessage(self, msg: dict) -> None:
        msgType = str(msg.get("type") or "")
        data = msg.get("data") or {}
        if msgType == "room.welcome":
            self.seat = data.get("self_seat")
            return
        if msgType == "state.snapshot":
            self.snapshot = data
            if self.seat is None and data.get("self_seat") is not None:
                self.seat = data.get("self_seat")
            self._maybeAct()
            return
        if msgType == "error":
            code = str(data.get("code") or "")
            if code not in ("NOT_YOUR_TURN", "SEAT_TAKEN", "PLAYING"):
                self.errors.append(f"{code}: {data.get('message')}")
            return
        if msgType == "event.game_finished":
            self.final = data
            return
        if msgType == "event.room_closed":
            self.done = True
            return
        if msgType == "event.round_settled":
            detail = data.get("detail") or {}
            print(
                f"[{self.login}] 第 {data.get('round_no')} 局结算 "
                f"delta={data.get('score_delta')} totals={detail.get('totals')} "
                f"match_over={data.get('match_over')}",
                flush=True,
            )
            self._maybeAct()
            return
        # 事件到达即尝试行动，避免只靠 120ms 全量 resync 拖慢长局；actKey 去重。
        if msgType in ACT_EVENTS and self.snapshot is not None:
            self._maybeAct()

    # ---------------------------------------------------------------- 行动

    def _maybeAct(self) -> None:
        snap = self.snapshot
        if not snap or self.ws is None:
            return
        status = str(snap.get("status") or "")
        if status in ("finished", "closed"):
            self.done = True
            return
        if self.spectator:
            self._spectate(snap)
            return
        seat = snap.get("self_seat")
        if seat is None:
            return
        seats = snap.get("seats") or []
        mine = seats[seat] if seat < len(seats) else {}

        if status == "waiting":
            if mine.get("occupied") and not mine.get("ready"):
                self._send("seat.ready", {"ready": True})
                return
            if self.is_host and self._allReady(seats):
                self._send("game.start", {})
            return

        if status == "settled":
            if self.is_host:
                self._send("game.next", {})
            return

        if status != "playing":
            return

        phase = str(snap.get("phase") or "")
        turn = snap.get("turn")
        actions = (snap.get("legal") or {}).get("actions") or []
        plays = [item for item in actions if item.get("action") == "play"]
        reveals = [item for item in actions if item.get("action") == "reveal"]
        trick = snap.get("trick") or {}
        key = f"{snap.get('round_no')}:{trick.get('trick_no')}:{len(trick.get('plays') or [])}:{phase}:{turn}"
        if key == self.actKey:
            return

        # 每局第一轮只让 2 号机器人亮一张，制造亮牌事件（其余机器人不亮）
        if phase == "reveal" and turn == seat and self.login.endswith("002") and reveals:
            revealKey = f"reveal:{snap.get('round_no')}"
            if self.actKey != revealKey and reveals:
                self.actKey = revealKey
                pick = reveals[0]
                self.revealed += 1
                self._send("game.action", {"action": "reveal", "mode": pick.get("mode"), "cards": pick.get("cards")})
                return

        # 非出牌阶段兜底：升级亮主/扣底、掼蛋进贡/还贡。机器人只回传服务端给的
        # 合法动作原样（扣底的 cards 为空时按 count 从自己手牌取前 N 张）。
        if turn == seat and not plays:
            # 掼蛋跟牌可过：没有任何出牌动作时按服务端给的「过」推进（仍不自造规则）
            if any(item.get("action") == "pass" for item in actions):
                passKey = f"pass:{snap.get('round_no')}:{trick.get('trick_no')}:{len(trick.get('plays') or [])}"
                if self.actKey != passKey:
                    self.actKey = passKey
                    self._send("game.action", {"action": "pass", "cards": []})
                    return
            special = next(
                (
                    item
                    for item in actions
                    if item.get("action") in ("reveal_trump", "counter_trump", "bury_bottom", "tribute", "return_tribute")
                ),
                None,
            )
            if special is not None:
                actionID = str(special.get("action") or "")
                cards = [str(card) for card in (special.get("cards") or [])]
                if actionID == "bury_bottom" and not cards:
                    cards = [str(card) for card in (snap.get("hand") or [])][: int(special.get("count") or 0)]
                actKey = f"act:{snap.get('round_no')}:{phase}:{actionID}:{len(cards)}"
                if self.actKey != actKey:
                    self.actKey = actKey
                    self._send(
                        "game.action",
                        {"action": actionID, "cards": cards, "mode": special.get("mode")},
                    )
                    return

        if plays and turn == seat:
            self.actKey = key
            self.played += 1
            self._send("game.action", {"action": "play", "cards": plays[0].get("cards")})

    def _spectate(self, snap: dict) -> None:
        """观战：跟 0 号座位，验证手牌可见 / legal 为空。"""
        spectate = snap.get("spectate")
        if not spectate:
            self._send("spectate.target", {"seat": 0})
            return
        legal = (snap.get("legal") or {}).get("actions") or []
        hand = snap.get("hand") or []
        if hand and not self._spectated:
            self._spectated = True
            print(
                f"[观战] target={spectate.get('target_seat')} hand={len(hand)} 张 "
                f"legal={len(legal)} 条 phase={snap.get('phase')} round={snap.get('round_no')} "
                f"前 3 张={hand[:3]}",
                flush=True,
            )

    _spectated = False

    @staticmethod
    def _allReady(seats: list) -> bool:
        occupied = [item for item in seats if item.get("occupied")]
        return len(occupied) == 4 and all(item.get("ready") for item in occupied)

    def _send(self, msgType: str, data: dict | None = None) -> None:
        if self.ws is None:
            return
        if self.pace > 0:
            asyncio.create_task(self._sendLater(msgType, data))
            return
        asyncio.create_task(self._safeSend(msgType, data))

    async def _sendLater(self, msgType: str, data: dict | None) -> None:
        """放慢节奏：等 pace 秒再发，方便人眼看牌桌 / 截图。"""
        await asyncio.sleep(self.pace)
        await self._safeSend(msgType, data)

    async def _safeSend(self, msgType: str, data: dict | None) -> None:
        try:
            await self.ws.send(envelope(msgType, data))
        except Exception as error:  # noqa: BLE001
            self.errors.append(f"send {msgType}: {error}")


async def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--room", required=True)
    parser.add_argument("--players", type=int, default=3)
    parser.add_argument("--host", action="store_true", help="1 号机器人当房主（纯机器人整场）")
    parser.add_argument("--spectator", action="store_true")
    parser.add_argument("--spectator-delay", type=float, default=0.0, help="观战连接延迟秒数（等 4 座坐满）")
    parser.add_argument("--offset", type=int, default=0, help="从第几个账号开始占座（浏览器占 0 号时传 1）")
    parser.add_argument("--timeout", type=int, default=600)
    parser.add_argument("--pace", type=float, default=0.0, help="每次动作前等待秒数（放慢节奏，便于观察/截图）")
    args = parser.parse_args()

    with open(STATE_PATH, encoding="utf-8") as handle:
        state = json.load(handle)
    tokens = state["tokens"]
    logins = state["users"]

    bots: list[Bot] = []
    for index in range(args.players):
        login = logins[args.offset + index]
        bots.append(Bot(login, tokens[login], args.room, is_host=args.host and index == 0, pace=args.pace))
    spectator: Bot | None = None
    if args.spectator:
        spectator = Bot(logins[-1], tokens[logins[-1]], args.room, spectator=True)

    tasks = [asyncio.create_task(bot.run()) for bot in bots]
    if spectator is not None:

        async def startSpectator() -> None:
            await asyncio.sleep(args.spectator_delay)
            await spectator.run()

        tasks.append(asyncio.create_task(startSpectator()))
        bots.append(spectator)
    started = time.time()
    try:
        while time.time() - started < args.timeout:
            await asyncio.sleep(1)
            if all(bot.done for bot in bots):
                break
            if any(bot.final for bot in bots):
                await asyncio.sleep(1.5)
                break
    finally:
        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)

    final = next((bot.final for bot in bots if bot.final), None)
    summary = {
        "room": args.room,
        "bots": [
            {"login": bot.login, "seat": bot.seat, "played": bot.played, "revealed": bot.revealed, "errors": bot.errors[:5]}
            for bot in bots
        ],
        "finished": bool(final),
        "scores": (final or {}).get("scores"),
        "reason": (final or {}).get("reason"),
        "elapsed": round(time.time() - started, 1),
    }
    print(json.dumps(summary, ensure_ascii=False, indent=2), flush=True)
    return 0 if final else 1


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
