# 好友扑克 · 规划文档索引

本目录是「好友扑克」系统的**唯一规划来源**。`docs/` 只放运行视角的系统说明（总览、开发指南、部署、运维），不承载规划决策。

> 命名：产品名 **好友扑克**（内部代号 `poker`，仓库 `gitData/poker`）。三个玩法：**升级(双扣)（别名：双抠 / 拖拉机 / 80 分）**、**拱猪（一副 / 两副）**、**掼蛋**。内部族标识仍为 `shuangkou`，仅展示名调整。

## 阅读顺序

| 顺序 | 文档 | 内容 | 状态 |
|---|---|---|---|
| 0 | [00-总体规划.md](00-总体规划.md) | 背景、目标与非目标、角色权限、功能清单、核心流程、目录规则、关键决策、里程碑、验收总则 | 草案 v0.2（2026-12-12） |
| 1 | [01-系统架构设计.md](01-系统架构设计.md) | 分层与调用方向、目录映射、账号链路、群上下文、数据访问红线、连接池、内存边界、部署拓扑、日志与健康检查 | 草案 v0.1（2026-12-12；S4 群上下文口径已回写） |
| 2 | [02-数据库设计.md](02-数据库设计.md) | `USER_BASIC` + 14 张 `pk_*` 字段定义、索引、JSON 列、生成/合并流程、种子 | 草案 v0.1（2026-12-12；S4 成员软删/群主转让口径已回写） |
| 3 | [03-规则族设计.md](03-规则族设计.md) | 三族注册（`shuangkou` / `gongzhu` / `guandan`）、capability、引擎契约、模板 schema、快照、预置模板 | 草案 v0.1（2026-12-12） |
| 4 | [04-协议设计.md](04-协议设计.md) | REST 资源与落地表、认证、WS 信封与快照、三族事件、错误码、6 位邀请码、观战与客队权限 | 已实施 v0.6（2026-12-15；U7 as-built：`event.bid_submitted`、BID 共享 deadline、快照 `bid`；v0.3.3：`legal.actions` 任选 `open`，schema v7；U9 验收通过） |
| 5 | [05. UI设计规范.md](05.%20UI设计规范.md) | 设计系统（默认配色）、页面规格、牌面规格、响应式、牌桌交互 | v0.9 已实施（2026-12-20，W0 文档+W1 前端+W2 统一验收：整理牌组合候选循环）；v0.8 及 v0.3.x 已落地 |
| 6 | [06-实施计划.md](06-实施计划.md) | S1–S15 交付物与验收、测试矩阵、发版与回滚 | v0.5（2026-12-20；新增 §18C W 批次「整理牌组合候选循环」，W0 文档、W1 前端实现、W2 统一验收完成；U 批次已完成） |
| 7 | [07-规则细则.md](07-规则细则.md) | **三个玩法的逐条规则**（牌具、牌型、比较器、计分、结算、边界、金用例）——语义唯一权威 | v0.5.1（2026-12-15；无主局级牌仍为主牌、完全缺门任选垫牌/甩牌自动改小；金用例 63 条全绿） |
| 8 | [08-音效规划.md](08-音效规划.md) | 音效键、事件触发、优先级、并发降级、资源规格与缓存（音效唯一权威） | 草案 v0.3（2026-12-14；S14A 合成音 + `voice-xiaoyi` 报牌人声已回写） |
| 9 | [step-prompts.md](step-prompts.md) | 分步实施提示语（S0–S15，含插入步骤 S14A/I0–I6/I3A/U0–U9/W0–W2；原 V1–V4 已并入 U6–U9，V0 为历史文档立项）：每步单独开一个对话，含前置、必读、任务、验收与硬约束 | v0.9（2026-12-20；W0 文档、W1 前端实现、W2 统一验收完成；U0–U9 全部完成并通过统一验收；V0 历史已完成） |

## 权威来源（禁止跨文档复制字段表）

- 表与字段：只认 `02-数据库设计.md`。
- **规则语义：只认 `07-规则细则.md`**。其他文档只引用章节号，不复述规则。
- 接口路径、字段、错误码：只认 `04-协议设计.md`。
- 视觉、牌面资源与牌桌交互展示：只认 [05. UI设计规范.md](05.%20UI设计规范.md)。
- 音效触发、优先级、降级与资源规格：只认 [08-音效规划.md](08-音效规划.md)。
- 族注册、模板 schema、能力声明：只认 `03-规则族设计.md`。

## 契约冻结清单（S0 冻结，后续步骤不得擅自改名）

> 冻结日期 2026-12-12。下列名称是**跨文档、跨前后端、跨发版**的契约：改名即为破坏性变更，必须先改本节与对应权威文档，并同步全部引用。只允许「新增」，不允许「改名」。
> `+tail7` 表示尾部七列，顺序固定：`label` / `memo` / `regID` / `regYMDHMS` / `modifyID` / `modifyYMDHMS` / `delFlag`。

### A. 表名（15 个，不一致即失败）

`USER_BASIC`、`pk_group`、`pk_group_member`、`pk_user_pref`、`pk_rule_family`、`pk_rule_template`、`pk_room`、`pk_game`、`pk_game_player`、`pk_game_round`、`pk_room_message`、`pk_audit_log`、`pk_skin`、`pk_skin_asset`、`pk_schema_version`。

前缀固定 `pk_`；族标识固定 `shuangkou` / `gongzhu` / `guandan`；邀请码正则固定 `^[1-9][0-9]{5}$`。

### B. 字段名（列名冻结，类型见 02 §3）

| 表 | 冻结列名（`+tail7` 见上注） |
| --- | --- |
| `USER_BASIC` | 见 02 §3.1，共 44 列，与 contentHub 逐列一致；**任何新增列即破坏契约** |
| `pk_group` | `recID`、`groupCode`、`groupName`、`ownerLoginID`、`defaultRuleFamilyCode`、`defaultSkinCode`、`groupStatus`、`sortOrder`、`+tail7` |
| `pk_group_member` | `recID`、`groupMemberKey`、`groupID`、`loginID`、`memberRole`、`memberStatus`、`joinedYMDHMS`、`+tail7` |
| `pk_user_pref` | `recID`、`loginID`、`lastGroupID`、`skinCode`、`soundEnabledFlag`、`soundVolume`、`chatSoundFlag`、`cardSortMode`、`+tail7` |
| `pk_rule_family` | `recID`、`ruleFamilyCode`、`ruleFamilyName`、`engineCode`、`deckSetCode`、`capabilityJson`、`ruleFamilyStatus`、`sortOrder`、`+tail7` |
| `pk_rule_template` | `recID`、`templateCode`、`groupID`、`ruleFamilyCode`、`templateName`、`description`、`configJson`、`presetFlag`、`ownerLoginID`、`activeFlag`、`sortOrder`、`+tail7` |
| `pk_room` | `recID`、`roomCode`、`groupID`、`roomName`、`hostLoginID`、`templateID`、`ruleFamilyCode`、`ruleSnapshot`、`guestAllowFlag`、`spectateAllowFlag`、`roomStatus`、`createdYMDHMS`、`closedYMDHMS`、`+tail7` |
| `pk_game` | `recID`、`groupID`、`roomID`、`ruleFamilyCode`、`ruleSnapshot`、`seed`、`teamStateJson`、`gameStatus`、`startedYMDHMS`、`endedYMDHMS`、`+tail7` |
| `pk_game_player` | `recID`、`gameSeatKey`、`gameID`、`groupID`、`seatNo`、`loginID`、`displayName`、`teamNo`、`guestFlag`、`totalScore`、`winCount`、`finalRank`、`+tail7` |
| `pk_game_round` | `recID`、`roundKey`、`gameID`、`groupID`、`roundNo`、`dealerSeat`、`levelNo`、`trumpSuit`、`winnerTeamNo`、`winnerSeat`、`scoreDeltaJson`、`detailJson`、`eventsJson`、`finishedYMDHMS`、`+tail7` |
| `pk_room_message` | `recID`、`roomID`、`groupID`、`loginID`、`messageKind`、`content`、`createdYMDHMS`、`+tail7` |
| `pk_audit_log` | `recID`、`groupID`、`operatorLoginID`、`actionCode`、`targetType`、`targetID`、`detailJson`、`clientIP`、`createdYMDHMS`、`+tail7` |
| `pk_skin` | `recID`、`skinCode`、`skinName`、`groupID`、`previewFileID`、`cardAspect`、`defaultFlag`、`skinStatus`、`sortOrder`、`ownerLoginID`、`+tail7` |
| `pk_skin_asset` | `recID`、`skinCardKey`、`skinID`、`groupID`、`cardKey`、`fileID`、`thumbFileID`、`width`、`height`、`fileSize`、`sortOrder`、`+tail7` |
| `pk_schema_version` | `recID`、`versionCode`、`description`、`appliedYMDHMS`、`+tail7` |

跨层引用的关键字段（改名即断）：`groupID`、`loginID`、`roomCode`、`ruleSnapshot`、`seed`、`eventsJson`、`detailJson`、`teamStateJson`、`capabilityJson`、`configJson`、`presetFlag`、`gameStatus`、`roomStatus`、`memberRole`、`memberStatus`、`guestFlag`、`seatNo`、`roundNo`、`levelNo`、`trumpSuit`、`cardKey`、`skinCode`、`templateCode`、`ruleFamilyCode`。

### C. 端点（43 个，方法+路径冻结；`落地表` 见 04 各表）

| 组 | 端点 |
| --- | --- |
| 认证 | `POST /api/auth/login`、`POST /api/auth/logout`、`GET /api/auth/me`、`POST /api/auth/password`、`POST /api/auth/verify-code`、`POST /api/auth/password/reset`、`GET /api/auth/options`、`GET /api/auth/server-time` |
| 群 | `GET /api/groups`、`POST /api/groups`、`GET /api/groups/{group_code}`、`PATCH /api/groups/{group_code}`、`GET /api/groups/{group_code}/members`、`POST /api/groups/{group_code}/members`、`PATCH /api/groups/{group_code}/members/{login_id}`、`DELETE /api/groups/{group_code}/members/{login_id}`、`POST /api/groups/{group_code}/transfer-owner` |
| 偏好 | `GET /api/prefs`、`PATCH /api/prefs` |
| 规则 | `GET /api/rules/families`、`GET /api/rules/templates`、`POST /api/rules/templates`、`GET /api/rules/templates/{template_id}`、`PATCH /api/rules/templates/{template_id}`、`DELETE /api/rules/templates/{template_id}`、`POST /api/rules/templates/{template_id}/copy`、`POST /api/rules/templates/{template_id}/snapshot` |
| 房间 | `GET /api/rooms`、`POST /api/rooms`、`GET /api/rooms/code/{room_code}`、`GET /api/rooms/{room_id}`、`POST /api/rooms/{room_id}/close`、`GET /api/rooms/{room_id}/messages`、`POST /api/rooms/{room_id}/messages` |
| 战绩 | `GET /api/history/games`、`GET /api/history/games/{game_id}`、`GET /api/history/games/{game_id}/rounds/{round_no}/events`、`GET /api/history/stats`、`GET /api/history/ranking` |
| 皮肤 | `GET /api/skins`、`GET /api/skins/{skin_code}/manifest`、`GET /api/skins/{skin_code}/assets/{card_key}` |
| 探活 | `GET /api/health` |

WebSocket 入口固定 `/ws`（生产 `/pokerws`），握手参数固定 `token` + `code`。

### D. WS 消息名（冻结）

- 客户端 → 服务端（10）：`ping`、`state.resync`、`seat.ready`、`seat.leave`、`game.start`、`game.next`、`game.finish`、`game.action`、`spectate.target`、`chat.send`。
- 服务端会话（6）：`room.welcome`、`state.snapshot`、`state.delta`、`chat.message`、`error`、`pong`。
- 通用事件（14）：`event.seat_changed`、`event.ready_changed`、`event.game_started`、`event.dealt`、`event.phase_changed`、`event.turn_changed`、`event.played`、`event.passed`、`event.trick_settled`、`event.round_settled`、`event.game_finished`、`event.room_closed`、`event.spectate_changed`、`event.auto_action`。
- 升级(双扣)（6）：`event.bid_opened`、`event.bid_submitted`（U7 已落地，原 V 批次）、`event.trump_declared`、`event.bottom_buried`、`event.bottom_revealed`、`event.dealer_changed`。
- 拱猪（5）：`event.reveal_opened`、`event.revealed`、`event.reveal_forced`、`event.reveal_skipped`、`event.reveal_closed`。
- 掼蛋（5）：`event.tribute_opened`、`event.tributed`、`event.returned`、`event.tribute_resisted`、`event.ace_result`。
- 动作 id（9，`game.action.action`）：`reveal_trump`、`counter_trump`、`bury_bottom`、`reveal`、`reveal_skip`、`tribute`、`return_tribute`、`play`、`pass`。
- 信封字段（5）：`v`、`type`、`seq`、`ts`、`data`。

### E. capability 字段（snake_case，冻结）

- 顶层 7 键：`decks`、`players`、`patterns`、`actions`、`params`、`switches`、`scoring`。
- `decks`/`players` 子键：`allowed`、`default`（`decks` 另有 `jokers`）。
- `patterns[]` 元素键：`id`、`name`、`requires`（可选）。
- `params[]` 元素键：`key`、`type`、`default`、`allowed`、`min`、`max`、`label`。
- `scoring` 键：`model`、`score_unit`（升级(双扣)另有 `promotion_step`、`bottom_multiplier`、`bottom_trigger`、`score_cards`；拱猪另有 `zero_sum`、`reveal_weight`、`slam_flip`、`all_red_flip`、`transformer_blank_squeeze_base`；掼蛋另有 `straight_min_length`、`bomb_levels`）。
- 参数键（模板 `configJson` 同集合）：升级(双扣) `decks/players/level_start/allow_counter/no_trump_enabled/level_as_trump_in_no_trump/sweep_strict/max_consecutive_dealer/ace_must_win/turn_timeout`；拱猪 `decks/players/allow_dim_reveal/allow_no_reveal/target_score/round_limit/team_mode/reveal_rate_mode/pair_vs_non_pair_mode/color_restricted_discard/turn_timeout`；掼蛋 `decks/players/level_start/ace_must_play/pass_ace_requires/reset_after_three_ace_fail/streak_bonus/anti_tribute_mode/report_threshold/return_max/return_restriction/turn_timeout`。
- 快照 5 键（camelCase，唯一例外）：`snapshotVersion`、`ruleFamilyCode`、`templateID`、`params`、`frozenAt`。

### F. 错误码（冻结，HTTP 64 个 / WS 46 个）

HTTP：`UNAUTHORIZED`、`FORBIDDEN`、`NOT_FOUND`、`NOT_GROUP_MEMBER`、`GROUP_DISABLED`、`GROUP_NOT_FOUND`、`GROUP_CODE_EXISTS`、`GROUP_CODE_INVALID`、`NOT_GROUP_ADMIN`、`MEMBER_NOT_FOUND`、`MEMBER_ALREADY_EXISTS`、`MEMBER_IS_OWNER`、`ROOM_NOT_FOUND`、`ROOM_CLOSED`、`ROOM_PLAYING`、`ROOM_FULL`、`ROOM_SPECTATE_FULL`、`ROOM_LIMIT_REACHED`、`ROOM_GUEST_FORBIDDEN`、`INVITE_CODE_FORMAT`、`ROOM_CODE_EXHAUSTED`、`ROOM_NAME_REQUIRED`、`TEMPLATE_NOT_FOUND`、`TEMPLATE_PRESET_READONLY`、`TEMPLATE_FAMILY_MISMATCH`、`TEMPLATE_NAME_REQUIRED`、`RULE_FAMILY_NOT_FOUND`、`RULE_FAMILY_NOT_READY`、`RULE_CAPABILITY_INVALID`、`RULE_PARAM_UNKNOWN`、`RULE_PARAM_VALUE_INVALID`、`RULE_DECKS_INVALID`、`RULE_PLAYERS_INVALID`、`RULE_SWITCH_UNSUPPORTED`、`RULE_TURN_TIMEOUT_INVALID`、`RULE_CONFIG_INVALID`、`RULE_ENGINE_NOT_READY`、`SKIN_NOT_FOUND`、`SKIN_ASSET_INCOMPLETE`、`PREF_VOLUME_INVALID`、`PREF_SORT_MODE_INVALID`、`HISTORY_GAME_NOT_FOUND`、`HISTORY_FORBIDDEN`、`CHAT_EMPTY`、`CHAT_TOO_LONG`、`CHAT_TOO_FAST`、`ACCOUNT_SERVICE_UNAVAILABLE`、`ACCOUNT_AUTH_FAILED`、`ACCOUNT_REGISTER_DISABLED`、`PASSWORD_RESET_DISABLED`、`ACCOUNT_LOGIN_ID_INVALID`、`ACCOUNT_LOGIN_ID_EXISTS`、`ACCOUNT_USER_NOT_FOUND`、`PASSWORD_TOO_SHORT`、`PASSWORD_REUSED`、`VERIFY_CODE_REQUIRED`、`VERIFY_CODE_INVALID`、`VERIFY_CODE_ATTEMPTS_EXCEEDED`、`VERIFY_CODE_SEND_TOO_FAST`、`VERIFY_CODE_SEND_FAILED`、`DB_UNAVAILABLE`、`DB_WRITE_FAILED`、`BAD_REQUEST`、`INTERNAL`。

WS：`UNAUTHORIZED`、`BAD_VERSION`、`GROUP_DISABLED`、`ROOM_NOT_FOUND`、`ROOM_CLOSED`、`ROOM_SPECTATE_FULL`、`INVITE_CODE_FORMAT`、`BAD_MESSAGE`、`UNKNOWN_TYPE`、`NO_SEAT`、`NOT_HOST`、`FORBIDDEN`、`PLAYING`、`NOT_ENOUGH`、`NOT_READY`、`NOT_STARTED`、`NOT_SETTLED`、`NOT_YOUR_TURN`、`BAD_ACTION`、`PASS_NOT_ALLOWED`、`NOT_IN_HAND`、`WRONG_CARD_COUNT`、`ILLEGAL_PLAY`、`BAD_REVEAL`、`REVEAL_CLOSED`、`BAD_BURY`、`BAD_TRUMP`、`TRIBUTE_NOT_ACTIVE`、`BAD_TRIBUTE`、`SPECTATE_TARGET_INVALID`、`SPECTATE_TARGET_FULL`、`SPECTATE_NOT_ALLOWED`、`CHAT_EMPTY`、`CHAT_TOO_LONG`、`CHAT_TOO_FAST`、`DB_WRITE_FAILED`、`INTERNAL`、`SEAT_TAKEN`、`SEAT_INVALID`、`SEAT_NOT_SELECTABLE`、`NO_ENGINE`、`ROOM_LIMIT_REACHED`、`ROOM_GUEST_FORBIDDEN`、`RULE_ENGINE_NOT_READY`、`RULE_TURN_TIMEOUT_INVALID`、`CLOSE_FAILED`。

### G. 其它冻结项

- 端口与路径前缀：应用 `127.0.0.1:8010`（`POKER_API_PORT`），静态 `/pokerapp/`、接口 `/pokerapi/`、实时 `/pokerws/`。
- 协议版本 `v=1`；分页参数 `limit` + `before_id`；单页上限 100。
- 牌实例 ID 格式 `{card_key}#{deck_index}`；56 个 `card_key` 见 05 §5.1。
- 金用例计数口径 **62 条**（07 §5.4）。
- 快照字段 `last_trick`（U3 新增，**已落地**）与 `bid`（U7 新增，**已落地**，原 V2；04 §9.6）只增不删；`exposed` 保留。两者各使 `SNAPSHOT_SCHEMA_VERSION` 当前值 +1（**当前代码 6**：基线 4 + U3 的 `last_trick` + U7 的 `bid`），按落地顺序回写。
- 音效静态路径 `/pokerapp/audio/sfx/` 与 25 个键名文件名一一对应（08 §3/§6），改名即为破坏性变更；追加的报牌人声目录 `/pokerapp/audio/voice-xiaoyi/`（与 `/pokermobile/audio/voice-xiaoyi/` 同源，`manifest.json` + 205 条 MP3）文件名按 `{category}_{idx}.mp3` 冻结，`voiceMap.ts` 按 id 引用，改名同为破坏性变更。

## 未决问题（❓，均有安全默认值，不阻塞 S1）

| # | 问题 | 当前默认 | 开关/落点 | 阻塞 |
| --- | --- | --- | --- | --- |
| Q1 | 掼蛋过 A 门槛：1+3 即可 / 必须双下（07 §3.7） | **头游 + 队友非末游即过**（`not_last`） | 模板参数 `pass_ace_requires`，改成 `double_down` 即生效，代码零改动 | 否（S11 前拍板即可） |
| Q2 | 掼蛋还贡是否允许还级牌（07 §3.6） | **允许**（`any_under_10`，只限点数 ≤10） | 模板参数 `return_restriction`，切成 `no_level_card` 即生效 | 否 |
| Q3 | 掼蛋报牌阈值 10 张 / 6 张（07 §3.8、§6） | **10 张** | 模板参数 `report_threshold`（`allowed=[6,10]`） | 否 |

## 文档状态

`草案` → `已评审` → `已实施`。状态写在各文档标题行与上表。

## 术语表

| 术语 | 含义 |
| --- | --- |
| 好友群 / group | 独立实体（`pk_group`），成员通过 `pk_group_member` 归属；牌桌、规则模板、皮肤按群隔离。对外的说法就是"好友群"，不叫家庭 |
| 玩法族 / rule family | `shuangkou` / `gongzhu` / `guandan` 三族，**全局**注册，与群无关；决定引擎插件与可用开关 |
| 规则模板 | 族内参数预设（`pk_rule_template`），开桌选模板并可覆盖 room-scope `decks`，不直接编辑快照 |
| 规则快照 | 开桌时把「族 + 模板 + 生效配置」冻结进 `pk_room.ruleSnapshot` / `pk_game.ruleSnapshot`，此后不可变 |
| 牌桌可见性 | 群内成员在牌桌列表直接看到并可进入；**非群成员必须凭 6 位邀请码**，与 majiang 同口径 |
| 明亮 / 暗亮 | 拱猪亮牌两态：明亮＝亮出具体牌面（权重 4），暗亮＝只报张数（权重 2）；见 07 §2.5 |
| 抠底 | 升级(双扣)末轮闲家赢，底分 × 末手张数 × 2 计入闲家总分；见 07 §1.8 |
| 逢人配 | 掼蛋的红桃级牌，可当任意牌（除大小王）；见 07 §3.5 |
| 场 | 升级(双扣)/掼蛋是"升级制"（打 A 结束）；拱猪是"累积制"（累计分到 `targetScore`，默认 1000，结束） |

## 维护规则

1. 改规则：先改 `07-规则细则.md`，再改引擎插件与金用例。
2. 改表结构：先改 `02-数据库设计.md` 字段表，再改 `database/*.txt`，最后跑生成器。
3. 改接口：先改 `04-协议设计.md`，再改 `code/backend/src/` 与 `code/frontend/src/api/`。
4. 改视觉：先改 [05. UI设计规范.md](05.%20UI设计规范.md)，再改前端组件。
5. 任一步实施完成，回写对应文档的验收清单与状态。
6. 改音效：先改 [08-音效规划.md](08-音效规划.md)（键、触发、优先级、资源），再改 `src/audio/`、`scripts/gen_sfx.py` 与素材；协议与后端不动。

## 变更记录

| 日期 | 变更 |
| --- | --- |
| 2026-12-11 | 项目立项。`07-规则细则.md` v0.3.1 定稿：升级(双扣)（抠底按张数、仅闲家触发、底牌 4N 向下取整 ≥4）、拱猪（逐张权重 1/2/4、方片对子最小、明暗亮标记模型、场次参数）、掼蛋（抗贡按常用口径）。P0 剩 1 项：掼蛋过 A 门槛。 |
| 2026-12-11 | `07-规则细则.md` v0.3.3：补定升级(双扣)无人亮主坐庄（上局庄家，首局随机）、甩牌被管住强制改小、拱猪两副首引裁决、一副牌积分 ×1、一期不做 6 人 3 副升级(双扣)。P0 仍剩掼蛋过 A。 |
| 2026-12-11 | `07-规则细则.md` v0.3.4：升级(双扣)抄底定稿不启用，默认逻辑与模板均不开放。P0 仍剩掼蛋过 A。 |
| 2026-12-11 | `07-规则细则.md` v0.3.5 / `00-总体规划.md`：出牌限时照抄 majiang——默认不超时、不下发 deadline、不自动出牌、不判逃跑；房主开局可选 10–120 秒。P0 仍剩掼蛋过 A。 |
| 2026-12-11 | 新增 `05. UI设计规范.md` v0.1：设计系统、页面/牌桌规格、56 个牌面资源键；下载 CC0 内置牌组 `code/frontend/public/cards/cc0-classic/`（SVG 52+2 王+2 背，含许可与来源）。P0 仍剩掼蛋过 A。 |
| 2026-12-11 | 展示名统一：双扣更名为 **升级(双扣)**；内部族标识 `shuangkou`、别名与外部资料标题保持不变。P0 仍剩掼蛋过 A。 |
| 2026-12-11 | `07-规则细则.md` v0.3.7：拖拉机按主牌序相邻组定义（主级对+副级对、小王对+主级对+副级对均成立）；跟牌按同总张数匹配，不要求分组结构一致；补 4 条金用例。P0 仍剩掼蛋过 A。 |
| 2026-12-11 | `07-规则细则.md` v0.3.8：掼蛋顺子/同花顺改为至少 5 张；只同张数可比；长同花顺仍按原层级；补 4 条金用例与配置字段。P0 仍剩掼蛋过 A。 |
| 2026-12-12 | 新增 `step-prompts.md` v0.1：S0–S15 分步实施提示语（S0 补 01–04/06 文档，S1–S7 骨架，S8–S9 拱猪，S10 升级(双扣)，S11 掼蛋，S12 战绩回放，S13 皮肤，S14 部署，S15 试玩发布）。 |
| 2026-12-12 | **S0 文档补齐与口径冻结**：新增 [01-系统架构设计.md](01-系统架构设计.md)、[02-数据库设计.md](02-数据库设计.md)、[03-规则族设计.md](03-规则族设计.md)、[04-协议设计.md](04-协议设计.md)、[06-实施计划.md](06-实施计划.md)（均草案 v0.1）。冻结 15 张表名/列名、41 个端点、WS 消息名、capability 字段与 63+37 个错误码，见本文「契约冻结清单」。 |
| 2026-12-12 | 口径统一：金用例实为 **60 条**（升级(双扣) 25 / 拱猪 26 / 掼蛋 9），回写 00 §11、根 `README.md`、07 §5.4 标题三处；00 §10 的「27 条」同步改为 25 条；00 §9 的 M0 版本号改为 `07-规则细则.md` v0.3.8（1040 行）。 |
| 2026-12-12 | `00-总体规划.md` 升 v0.2：§12 文档索引去掉「待写」；`05. UI设计规范.md` 去掉对 04 的「待写」标注。 |
| 2026-12-12 | 端口口径统一为 **8010**（同机已有服务占用 8000），`step-prompts.md` 中 5 处（6 个）8000 一并修正；`/pokerapp` `/pokerapi` `/pokerws` 三个前缀固定。 |
| 2026-12-12 | **S1/S2 实施**：后端骨架 + 15 张表定义/生成/合并/建表/种子链路落地（`chore(S1)`、`feat(S2)`）。 |
| 2026-12-12 | **S3 实施**：账号服务接入与本地 JWT（`feat(S3)`）——登录/登出/改密/找回/开关 + `USER_BASIC` 镜像。**as-built 差异**：`login`/`me` 暂不返回 `groups`/`current_group_code`（S3 明确留给 S4，S4 任务未含 auth 改造，列为遗留）。 |
| 2026-12-12 | **S4 实施**：群/成员/偏好与数据隔离（`feat(S4): groups, members and data isolation`）。新增 `POST /api/groups/{group_code}/transfer-owner`（原群主降 ADMIN）与审计码 `OWNER_TRANSFER`；新增错误码 `ACCOUNT_USER_NOT_FOUND`；跨群/非成员/群不存在统一 `NOT_GROUP_MEMBER`；成员重复添加按 S4 验收清单返回 **400**（04 原表口径 409）。端点 41 → 42。 |
| 2026-12-12 | **S5 实施**：三族注册/模板/快照（`feat(S5): rule family registry, templates and snapshots`）。新增 `POST /api/rules/templates/{template_id}/snapshot`（只读预览，不写表）。冻结清单同步为 **43 端点 / 64 HTTP 错误码**。 |
| 2026-12-12 | **内置牌面换牌**：`code/frontend/public/cards/cc0-classic/` 的 52 张点数牌改用 vector-playing-cards（公共领域，`10C`→`C10` 重命名），2 张王改用原 CC0 牌组的 `black joker 1.svg` / `red joker 1.svg`，2 张牌背保留；并删掉新点数牌白底路径的 `0.5pt` 黑色描边（与王/牌背统一，混排不出黑线）。目录 `README.md`、`05` §5.2/§5.4/§9 同步（点数牌 167.09×242.67，王与牌背 1500×2100）。 |
| 2026-12-12 | **S8 实施**：拱猪引擎与金用例（`feat(S8): gongzhu engine and gold cases`）。新增 `game/cards.py`、`game/base.py`、`game/families/gongzhu/{engine,reveal,compare,validate,score,session}.py`，接入 `realtime/room.py`（`game.start`/`game.action`/`game.next`，`pk_game`/`pk_game_round`/`pk_game_player` 落库，`eventsJson` 为 `{seq,seat,action,cards,ts}` 不可变日志）。07 §5.4 拱猪 26 条金用例全部通过，全量 237 passed / 5 skipped。**as-built 差异**：只支持 `solo`（`flat4`/`square`/`partner`/`pigSheep`/`colorRestrictedDiscard` 在 `_checkParams` 拒绝）；明亮限制在「全部合法出牌都被卡死」时自动让路（07 只写了「该花色只剩一张」例外）；单局赢家/`winCount` 按 07 §2.11 罚分制取**分最低者**（与 §2 计分符号方向相反，待 Steven 确认）。 |
| 2026-12-12 | **S9 实施**：牌桌前端通用骨架与拱猪联调（`feat(S9): table UI and gongzhu integration`）。新增 `src/api/ws.ts`（`VITE_WS_BASE` 默认 `/pokerws`、token+邀请码握手、20s 心跳、1/2/4/8s 退避、4001–4005 终态不重连）、`src/stores/game.ts`（快照整体覆盖 + `event.*` 增量 + 回合后 `state.resync`）、`src/components/table/{CardBadge,SeatBox,HandCards,ActionBar,TrickArea,ResultModal,GameOverOverlay,SpectatePanel,ChatDrawer,ScoreBoard}.vue` 与 `RoomView` 重写；`CardFace` 增加 `widthClass`，`types.ts` 补齐 04 §9 形状。**联调**：4 席 + 观战（浏览器为房主 0 号，另 3 席由 `.e2e/play_bots.py` 按 `legal` 出牌）完整打完 5 场拱猪，两种视口（375×667 / 667×375）均无重叠、无横向滚动。**as-built 差异**：① 横屏 667×375 牌河由三行环布改为**单行**（上→右→中→下→左），三行在 375 高里必然溢出；② 横屏顶栏收窄 64→44px、座位框隐藏累计分行，手牌保底 48px；③ `TrickArea` 的 `trick-slot-*` 方位类名改成静态字面量——原先用模板字符串拼类名，被 Tailwind `@layer components` 摇树掉，四席一直退化成自动排列；④ 结算/整场结束浮层加 `max-h-full overflow-y-auto`，375 高下按钮不再被裁。 |
| 2026-12-13 | **S10 实施**：升级(双扣)引擎与牌桌差异（`feat(S10): shuangkou engine and table differences` + `feat(S10): squeeze multiplier becomes card count x2`）。新增 `game/families/shuangkou/{trump,bidding,bottom,patterns,follow,trick,settle,session,engine}.py`，接入 `realtime/{room,snapshot,persist}.py`，`registry` 中 `shuangkou.ready` 置 true；前端补齐主牌/无主胶囊、亮主/反主/扣底动作与抠底提示位、结算摘要。**as-built 差异**：抠底改为 `底分 × 末手张数 × 2`（配置键 `bottomMultiplierMode=cardCountX2`），07 §1.8 与金用例 16/17/19/20/26 期望值同步更新。 |
| 2026-12-13 | **S11 实施**：掼蛋引擎与牌桌差异（`feat(S11): guandan engine and table differences`）。新增 `game/families/guandan/{patterns,compare,wild,tribute,follow,session,engine}.py`，接入 `realtime/{room,snapshot}.py`，`registry` 中 `guandan.ready` 置 true；快照 schema 升 **v3**（新增 `wild`、`tribute`，`seats[].team_no` 改由引擎座位上下文给出）。前端：`HandCards` 级牌金框 + 逢人配 `badge-wild`「配」（**永远显示原牌**）、`ActionBar` 进贡/还贡按钮、`ScoreBoard` 掼蛋台头（打/逢人配/贡牌/上下游/打 A 未过）、`SeatBox` 名次与报牌徽标、`ResultModal` 掼蛋摘要（升几级/上下游/过 A/三次退回）、`game.ts` 播报贡牌·还贡·抗贡·接风·逢人配代牌·报牌·过 A。**as-built 口径**：① 抗贡在发牌后**自动**判定（`anti_tribute_mode=two_big_jokers_total`），没有独立抗贡动作，只用 `event.tribute_resisted` 播报；② 逢人配只在服务端求解，`event.played` 带 `declared_wild` / `declared_text`（例 `H10 作 S5`），前端只播报不求解；③ 过 A 默认 `pass_ace_requires=not_last`（头游+队友非末游即过），`double_down` 走模板开关，三次不过退回打 2；④ 报牌阈值 `report_threshold=10`、还贡 `return_max=10`（`any_under_10`）为默认值，均由模板参数覆盖。后端 438 passed / 5 skipped（跳过项为依赖 MySQL 的用例）；前端 `npm run build` 通过。 |
| 2026-12-13 | **S13 实施**：内置牌组托管与只读皮肤管理页（`feat(S13): builtin card skin and read-only admin page`）。后端新增 `processor/skinService.py`（56 键常量、固定 URL、ETag/304、`fallback=cc0-classic`）、`main/api/skins.py`（`GET /api/skins`、`GET /api/skins/{skin_code}/manifest`）、`schemas/skin.py`，`mysqlCommon` 补 `query_pk_skin_list` / `query_pk_skin_asset_list` / `query_pk_skin_by_code`；前端新增 `api/skins.ts`（If-None-Match 缓存）、`SkinsView` 重写（预览卡 + 56 槽位 + 缺图 `.asset-slot` + 毡面只读）、`CardFace` 整皮肤回退。测试：`tests/test_card_assets.py`（56 键/双画布/许可来源/无描边）、`tests/test_skins.py`（清单、56 URL、304、403、跨群隔离）。**as-built 差异**：① 画布按 05 §5.2/§9 断言——52 张点数牌 `167.0869141×242.6669922`，2 王 + 2 牌背 `1500×2100`（任务书只写了后者）；② `GET /api/skins` 是管理页端点，收紧为群主/管理员/系统管理员（04 §8 原写「登录」；S13 验收要求普通成员 403），`manifest` 仍只要求登录；③ 不实现 04 #40 的 302 资源端点（后端不代理图片）；④ 静态长缓存写在 `code/deploy/nginx/poker-static-cache.conf`，实际响应头由 S14 接入 Nginx 后核验。后端 481 passed / 5 skipped；前端 `npm run build` 通过。 |
| 2026-12-13 | **S12 回写**：战绩、统计、排行与回放随 `feat(S12): history, stats, ranking and replay` 落地（`/api/history/*`、`HistoryView`、回放事件端点），状态表补记为已完成；细节以代码与 04 §7 为准。 |
| 2026-12-13 | **S14 实施**：部署、发版与运维（`chore(S14): deploy, ops and docs`），线上 **v0.2.0**。新增 `code/deploy/{build,release,rollback,check_state,bootstrap}.sh` + `poker.service.template` + `nginx/poker.conf.template`；`code/ops/{backup,cleanup_logs,healthcheck,nginx_render}.sh`；`docs/{开发指南,部署,运维与备份}.md` 与 `plan/v0.2.0-发布记录.md`。**as-built 差异**：① 日志由「10MB×5」改为按天轮转保留 14 天（01 §13.1 口径）；② `POKER_APP_ENV` 支持 `prod` 别名并归一为 `server_01`；③ 健康检查按「本应用 venv + uvicorn main.app:app」精确统计进程，避免同机同名服务误判；④ 原 `poker-static-cache.conf` 合并进 `poker.conf.template`；⑤ systemd 单元与 Nginx 片段用模板 + 环境变量渲染，仓库不写服务器路径。**验收**：`/pokerapi/health` 200、`/pokerapp/` 入口 `no-cache`、`assets|cards` immutable、`/pokerws` 101；`PLAYING` 时发版被拒；回滚后健康通过、标记清除；备份恢复到空库后 8011 实例可登录/可开桌/老场次可查。注册开关本次**临时**置 `true`。 |
| 2026-12-13 | **好友群管理补齐**：`GroupsView` 增加群资料编辑（群名/默认玩法族/默认皮肤）与成员管理（按手机号添加、角色/状态、转让群主、移出，均二次确认）；前端新增 `api/groups.ts` 的 updateGroup / 成员端点封装与 `GroupMember` 类型。复用 S4 已有后端接口，不改协议；05 §4.2 同步。 |
| 2026-12-13 | **成员改名**：参照 majiang，`PATCH /api/groups/{group_code}/members/{login_id}` 增加 `nick_name`（1–20 字，写本地 `USER_BASIC.nickName`）；群主昵称仅本人可改，管理员不能改群主昵称；`syncUserBasic` 不再用 acis 回包覆盖本地昵称。前端成员弹窗增加「改名」入口；新增后端用例，全量 482 passed / 5 skipped。 |
| 2026-12-13 | **默认房名**：创建牌桌弹窗恢复「昵称 · 月/日」默认房名（与 majiang 同口径，可改），取当前登录人昵称；05 §4.3 同步。 |
| 2026-12-13 | **创建牌桌副数与房名**：牌的数量改为开桌可选项（room-scope `decks`）：升级默认 2（1/2/3/4）、拱猪默认 1（1/2）、掼蛋固定 2；默认房名改为「玩法短名 · 创建者 · 日期」，切族时未手改则更新。00 §4.3、03 §6.2、04 §5/§6、05 §4.3、07 §2.11 同步。 |
| 2026-12-13 | **座位可选与保留**：等待阶段第 2、3 位可 `seat.take{seat}` 换到空座，第 1、4 位固定（`SEAT_NOT_SELECTABLE`），快照新增 `can_pick_seat`；取消断线座位到期回收，`seat_reserve_seconds` / `SEAT_RESERVE_SECONDS` 移除，座位长期保留。01 §10/§12、04 §9/§10、05 §4.5.3、step-prompts S6 同步。 |
| 2026-12-13 | **S14A 实施**：纯前端音效系统（`feat(S14A): frontend sound effects with CC0 synthesized assets`）。新增 08 §3 的 25 键自制 CC0 合成音（`scripts/gen_sfx.py` + `public/audio/sfx/*.mp3` + `LICENSE.md`，总计约 87KB）、`src/audio/{soundKeys,audioManager,useGameSounds,soundPrefs}.ts` 与映射单测；`game.ts` 事件接线、`ScoreBoard` 音效面板、`ChatDrawer` 聚焦静音，偏好复用既有 `GET/PATCH /api/prefs`。协议、后端与表结构零改动；Nginx 加 `/pokerapp/audio/` 30 天缓存。05 §4.8/§8/§9、06 §17A、00 §12、step-prompts 状态同步。 |
| 2026-12-14 | **I0 拱猪胜负口径**（`fix(I0): gongzhu winner by positive score and peak threshold`）：`07-规则细则.md` v0.3.9 —— §2.1/§2.11/§5 胜负表改为「单局分最高且为正者为本局赢家；全场排名按累计分**从高到低**（分高者优）；`|累计分| >= targetScore`（默认 ±1000 峰值）仍为本场结束条件、越界者判负」。两个边界经 Steven 拍板：① 无人得正分时**本局无赢家**（`winCount` 不累加，`winner_seat` 仅回填本局最高分座位供排序/落库）；② 越界**不改变名次口径**（仍按累计分高低，不额外置底），正向越界是否置底列为 07 §6 P1 #8 待确认。`04-协议设计.md` §7 拱猪排行口径同步为累计分降序；引擎 `gongzhu/session.py`（`ranking`/`winnerSeat`/`loserSeat`/`winCounts`/新增 `roundWinnerSeat`）、`gongzhu/engine.py` `_settleRound`、前端 `ResultModal`/`GameOverOverlay`/`HistoryView` 文案与 `historyService`/`mysqlCommon` 排行排序同步翻转；计分公式、事件形状与 `winner_seat` 字段名不变。 |
| 2026-12-14 | **I3A 手机端独立客户端**（`feat(I3A): standalone mobile client at /pokermobile/`）：新增 `code/frontend/mobile.html` → `src/mobile/{main.ts,App.vue,router.ts,views/,components/,styles/mobile.css}`；路由只有 `/login`、`/groups`、`/`、`/room/:code`、`/history`，规则模板 / 皮肤 / 成员管理走 `DesktopOnlySheet`；牌桌横屏三段式（顶栏 / 左右 62px 竖条 + 对家横条 + 中央两行摊牌 / 自己小条 + 48px 手牌 + 独立动作槽），竖屏出横屏闸门（`LandscapeGate`，可「先这样看」、转横即消失）。`100dvh` + `env(safe-area-inset-*)` 与首帧 `--app-vh`；摊牌 44px 手牌 48px 不压缩，为避免 667×375 塞不下三行 62px 牌面，`ExposedZone` 加 `layout="compact"`（左上对家右 / 下排自己 + 圆心，单行横滚不折叠），桌面 `grid` 版式零变化。`vite.config.ts` 按 mode 切 `base`/`outDir`/入口并补手机 dev SPA 回退，`package.json` 增 `dev:mobile`、`build:mobile`；`HandCards` 增可选 `cardWidth`。01 §11、06 S7/Nginx/验收/§19.2、docs/{部署,运维与备份,开发指南} 同步双前缀。部署侧 `build.sh` 打三个 tar 并校验两端 HTML 不互相污染，`release.sh` 第三参可选并原子替换 `/pokermobile/`，`rollback.sh`/`backup.sh`/Nginx 模板同步。验收：`npm run build`、`npm run build:mobile`、`npm run test`（32 项）均通过，产物入口与资源前缀正确；375×667 各页无页面级滚动、登录/群/战绩/大厅渲染正常，667×375 牌桌与竖屏闸门经截图核对。**未完成**：本机 MySQL/后端不可用，两端「登录→开桌→打完一局」与线上 Nginx 两前缀未实测。协议、后端、表结构零改动。 |
| 2026-12-14 | **I2 拱猪「不亮牌」选项**（`feat(I2): gongzhu explicit no-reveal option`）：`07-规则细则.md` v0.4.0 —— §2.5 新增「不亮牌」（**按座位整局**生效：点一次后该座位本局全部可亮牌都不亮，可推进到出牌）、§2.10 补不亮牌与逼亮的关系（**保留逼亮、不设豁免**：已声明不亮的座位，其最后一张可亮牌仍会被强制明亮，`event.reveal_forced` 照发）、§2.11 新增参数 `allow_no_reveal`（与 `allow_dim_reveal` 正交、无互斥）、§5.4 补 2 条金用例（逼亮对不亮者仍生效 / 全员表态后自动关窗），金用例 60→62（拱猪 26→28）。**冻结协议变更**：动作 id 8→9（新增 `reveal_skip`）、拱猪事件 4→5（新增 `event.reveal_skipped`）、拱猪参数键新增 `allow_no_reveal`；`04-协议设计.md` §9.5/§9.6 同步。亮牌窗关闭粒度按拍板改为**所有座位都表态后自动关闭**，首引 `play` 仍是兜底关闭路径。 |
| 2026-12-14 | **I4 升级(双扣)部分缺门跟牌**（`fix(I4): shuangkou partial-void follow with side cards`）：`07-规则细则.md` v0.4.1 —— §1.6 增「有 F 但 `0 < count(F) < N`（部分缺门）→ 必须跟出手中全部 F，不足 N 张用其余任意副牌补足；该垫牌组合整体视为最小、不参与比大小；对子要求按手中 F 实际能凑出的对子数算」。`follow.py` 的 `validateFollow` 把 `if pool` 拆为足量同组 / 部分缺门 / 完全缺门三支，`enumerateFollows` 在部分缺门时枚举「全部 F + 从其余手牌补足」组合（最小合法优先）；`engine.py legal_actions` 与 `trick.py beats` 不改（mixed 垫牌比较仍判最小）。补测试覆盖「2 方片 + 2 副牌合法且出现在 legal.actions」「只出 2 方片 / 弃方片出 4 张全副牌非法」「♦7♦7♦8♦8 按级牌为拖拉机 / MIXED」。前端不改，仍只消费 `legal.actions`。 |
| 2026-12-14 | **I5 升级(双扣)亮主「不亮主」体验确认**（`fix(I5): make no-bid option discoverable`）：确认功能已实现且实测可见可点——真实 `RoomActor`/引擎加真实构建产物、无头浏览器两局（0 号有可亮牌 / 无可亮牌）均能点「不亮主」，其余三家表态后翻底定主 → 扣底 → 出牌，无卡死；引擎侧同 seed 走完整局到 `SETTLE`。仅按 05 §4.5.2 把 `shuangkou/bidding.py skipOption()` 的 `label` 由「不亮」统一为「不亮主」（与拱猪「不亮牌」区分），`ActionBar.vue` 提示文案同步；动作 id 仍复用 `reveal_trump` + 空牌，不新增 `skip_bid`，冻结协议、翻底定主/坐庄规则、拱猪逻辑与引擎流程均未改。 |
| 2026-12-14 | **I1 牌面文字与手牌整理**（`feat(I1): readable card labels and hand sorting`）：`game/cards.py` 统一 `SUIT_NAMES/suitName/cardText/cardsText`，三族动作 label 与错误提示去掉 `C9/D4` 裸键；前端进贡/还贡播报、结算亮牌与数量角标走 `cardInfo().alt`；手牌新增第三档「主牌」排序（`isTrumpKey/trumpTierOf/compareHandKeys`），重复牌折叠态 2 张浅扇 + `×N`。三族共用，回放折叠未同步列为遗留。 |
| 2026-12-14 | **I3 桌面骨架与摊牌区**（`feat(I3)` 系列）：按 05 §4.5.1 落地单行顶栏、独立观战条、毡面 + 内层出牌矩形、四席牌位、底部手牌、浮层动作条与聊天抽屉；快照 `exposed` v4 + `ExposedZone` 四方位摊牌，承接收牌姓名、分牌归属与明亮牌面（改正 #1/#2/#3/#5）；05 v0.2/v0.3 同步。 |
| 2026-12-14 | **S14A 追加 `voice-xiaoyi` 报牌人声**：用户提供 205 条 zh-CN-XiaoyiNeural 人声（`public/audio/voice-xiaoyi/`，构建期入库、无服务端 TTS），出牌与事件按 `voiceMap.ts` 播对应人声，无中性文案的键保留 CC0 合成音兜底；05 §4.8、08 §1/§2、本索引冻结项 G 同步，目录与两份前端产物各带 206 个文件（含 manifest）。 |
| 2026-12-14 | **I6 验收与回归 / v0.2.1 发版**：11 条逐条结论见 `plan/v0.2.1-修正批次.md`；后端 `pytest` 515 passed / 5 skipped（金用例 62 条全绿），桌面与移动双端 `vue-tsc + vite build` 通过；三族各一局 + 回放核对；状态表、`改正错误.md`、05/06/README 口径与版本号三处（后端 VERSION、package.json、登录页注入值）统一。发布包从单一 commit `release(I6)` 的干净工作树构建。 |
| 2026-12-14 | **U0 文档口径与批次立项**（`docs(U0): table UI stacking batch`）：按用户 6 点 UI 要求（参考截图 `../shots/u0-ref-hand-stack.jpg`）新增 U 批次。`05. UI设计规范.md` v0.4：手牌竖列叠放（同点数一列、列内 ≤5 张、>5 张 `×N`、列间横向叠放、取消横滚与浅扇）、摊牌区只显示最后一轮（含掼蛋「过」）、拱猪自家收获行横向叠放、整理牌按钮、移动端同口径；`07-规则细则.md` v0.4.2 明文化掼蛋跟牌可过/领出不可过（既有口径）；`04-协议设计.md` v0.2 快照新增 `last_trick`（schema v5，只增不删，`exposed` 保留）；`06-实施计划.md` v0.2 插入 §18A；`改正错误.md` 新增 #12–#17 与旧条口径变更注记；`step-prompts.md` v0.2 新增 U0–U6（U0 已完成，U1–U6 待开始）。本步零代码改动。 |
| 2026-12-14 | **音效弹层层级修复**（改正 #18）：桌面顶栏 `.score-board` 增加 `position:relative; z-index:40`，解决 `backdrop-filter` 层叠上下文导致音效面板被毡面遮挡并截走点击；05 §4.5.1 补明顶栏弹层层级要求。手机端音频设置在「更多」抽屉，不受影响。`npm.cmd run build` 通过。 |
| 2026-12-14 | **V0 文档口径与批次立项**：用户确认新用户邀请码入口「放大厅、参考 majiang、客队口径不变」与升级亮主「四家同时竞拍」等口径。`07-规则细则.md` v0.5.0：§1.3 重写亮主窗口（四家同时、每家一次、实时公开、权重/服务器时间戳、首局亮主胜者坐庄、无人亮主翻底、限时未提交按不亮主）；权重 1 张级牌 < 小王 < 大王 < 同花色 2 张级牌 < 2 张小王 < 2 张大王，花色不参与比较；§1.11 同步。`04-协议设计.md` v0.3：新增 `event.bid_submitted`、快照 `bid` 段、BID 无 turn、`event.trump_declared` 关闭时单次定主；冻结事件升级 5→6。`05. UI设计规范.md` v0.5：无群用户可直接进大厅并使用邀请码入房（桌面+手机），大厅无群态仅邀请码+建群入口；亮主四家同时竞拍 UI 口径；整理牌更正为**顺子整条成竖列、拖拉机不竖排**。`06-实施计划.md` v0.3 插入 §18B V0–V4；`改正错误.md` 新增 #19–#20；`step-prompts.md` v0.3 新增 V0–V4。零代码改动（第 18 条音效层级为直接修复，已单列）。 |
| 2026-12-15 | **U1 桌面手牌竖列叠放**（`feat(U1): stack hand cards in vertical columns`）：新增 `utils/handColumns.ts` 列模型（按当前排序相邻同点数成列、列内 `♠♥♣♦`→副号、主牌档按分段、花色档不跨花色合并），`HandCards.vue` 改为竖列叠放（列内最多 5 张、优先露主/亮/配/分角标、`×N` 展开逐张选、折叠点击同 `card_key` 全副本、←→/Space/Enter/Esc、中文 aria），`main.css` 删除 `hand-fan-*` 与 `.hand-scroll` 横滚并新增 `.hand-columns` 列间压缩/两行折列/`×N` 层级，`RoomView.vue` 以 ResizeObserver 实测写入 `--action-float-bottom` 保证动作条与自家小条/手牌区 ≥10px。05 §4.5.1/§4.5.4/§7 回写实测常量（步距 20/22px、手牌行高 116.8–204.8px、动作条 276px/251px）；改正 #12/#13 标桌面已实现、手机待 U5。`npm test`（41）、`npm run build`、`npm run build:mobile` 通过；三族 2 副牌 1440/1280/1024/768 实测无横向/整页纵向滚动，`×8` 展开逐张选与 52 列两行折列通过。 |
| 2026-12-15 | **U2 桌面整理牌按钮**（`feat(U2): organize hand button`）：`RoomView.vue` 自家小条排序 chip 之后新增「整理牌」按钮（三族显示，`aria-pressed` 表示整理态，`.organize-btn`）；`HandCards.vue` 新增受控 `organized`/`straightOrganize` props，整理态切换时收起全部展开列、丢弃已不在手牌的选中 ID，不碰排序/牌 ID/`legal`/WS；`utils/handColumns.ts` 新增 `buildOrganizedHandColumns`：仅掼蛋把整条自然顺子压成一列（≥5 个相邻点数各取一张，A 可首尾，逢人配不补位，同一段只取一条，余下副本留同点数竖列），拖拉机/连对仍按同点数竖列，列内与列序按当前排序档；05 §4.5.4 回写实现口径，改正 #16 标桌面已实现、手机待 U5。新增 DOM/RoomView 测试覆盖按钮位置、顺子成列、拖拉机不竖排、展开列收起、选中保留、无网络动作；`npm test`（60）、`npm run build` 通过。 |
| 2026-12-15 | **U3 摊牌区只显示最后一轮 + 掼蛋「过」**（`feat(U3): last-trick table display and guandan pass`）：三族引擎 `_resolveTrick` 保存最近一墩公开视图（各族 round 新增 `last_trick`；`game/exposed.py` 新增 `lastTrickView`），`public_state()`/`snapshot.py` 顶部透传 `last_trick`，`SNAPSHOT_SCHEMA_VERSION` 4→5，`exposed` 与结算/回放不变；前端 `types.ts`/`stores/game.ts` 读 `last_trick` 与 `trick.passed`（`event.passed` 记入当前墩、`event.trick_settled` 把过标记带进 `lastTrick` 并清空当前墩、新一墩首张 `event.played` 整墩替换、快照 `last_trick` 重连兜底、接风优先 `next_lead_seat`）；`ExposedZone.vue` 改为当前墩/最近一墩，每席只显示本轮最后一次动作，掼蛋 `.exposed-pass`「过」替代其更早出牌，删除累计 `played_by_seat`/`captured_by_seat` 铺牌与容量 `+N` 折叠（无横向滚动），拱猪明亮/分牌归属、掼蛋贡牌/还贡、双扣底牌走 `.exposed-extras` 专属行（双扣 `point` 分牌不铺累计）；`ActionBar.vue` 把 `pass` 提为显式次级按钮（文案取服务端 `label`，领出不下发即不显示）；`RoomView`/`MobileRoomView` 传 `recentTrick` 给 `ExposedZone`/`TrickArea`。05 §4.5.5、04 §9.6、改正 #14 与本文件状态表回写。新增后端 `test_last_trick.py` 与前端 `stores/game.spec.ts`、`ExposedZone.spec.ts`、`ActionBar.spec.ts`、`TrickArea.spec.ts`；`pytest -q`（518 passed / 5 skipped）、`npm test`（77）、`npm run build`、`npm run build:mobile` 通过。手机端最终版式留 U5。 |
| 2026-12-15 | **U/V 批次合并（编号重整）**：原 V 批次并入 U 批次——原 V1→U6（无群大厅邀请码入口）、V2→U7（升级亮主四家同时竞拍后端）、V3→U8（竞拍前端），V4 与原 U6 验收合并为 U9（统一验收与回归，覆盖 #12–#20）；V0 文档立项保留为历史记录（已完成）。同步 `step-prompts.md` v0.4（状态表/目录/U6–U9 提示语/附录）、`06-实施计划.md` v0.4（原 §18B 并入 §18A U0–U9）、`04-协议设计.md` v0.4、`05. UI设计规范.md` v0.6、`改正错误.md` 与根 README 的步骤引用；代码与已完成 commit 历史未动。 |
| 2026-12-15 | **U5 移动端同步叠放与摊牌口径**（`feat(U5): mobile stacked hand and last-trick table`）：移动端复用 U1–U4 共享组件——手牌 48px 竖列叠放（列内步距 14px、列间实测横向叠放、无横滚、`×N` 展开逐张选，删除 `.m-table .hand-scroll`）；自家小条右端新增可见「整理牌」按钮（「更多」保留主牌/点数/花色排序）；摊牌 `compact` 收口为单行「左/对/自己/圆心/右」+ 专属行一条，`exposed-cards` 无横向滚动、按实测宽度横向叠放，只显示最后一轮（含掼蛋 `.exposed-pass`「过」），过按钮在底部动作槽可见；拱猪自家收获行 44px 横向叠放并与出牌分行，他家分牌按收到者分组可见；`MobileRoomView` 补传底牌；`ScoreCardRow`/`layoutScoreRow` 支持 compact 最小步距与分组保底；05 §4.5.4/§4.5.5/§4.9/§7、改正 #12–#17 回写实测常量。新增 `ExposedCardRow.vue`、MobileRoomView/LandscapeGate 测试与 compact 用例；`npm test`（95）、`npm run build`、`npm run build:mobile` 通过；真实 RoomActor + `dist-mobile` 三族 667×375 与 375×667 竖屏引导实测通过，桌面 U4 四视口回归通过；协议/后端/表结构零改动。 |
| 2026-12-15 | **U6 无群大厅邀请码入口**（`feat(U6): lobby invite entry for group-less users`）：桌面与手机 `/` 去掉 `requiresGroup`（`/rules` 保留），登录后无群直达大厅；`LobbyView`/`MobileLobbyView` 无群态只显示「凭邀请码入房」（复用 `CodeInput`/`lookupInvite`，6 位填满自动查询、错误在格下方）与「新建 / 管理好友群」，隐藏统计条、我的牌桌、创建牌桌（含底栏与弹窗）及规则/皮肤/成员管理等群内入口；有群布局不变。`AppHeader` 无群显示「还没有好友群」并隐藏规则导航。客队凭码进 `/room/:code` 而不自动加群、不改群成员，受 `guestAllow`/`join` 约束；退出回大厅可继续输入。新增 Lobby/MobileLobby/AppHeader/路由守卫/group store 测试；`npm test`（110）、`npm run build`、`npm run build:mobile` 通过；本地真实 FastAPI 进程 + 仓库内存假表实测无群进厅→邀请码→客队进房/聊天→退出返厅→拒绝码错误→再进码，有群大厅/切换/创建弹窗/规则入口回归，桌面 1440/1280/1024/768 与手机 667×375 无横向/页面级滚动。协议/后端/表结构零改动。 |
| 2026-12-15 | **U7 升级亮主四家同时竞拍**（`feat(U7): simultaneous trump bidding`）：`shuangkou/bidding.py` 重写为权重模型（1 张级牌 < 小王 < 大王 < 同花色 2 张级牌 < 2 张小王 < 2 张大王；花色不参与；1 小 + 1 大非法；每家一次提交、提交后无选项；同权重按服务端收包时间早者胜、时间相同按收包顺序；`allow_counter=false` 第一笔有效亮主生效）；`engine.py` 移除 `bid_turn` 逐座轮询与亮主 `event.turn_changed`，每笔提交广播 `event.bid_submitted`，四家提交或到点后关窗，`event.trump_declared` 关窗只发一次（reveal/counter/flip）；仅首局亮主胜者坐庄，第 2 局起沿用 session 轮庄且亮主不改庄；`RoomActor` 统一记录服务端收包时间并传给引擎，`turn_timeout.enabled=true` 时 BID 建立共享 deadline、到点未提交座位自动按不亮主提交（`event.bid_submitted` + `event.auto_action`），关闭时无限等待；`public_state()`/快照新增 `bid`（open/submitted/pending/bids/deadline）、BID 阶段 `turn=null`、`legal` 按未提交座位，`SNAPSHOT_SCHEMA_VERSION` 5→6。`07-规则细则.md` §0.5/§1.3 补同时间回退与亮主共享限时，`04-协议设计.md` v0.5 回写 schema v6/重复提交拒绝/时间戳口径，README/step-prompts/06/改正错误 #20 同步。新增/重写 `test_shuangkou_bidding.py`、`test_shuangkou_engine.py` 与 room/last_trick/history 驱动用例；`pytest -q`（536 passed / 5 skipped）全绿。U8 前端竞拍界面待做。 |
| 2026-12-15 | **U8 升级亮主竞拍前端**（`feat(U8): simultaneous bid UI`）：前端实现四家同时竞拍界面（桌面 + 手机共用 `BidPanel.vue` 与 game store），不新增/修改协议字段。`types.ts` 新增 `BidEntry`/`BidView`/`TrumpDeclarationView` 与 `Snapshot.bid`；`stores/game.ts` 归一化快照 `bid`，处理 `event.bid_opened`（四席 pending、共享 deadline、`turn=null`）、`event.bid_submitted`（实时更新 submitted/pending/bids，含 skip 与去重）、`event.trump_declared`（只接收最终一次并清空 `bid`），修复 `phase_changed.turn_seat=null` 被转成座位 0，BID 阶段 `canBid` 不依赖 `turn`，本人提交后乐观禁用并以快照/事件/错误收口；`ActionBar.vue` 只渲染服务端 `legal` 的亮主/反主/不亮主按钮，本人提交后按钮消失并置「已提交」；`RoomView.vue`/`MobileRoomView.vue` 在亮主阶段显示面板/已提交/待提交/公开 label/共享倒计时与最终定主条，手机 compact 版式复用同一组件；`audio/useGameSounds.ts` 将 `event.bid_submitted` 纳入静默事件（不改音效结构）。新增 `BidPanel.vue` 与 store/ActionBar/BidPanel/RoomView/MobileRoomView 单测；`npm test`（127）、`npm run build`、`npm run build:mobile` 通过；真实 RoomActor + 构建产物走局覆盖桌面 1440/1280/1024/768、刷新快照恢复、本人提交、四家提交定主（含翻底）、限时到点自动不亮主与手机 667×375 动作槽不遮手牌。05 §4.5.3/§4.9 回写实测，改正 #20 标 U8 已实现，step-prompts/README 状态同步。协议/后端/表结构零改动。 |
| 2026-12-15 | **v0.3.1 试玩反馈修订**：拱猪预置模板展示名与配置改为一副牌（`templateCode` 保留）；§2.4 首引放宽为「持 ♣2 者先出、首引可出任意合法牌」（`mustLeadClub2` 全链路移除）；拱猪牌桌未显式选过排序时默认花色，其他玩法不变；本墩本人领出时在名字下方持续提示并让 toast 区分领出/跟牌/亮牌；升级主牌/副牌列键带花色，不同花色同点数不再竖排（♠2/♣2、♠K/♣K），主牌同档同点数按 ♠♥♣♦ 排序；修复折叠态对子列无法拆对跟单牌（按服务端 `legalCardSets` 自适应整组/单张选择）；拱猪收牌区去分值角标并始终叠放只露牌角（14px 步距）。`pytest -q` 全量通过、`npm test` 136 passed、双端构建通过；详见 [v0.3.1-发布记录.md](v0.3.1-发布记录.md)。 |
| 2026-12-15 | **U9 统一验收与回归 / v0.3.0**：`pytest -q` 536 passed / 5 skipped（金用例 62 条全绿、无新增 skip），`npm test` 127 passed，`npm run build` / `npm run build:mobile` 通过；真实 `RoomActor`/引擎 + 构建产物三族各走完整一局（浏览器整局到结算），桌面 1440/1280/1024/768 与手机 667×375 截图、375×667 竖屏引导、无群大厅邀请码/客队路径、有群大厅回归、三族 `last_trick` 刷新补齐、亮主 `bid` 刷新恢复、音效弹层层级、`ResultModal` 分牌与 `ReplayBoard` 只读回放均通过；`SNAPSHOT_SCHEMA_VERSION=6` 保持，版本号三处统一为 `0.3.0`（后端 `VERSION`、`package.json`、登录页注入）；05/04/07/06/README/改正错误/step-prompts 状态与 `plan/v0.3.0-U批次.md` 回写。 |
| 2026-12-15 | **v0.3.2 升级缺门垫主牌修订**：修复升级(双扣)「完全缺门且只有主牌、凑不出对子 → 没有任何合法牌可出」的死锁。`validateFollow()` 完全缺门分支把结构不足的全主牌由「毙牌结构不足」拒绝改为按垫牌处理（合法、视为最小、不能赢）；`enumerateFollows()` 新增 `_isRuff()`，结构不足的全主牌标 `discard`、真毙牌标 `ruff`；`trick.beats()` 比大小口径不变。07 §1.6/§1.11/§5.4 用例 3 修订 + 新增 3b（金用例 62→63）、改正错误台账同步。`pytest` 539 passed / 5 skipped、`npm test` 136 passed；版本号两处升 `0.3.2`，schema v6 不变。已过闸门（首检有 PLAYING 对局退出码 2，未绕过；对局结束后放行）并完成发版，health version=0.3.2、双端入口与 WSS 101 正常、健康检查 PASS；详见 [v0.3.2-发布记录.md](v0.3.2-发布记录.md)。 |
| 2026-12-15 | **v0.3.3 无主局级牌 + 任选垫牌/甩牌**：① 升级无主局级牌仍为主牌（主牌 = 王 + 四色级牌，`6N` 张），前端主牌排序/金框同步，`level_as_trump_in_no_trump` 仅保留兼容；② 完全缺门跟牌 `legal` 额外给 `cards=[] + count=N + open=true` 任选动作，前端放开整手牌并须选满 N 张；③ 领出额外给 `open=true` 任选动作，A♠K♠ 可提交、被管住时服务端 strict 自动改出 K♠；④ 07/04/05/03/06/step-prompts/README/改正错误同步，快照 schema 6→7、协议只增可选 `open`/`count`；`pytest` 544 passed / 5 skipped、`npm test` 143 passed、双端构建通过。已过闸门（首检有 PLAYING 对局退出码 2，未绕过；对局结束后放行）并完成发版，health version=0.3.3、双端入口与 WSS 101 正常、健康检查 PASS；详情见 [v0.3.3-发布记录.md](v0.3.3-发布记录.md)。 |
| 2026-12-19 | **v0.3.4 掼蛋顺子恰好 5 张 + 手牌/大厅细节**：掼蛋顺子/同花顺由「≥5 张」收紧为恰好 5 张（竞技规则），后端 `patterns`/`wild`/`compare` 与合法动作枚举同步（`_iterSequenceSelections` 展开同点数各花色组合、`LEGAL_LIMIT` 240→1200）；前端整理态顺子列按牌实例选中、点整条在 legal 各花色组合间循环切换，`handColumns` 顺子固定 5 张；桌面/手机大厅每 30 秒自动刷新牌桌（隐藏暂停、回页补一次）。07 v0.5.2 规则与金用例同步（63→64）。`pytest` 545 passed / 5 skipped、`npm test` 146 passed；版本号两处升 `0.3.4`，schema v7 不变。已过闸门（首检有 PLAYING 对局退出码 2，未绕过；对局结束后放行）并完成发版，health version=0.3.4、双端入口与手机裸路径 200、WSS 101、健康检查 PASS；线上掼蛋 4 机器人整局走通（新规不卡死、正常结算）。详见 [v0.3.4-发布记录.md](v0.3.4-发布记录.md)。 |
| 2026-12-19 | **v0.3.5 任选出牌兜底 + 掼蛋跟牌/级牌修订**：三族在有具体出牌候选时追加不带 `count` 的 `open` 出牌动作，前端仅在不匹配候选时兜底提交，合法性与压牌由服务端判定；掼蛋跟牌/提交统一按桌面当前最大一手 `last_play` 比较；新增 `levelRank()` 修正打 2 时级牌/逢人配映射；动作条点名当前出牌人，广播异常隔离。07 v0.5.3、04/05 同步。`pytest` 550 passed / 7 skipped、`npm test` 156 passed；版本号两处升 `0.3.5`，schema v7 不变。已过闸门（11:08/11:15 两次退出码 0）并完成发版，health version=0.3.5、双端入口与手机裸路径 200、WSS 101、健康检查 PASS；线上掼蛋 4 机器人 14 局整场走通（`finished=true`、`pass_ace`、正常结算）。详见 [v0.3.5-发布记录.md](v0.3.5-发布记录.md)。 |
| 2026-12-19 | **v0.3.6 按牌实例选牌 + 已出完/接风提示 + 小牌角标**：手牌竖列改为点击哪张选哪张（同点数可逐张选 1..N，同花色副本不联动），出牌阶段非本人轮次不可点选；快照 schema 7→8 透传 `seats[].rank/report` 与 `trick.relay_seat`，显示「已出完 · 名次」「报 N」与「X 接风领出」（刷新/重连可恢复）；摊牌/回放/结算等只读小牌走 `CardFace.corner`（同一 SVG 左上 1/4），手牌保持整张。04/05 v0.8 与 `docs/manual.html` 同步。`pytest` 551 passed / 7 skipped、`npm test` 21 文件 169 passed；版本号两处升 `0.3.6`。已过闸门（18:49 预检与复检均退出码 0）并完成发版，health version=0.3.6、双端入口与手机裸路径 200、WSS 101、健康检查 PASS；线上掼蛋 4 机器人 14 局整场走通并结算。详见 [v0.3.6-发布记录.md](v0.3.6-发布记录.md)。 |
| 2026-12-20 | **W0 整理牌组合候选循环口径**（`docs(W0): hand combination organize design`）：用户 2026-12-20 提出整理牌按一次出一种方式（尤其 3–9 顺子窗口 34567→45678→56789）；经多轮确认拍板：保留点数/花色/主牌排序按钮，整理牌改为组合候选循环；候选按手牌结构生成（不判断合法性、逢人配不补位），范围掼蛋顺子/同花顺/连对/钢板/三带一/三带二/四带二/炸弹/天王炸、升级拖拉机/对子、拱猪对子；固定张数类型按窗口/核心逐条、点列循环同构变体，长度可变类型（炸弹、拖拉机）只保留最大组并可拆选；整理牌默认关闭、局内保持/候选失效回退、新一局/刷新关闭，点排序按钮退出整理；不改牌 ID、不发 WS、不改排序档持久化。落地：`05. UI设计规范.md` v0.9（§4.5.4/§4.9/§9.16/§6）、`改正错误.md` #21（并标 #16 旧口径被取代）、`06-实施计划.md` v0.5 §18C（W0–W2）、`step-prompts.md` v0.7（当前状态/目录/全局约定/附录/W0–W2）、本索引。**本步零代码改动，W1/W2 待实施。** |
| 2026-12-20 | **W1 整理牌组合候选循环前端**（`feat(W1): organize hand by combination candidates`）：新增 `utils/handCombos.ts`（三族候选/固定张数同构花色副本变体/长度可变最大组/逢人配不补位）、`composables/useHandOrganize.ts`（候选循环/候选失效回退/新局换房换族复位）；`HandCards.vue` 改为接收 `organizeCandidate`（固定张数组合列整组选中并循环变体、>5 张展开仍整组语义；炸弹/拖拉机先整组再拆选，拖拉机按对子组）；`RoomView`/`MobileRoomView` 按钮显示当前候选、无候选禁用、点排序按钮退出整理；排序档 localStorage 不变、整理态不持久化；候选不是出牌白名单，选中不匹配枚举时走 `open` 由服务端判定。`npm test`（23 文件 181 passed）、`npm run build`/`npm run build:mobile` 通过、后端 `pytest -q`（551 passed / 7 skipped）；后端/协议/schema 零改动。桌面四视口与手机 667×375 浏览器走局/视口验收留 W2，尚未发版。 |
| 2026-12-20 | **W2 整理牌组合候选循环统一验收**：三族桌面 1440/1280/1024/768 + 手机 667×375 浏览器走查通过；覆盖 3-9 顺子窗口、9 种掼蛋候选类型、固定张数同构变体、炸弹 6→5/5→4、升级拖拉机按对子拆、拱猪对子、逢人配不进组合列、排序退出、刷新关闭、无候选禁用、整理不发 WS、`open` 合规接受/非法拒绝；`npm test`（23 文件 182 passed）、双端构建通过、后端 `pytest -q`（551 passed / 7 skipped）；未改后端/协议/schema，已随 v0.3.7 发版。验收记录见 [W批次-整理牌组合循环-验收记录.md](W批次-整理牌组合循环-验收记录.md)。 |
| 2026-12-20 | **v0.3.7 W 批次整理牌组合候选循环发版**：提交 `bfde757`，版本号两处升 `0.3.7`，后端/协议/schema 零改动；已过闸门（12:20 预检与复检均退出码 0）并完成发版，health version=0.3.7、双端入口与手机裸路径 200、WSS 101、健康检查 PASS；线上掼蛋 4 机器人 20 局整场走通并结算。详见 [v0.3.7-发布记录.md](v0.3.7-发布记录.md)。 |
| 2026-12-20 | **试玩反馈：贡牌/还贡仅贡牌阶段显示 + 本局打几大号徽标**：`ExposedZone` 贡牌/还贡专属行与「贡」「还」角标只在 `tribute.open` 为真时显示，阶段结束后收起；桌面 `TableChips` 掼蛋「贡牌」胶囊仅贡牌阶段显示，「本局打」改为 `.table-chip-level` 大号金色主徽标（升级(双扣)/掼蛋共用）；手机顶栏新增 `.m-level-badge`（打 + 14px 金色数字，拱猪不显示）。仅前端展示层改动，后端/协议/schema 零改动。`npm test` 24 文件 188 passed、双端构建通过；本地 Playwright 桌面 1440 与手机 667×375 验证阶段内/外显示与无滚动（[level_tribute_verify.py](../.playwright-cli/level_tribute_verify.py)，截图 `shots/ui-level-*.png`、`shots/ui-tribute-active-*.png`）；05 §4.5.1/§4.5.2/§4.5.5/§4.9 与改正错误同步。 |
| 2026-12-20 | **试玩反馈（续）：手牌「点数」排序按本族牌点大小**：`utils/cards.ts` 新增 `levelRankOf`/`guandanPowerOf`/`shuangkouPowerOf`/`handPowerOf`，掼蛋按 王 > 级牌 > A..2（打 4 时级牌 4 在 A 前、2 最小），升级按 王 > 主级牌 > 副级牌 > 主花色 A..2 > 副牌 A..2（无主局 王 > 四色级牌 > A..2），拱猪 2 也是小牌；`compareHandKeys`/`buildHandColumns`/`buildComboColumns` 增可选 `levelRank`，`HandCards` 传 `wild.rank`，点数/花色/主牌档档内统一走牌力（主牌档保留主牌归拢）。仅前端展示层，后端/协议/schema 零改动。`npm test` 24 文件 198 passed、双端构建通过；本地 Playwright 桌面 1440 掼蛋打 4 / 升级打 7 主 ♠ DOM 顺序逐张校验（[sort_verify.py](../.playwright-cli/sort_verify.py)，截图 `shots/ui-sort-*.png`）；05 §4.5.4 与改正错误同步。 |
| 2026-12-20 | **试玩反馈（续 2）：掼蛋取消三带一**：后端 `patterns.py`/`wild.py`/`follow.py`/`capability.py` 移除 `triple_with_one`（牌型 12→11），3+1 不再构成牌型、不进候选、逢人配不得用于三带一；前端 `handCombos.ts` 移除三带一候选与类型；三带二/四带二/炸弹等不变。07 §3.3 牌型表、03 capability、04 open 示例、05 §4.5.4/§9.16、06、step-prompts、08 与 `docs/manual.html` 同步；旧记录回放的音效映射保留 `triple_with_one` 兼容。后端 `pytest -q` 551 passed / 7 skipped、前端 `npm test` 24 文件 198 passed、双端构建通过；本地 Playwright（[triple_one_verify.py](../.playwright-cli/triple_one_verify.py)）验证候选不含三带一、777+3 提交被服务端拒绝（截图 `shots/ui-triple-one-rejected-1440.png`）。 |
| 2026-12-20 | **v0.3.8 试玩修订批次发版**：提交 `2398bcb`，版本号两处升 `0.3.8`；本局打几大号徽标、贡牌/还贡仅贡牌阶段显示、手牌「点数」排序按本族牌点大小（掼蛋级牌/2、升级主牌序、拱猪 2 最小）、掼蛋取消三带一（牌型 12→11）。后端 551 passed / 7 skipped、前端 198 passed（24 文件）、双端构建通过；预检遇 1 个进行中对局，按闸门等待结束后复检退出码 0 放行，未绕过/未强制收桌；发版后 health version=0.3.8、双端入口与手机裸路径 200、WSS 101、健康检查 PASS，临时发布包已清理。详见 [v0.3.8-发布记录.md](v0.3.8-发布记录.md)。 |
