"""升级(双扣) 的参数 schema 与跨字段冲突（03 §2.4、§3.1；语义见 07 §1）。

`scope="template"` 只由模板决定；`scope="room"` 允许开桌/开局覆盖（副数、出牌限时）。
`allowed` 即枚举白名单，`min`/`max` 即闭区间上下界，三者互斥使用。

参数键集合与 `capability.params` 同集合（plan/README 冻结清单 E）：本文件的
`PARAMS` 多出的只有 `scope`（内部元信息，落库前由 `publicParams()` 去掉）。
"""

from __future__ import annotations

PARAMS = (
    {
        "key": "decks",
        "type": "int",
        "default": 2,
        "allowed": [1, 2, 3, 4],
        "label": "副数",
        "scope": "room",
    },
    {
        "key": "players",
        "type": "int",
        "default": 4,
        "allowed": [4],
        "label": "人数",
        "scope": "template",
    },
    {
        "key": "level_start",
        "type": "int",
        "default": 2,
        "min": 2,
        "max": 14,
        "label": "起始级牌",
        "scope": "template",
    },
    {
        "key": "allow_counter",
        "type": "bool",
        "default": True,
        "label": "允许反主",
        "scope": "template",
    },
    {
        "key": "no_trump_enabled",
        "type": "bool",
        "default": True,
        "label": "允许亮王无主",
        "scope": "template",
    },
    {
        "key": "level_as_trump_in_no_trump",
        "type": "bool",
        "default": False,
        "label": "无主局级牌作主",
        "scope": "template",
        # 历史开关（Steven 2026-12-15 定稿）：无主局级牌恒为主牌，
        # 此键只为兼容已存模板/快照而保留，**不再影响规则**。
    },
    {
        "key": "sweep_strict",
        "type": "bool",
        "default": True,
        "label": "甩牌被管住强制改小",
        "scope": "template",
    },
    {
        "key": "max_consecutive_dealer",
        "type": "int",
        "default": 0,
        "min": 0,
        "max": 5,
        "label": "连庄上限 0为不限",
        "scope": "template",
    },
    {
        "key": "ace_must_win",
        "type": "bool",
        "default": True,
        "label": "打A须在A上赢一局",
        "scope": "template",
    },
    {
        "key": "turn_timeout",
        "type": "object",
        "default": {"enabled": False, "seconds": 0},
        "label": "出牌限时",
        "scope": "room",
    },
)

# 跨字段冲突（03 §3.2；规则语义见 07 §1.3/§1.10）。
# 无主局才谈得上「级牌作主」，关掉无主时该开关没有意义，属自相矛盾的配置。
CONFLICTS = (
    {
        "when": {"level_as_trump_in_no_trump": True},
        "requires": {"no_trump_enabled": True},
        "key": "level_as_trump_in_no_trump",
        "message": "关闭「允许亮王无主」时，不能启用「无主局级牌作主」",
    },
)
