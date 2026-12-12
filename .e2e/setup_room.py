"""S9 联调：签发 JWT、建一个拱猪群模板、开一张牌桌，把参数写到 .e2e/state.json。

    python .e2e/setup_room.py                          # 默认：目标 300 分 / 最多 4 局
    python .e2e/setup_room.py --target-score 0 --round-limit 4 --template-name 拱猪·长局联调
"""

import argparse
import json
import os
import sys
import urllib.error
import urllib.request

BASE_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
SRC_DIR = os.path.join(BASE_DIR, "code", "backend", "src")
sys.path.insert(0, SRC_DIR)
os.chdir(SRC_DIR)

from dotenv import load_dotenv  # noqa: E402

load_dotenv(os.path.join(SRC_DIR, ".env"))

from common.securityCommon import create_access_token  # noqa: E402

API = "http://127.0.0.1:8010/api"
GROUP_CODE = "pokertest"
USERS = ["13800000001", "13800000002", "13800000003", "13800000004", "13800000005"]

CONFIG = {
    "decks": 2,
    "players": 4,
    "allow_dim_reveal": True,
    "target_score": 300,
    "round_limit": 4,
    "team_mode": "solo",
    "reveal_rate_mode": "standard",
    "pair_vs_non_pair_mode": "diamondStrong",
    "color_restricted_discard": False,
    "turn_timeout": {"enabled": False, "seconds": 0},
}


def call(method: str, path: str, token: str, body=None):
    data = json.dumps(body).encode("utf-8") if body is not None else None
    request = urllib.request.Request(API + path, data=data, method=method)
    request.add_header("Content-Type", "application/json")
    request.add_header("Authorization", f"Bearer {token}")
    try:
        with urllib.request.urlopen(request, timeout=20) as response:
            return json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as error:
        text = error.read().decode("utf-8")
        raise SystemExit(f"{method} {path} -> {error.code}: {text}")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--template-name", default="拱猪·联调 2 局")
    parser.add_argument("--target-score", type=int, default=300)
    parser.add_argument("--round-limit", type=int, default=4)
    args = parser.parse_args()
    config = dict(CONFIG, target_score=args.target_score, round_limit=args.round_limit)

    tokens = {login: create_access_token(login, "member") for login in USERS}
    host = tokens[USERS[0]]

    templates = call("GET", f"/rules/templates?group_code={GROUP_CODE}&rule_family_code=gongzhu", host)
    template_id = None
    for item in templates.get("templates", []):
        if item.get("template_name") == args.template_name:
            template_id = item["rec_id"]
            break
    if template_id is None:
        created = call(
            "POST",
            "/rules/templates",
            host,
            {
                "group_code": GROUP_CODE,
                "rule_family_code": "gongzhu",
                "template_name": args.template_name,
                "description": f"S9 联调用：目标 {args.target_score} 分 / 最多 {args.round_limit} 局",
                "config": config,
            },
        )
        template_id = created["template"]["rec_id"]

    rooms = call("GET", f"/rooms?group_code={GROUP_CODE}", host).get("rooms", [])
    room = next((item for item in rooms if item["room_status"] != "CLOSED"), None)
    if room is None:
        created_room = call(
            "POST",
            "/rooms",
            host,
            {
                "group_code": GROUP_CODE,
                "room_name": "S9 联调桌",
                "template_id": template_id,
                "guest_allow": True,
                "spectate_allow": True,
            },
        )
        room = created_room["room"]

    state = {
        "room_code": room["room_code"],
        "room_id": room["rec_id"],
        "template_id": template_id,
        "group_code": GROUP_CODE,
        "tokens": tokens,
        "users": USERS,
    }
    with open(os.path.join(os.path.dirname(__file__), "state.json"), "w", encoding="utf-8") as handle:
        json.dump(state, handle, ensure_ascii=False, indent=2)
    print(json.dumps({"room_code": room["room_code"], "room_id": room["rec_id"], "template_id": template_id}))


if __name__ == "__main__":
    main()
