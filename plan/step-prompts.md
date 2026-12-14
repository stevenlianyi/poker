# 好友扑克 · 分步实施提示语

> 状态：v0.1（2026-12-12）
> 配套：[00-总体规划.md](00-总体规划.md)、[05. UI设计规范.md](05.%20UI设计规范.md)、[07-规则细则.md](07-规则细则.md)、[README.md](README.md)
> 01–04、06 尚未写，由 **S0** 产出；本文件只定义**执行顺序与验收口径**，不定义规则、字段与接口的最终形状。冲突时以 `07`（规则）、`02`（表）、`04`（接口）、`05`（视觉）为准，且先改文档再改代码。
>
> **使用方法**：每一步**单独开一个新对话**，把该步 `text` 围栏内的提示语整段复制过去。
> 前一步验收未通过，不要开始下一步；每步结束统一输出**改动文件清单 + 验收结果 + 遗留问题**。

## 当前状态

| 步骤 | 范围 | 里程碑 | 状态 |
| --- | --- | --- | --- |
| S0 | 文档补齐（01/02/03/04/06）与口径冻结 | M0.5 | ✅ 2026-12-12 |
| S1 | 仓库骨架与后端空跑 | M1 | ✅ 2026-12-12 |
| S2 | 表定义与生成链路（USER_BASIC + 14 张 pk_*） | M1 | ✅ 2026-12-12 |
| S3 | 账号接入与 JWT | M1 | ✅ 2026-12-12 |
| S4 | 好友群实体与数据隔离 | M1 | ✅ 2026-12-12 |
| S5 | 规则族注册、模板与快照 | M1 | ✅ 2026-12-12 |
| S6 | 房间与实时骨架（座位/邀请码/聊天/观战/重连） | M1 | ✅ 2026-12-12 |
| S7 | 前端骨架与设计系统（登录/群/大厅/规则页） | M1 | ✅ 2026-12-12 |
| S8 | 拱猪引擎（后端，M2 核心） | M2 | ✅ 2026-12-12 |
| S9 | 牌桌前端通用骨架 + 拱猪联调 | M2 | ✅ 2026-12-12 |
| S10 | 升级(双扣)引擎与牌桌差异 | M3 | ✅ 2026-12-13 |
| S11 | 掼蛋引擎与牌桌差异 | M3 | ✅ 2026-12-13 |
| S12 | 战绩、统计、排行与回放 | M4 | ✅ 2026-12-13 |
| S13 | 皮肤（内置牌组托管 + 管理页只读） | M4 | ✅ 2026-12-13 |
| S14 | 部署、发版与运维 | M5 前 | ✅ 2026-12-13 |
| S14A | 音效系统（自制 CC0 合成音，纯前端） | M5 前 | ✅ 2026-12-13 |
| S15 | 群内试玩、问题台账与发布 | M5 | ⬜ 未开始 |
| I0 | 拱猪计分与赢家口径修正 | M6 · 修正批次 | ✅ 2026-12-14（I6 回归） |
| I1 | 牌面文字与手牌整理 | M6 · 修正批次 | ✅ 2026-12-14（I6 回归） |
| I2 | 拱猪亮牌阶段「不亮牌」选项 | M6 · 修正批次 | ✅ 2026-12-14（I6 回归） |
| I3 | 桌面骨架对齐 majiang + 桌面摊牌展示（三族通用） | M6 · 修正批次 | ✅ 2026-12-14 |
| I3A | 移动端独立客户端（`mobile.html` → `/pokermobile/`） | M6 · 修正批次 | ✅ 2026-12-14（I6 回归：双端构建、四视口/横竖屏与线上两前缀已验证） |
| I4 | 升级跟牌部分缺门无出牌按键 | M6 · 修正批次 | ✅ 2026-12-14 |
| I5 | 升级亮主「不亮主」体验确认 | M6 · 修正批次 | ✅ 2026-12-14 |
| I6 | 验收与回归 | M6 · 修正批次 | ✅ 2026-12-14 |

> 每完成一步：回写本表状态、`plan/README.md` 的文档状态与变更记录；文档先行，代码随后。
>
> I0–I6 为试玩问题修正批次，问题台账见 [改正错误.md](改正错误.md)；每步的「必须先读」均含该文档对应条目，实现前先按条目核对根因。
>
> **I3A 起手机端改走独立客户端**（`mobile.html` → `/pokermobile/`，05 §4.9）。S7/S9/S15 里「375×667 与 667×375 完成整场」的验收口径只代表当时桌面入口自带的窄屏单列版，不再是现行口径；现行口径为「桌面 1440/1280/1024/768 完成整场 + 手机 667×375 横屏完成整场、375×667 出横屏引导」。

## 全局约定（每步都适用）

| 项 | 约定 |
| --- | --- |
| 代码根 | `d:/StevenLianData/0301. Private Project/gitData/poker/code/` |
| 文档根 | `d:/StevenLianData/0301. Private Project/gitData/poker/plan/` |
| 后端根 | `code/backend/src/`（所有命令在此目录执行） |
| 前端根 | `code/frontend/` |
| 配置 | `config/basicSettings.py` 只放默认值；`config/localSettings.py` 结构照抄 majiang：env 覆盖默认值、按环境分组、口令不落默认；生产路径与凭据一律走环境变量注入 |
| Python | 3.11+；venv 建在 `code/backend/.venv`；启动 `python -m uvicorn main.app:app --port 8010` |
| Node | 20+；桌面 `npm run build` → `code/frontend/dist`（`/pokerapp/`）；手机 `npm run build:mobile` → `code/frontend/dist-mobile`（`/pokermobile/`） |
| MySQL | 8.0；库 `poker_data` / 测试 `poker_test`；账号 `pkapp`；utf8mb4 |
| 表定义 | `code/backend/src/database/*.txt` 唯一数据源；`auto_generated/` 禁止手改 |
| 数据访问 | 只经 `common/mysqlCommon.py`；**禁止裸 SQL 与 ORM**；无外键 |
| 账号 | contentHub（`A0A0/A3A0/A5A0/A6A0/A9A0`，成员校验参考 `AIA0`）+ `USER_BASIC` + 本地 JWT；不自建账号表 |
| 群 | 所有群域查询必须带 `groupID`；跨群 403；**唯一例外**是凭 6 位邀请码入房 |
| 邀请码 | `^[1-9][0-9]{5}$`，全局唯一，房关闭即失效 |
| 命名 | 协议/规则 JSON `snake_case`；DB 列 `camelCase`（`recID`/`delFlag`/`regYMDHMS` 风格）；族标识 `shuangkou` / `gongzhu` / `guandan` |
| 时间 | DB 列 `VARCHAR(16)`，Asia/Shanghai；WS 倒计时用 epoch 秒 |
| REST | 后端前缀 `/api`；部署时 Nginx 以 `/pokerapi/` 去前缀转发；桌面资源基准 `/pokerapp/`，手机端资源基准 `/pokermobile/` |
| WS | `/ws/rooms/{room_code}?token=...`；信封 `{type, data, seq, ts}`；`seq` 按房间单调递增，重连带 `lastSeq` 取整包快照后补增量 |
| 快照 | `state.snapshot` 固定含 `room / seats / self_seat / legal / turn / deadline / lastSeq / schemaVersion`；三族差异放 `game` 子对象；`deadline` 仅限时开启时非空 |
| 消息名 | 客户端 `room.join`、`seat.take`、`seat.leave`、`seat.ready`、`game.start`、`game.action`、`room.chat`、`room.close`、`spectate.target`、`ping`；服务端 `room.welcome`、`state.snapshot`、`event.*`、`error`、`pong`。S0 固化进 04，后续不得改名 |
| 错误体 | `{"code":"...","message":"...","detail":{}}`；HTTP 状态与 `code` 的映射由 04 定义 |
| 权威判定 | 合法性与大小全部服务端算；前端只消费 `legal.actions` / `legal.cards`，不得本地推断规则 |
| 限时 | 默认 `turnTimeout.enabled=false`：不下发 `deadline`、不显示倒计时、不自动出牌、不判逃跑；开启只接受 10–120 秒 |
| 观战 | 满座才可观战；一人只跟随 1 名在座玩家；每座最多 10 人；只存内存不落库；断线保留 60 秒 |
| 客队 | 凭码直接进房（**不需要房主审批**），可入座、可聊天；不能开桌、不能看该群列表/战绩 |
| 桌面布局 | 牌桌桌面骨架（单行顶栏 / 观战条 / 毡面 + 内层出牌矩形 / 四席位 / 底部手牌 / 浮层动作条 / 浮层聊天）一律以 `05. UI设计规范.md` §4.5.1 为准，参照 `majiang` 实现；骨架改版只在 I3 落地，I0–I2、I4、I5 不得顺手改，I6 按 §4.5.1 逐项验收。手机端不适用此骨架，另出独立客户端（`mobile.html`，05 §4.9，见 I3A） |
| 货币 | 全栈不得出现筹码、房卡、充值、上下分、金币、彩池等字样或图标 |
| 版本 | `config/basicSettings.py` 的 `VERSION` 为唯一权威，前端 `package.json` 与登录页镜像 |
| 测试 | 后端 `pytest`；前端 `npm run build`（S14A 起含 `npm run test`；I3A 起另需 `npm run build:mobile`）；规则金用例以 `07 §5.4` 为准，一条不通即不验收 |
| 提交 | 每步一个可回退 commit：`feat(S8): gongzhu engine and gold cases`；不混无关格式改动 |
| 依赖方向 | `main → processor → (game \| common)`；`realtime → (game \| common)`；`game` 不得 import 上层、不得触库、不得读环境变量 |

## 目录

- S0 · 文档补齐与口径冻结
- S1 · 仓库骨架与后端空跑
- S2 · 表定义与生成链路
- S3 · 账号接入与 JWT
- S4 · 好友群实体与数据隔离
- S5 · 规则族注册、模板与快照
- S6 · 房间与实时骨架
- S7 · 前端骨架与设计系统
- S8 · 拱猪引擎
- S9 · 牌桌前端通用骨架与拱猪联调
- S10 · 升级(双扣)引擎与牌桌差异
- S11 · 掼蛋引擎与牌桌差异
- S12 · 战绩、统计、排行与回放
- S13 · 皮肤（内置牌组托管 + 管理页只读）
- S14 · 部署、发版与运维
- S14A · 音效系统（自制 CC0 合成音，纯前端）
- S15 · 群内试玩、问题台账与发布
- I0 · 拱猪计分与赢家口径修正
- I1 · 牌面文字与手牌整理
- I2 · 拱猪亮牌阶段「不亮牌」选项
- I3 · 桌面骨架对齐 majiang 与桌面摊牌展示（三族通用）
- I3A · 移动端独立客户端（`mobile.html` → `/pokermobile/`）
- I4 · 升级跟牌部分缺门无出牌按键
- I5 · 升级亮主「不亮主」体验确认
- I6 · 验收与回归

---

## S0 · 文档补齐与口径冻结

> **什么时候做**：现在。后续所有步骤以本步结论为准。文档量大，可拆 2–3 次提交（01/02 → 03/04 → 06），但作为同一步统一验收。

````text
【好友扑克 · S0 · 文档补齐与口径冻结】

## 目标
把 plan/ 补齐到 01–04、06 五份可执行文档，冻结表名/字段/接口/WS 消息/族能力/步骤边界。不改任何代码，不建 code/backend。

## 前置
无。当前仓库已有 plan/00、05、07、README 与 code/frontend/public/cards/cc0-classic（56 个 SVG 与许可文件）。

## 必须先读
- plan/00-总体规划.md 全文
- plan/05. UI设计规范.md 全文
- plan/07-规则细则.md 全文（0.4/0.5、1.1–1.11、2.1–2.11、3.1–3.10、4、5.1–5.4、6）
- plan/README.md、docs/系统总览.md、code/README.md
- 参考实现（只读）：../../majiang/plan/{01,02,03,04,06}-*.md 与 ../../majiang/code/backend/src/{database,common,realtime,main}

## 任务
1. 写 01-系统架构设计.md：分层与调用方向（main → processor → game|common；realtime → game|common；game 不得反向依赖）、目录映射、账号链路、群上下文、数据访问红线、连接池参数、单进程与房态内存边界（重启只丢未结算的一局）、部署拓扑（Nginx + systemd + MySQL + 账号服务）、日志与健康检查。
2. 写 02-数据库设计.md：USER_BASIC（44 列，与 contentHub 一致，不改列）+ 14 张 pk_*：
   pk_group、pk_group_member、pk_user_pref、pk_rule_family、pk_rule_template、pk_room、pk_game、pk_game_player、pk_game_round、pk_room_message、pk_audit_log、pk_skin、pk_skin_asset、pk_schema_version。
   逐表字段/类型/默认值/索引/JSON 列/软删；`pk_room.roomCode CHAR(6) UNIQUE`、`ruleSnapshot JSON`；`pk_game.ruleSnapshot` 与 `seed`；`pk_game_round.eventsJson` 供回放；时间列一律 VARCHAR(16)；无外键；生成器约束（单空格、无 Tab、COMMENT 无 % 与 #、首列 recID INT）；种子清单。
3. 写 03-规则族设计.md：registry 与三族 capability（decks/players/patterns/actions/params/switches/scoring）、模板 schema（snake_case）、快照结构 `{snapshotVersion, ruleFamilyCode, templateID, params, frozenAt}`、三套预置模板（升级·标准 2 副 / 拱猪·两副 1000 分 / 掼蛋·标准）、引擎契约（纯函数、无 IO、不触库）、族差异只走 capability。
4. 写 04-协议设计.md：REST 资源与字段（auth/groups/rules/rooms/history/skins/health）、错误码表、WS 握手与信封、客户端消息与服务端事件全表（含三族亮牌/贡牌/扣底/出牌/结算/收桌）、state.snapshot 形状、lastSeq 增量、观战、聊天、限时、邀请码、客队权限。
5. 写 06-实施计划.md：S1–S15 的交付物、验收、测试矩阵、发版与回滚，与本文步骤一一对应。
6. 口径核对与统一（发现冲突先改文档）：
   - 05 的 56 个 card_key 与 07 §1.1 的 rank 映射（2→15、J→11、Q→12、K→13、A→14、小王 16、大王 17）必须一致；
   - 00 §11 写“52 条金用例”、README 写 v0.3.2/1005 行，而 07 实为 v0.3.8/1040 行且 §5.4 条数更多——统一计数与版本口径并回写三处；
   - 00 §9 的 M0 版本号与 README 对齐；
   - 掼蛋过 A：默认“头游 + 队友非末游即过”，把“必须双下”写成开关；作为 ❓ 遗留记录，不阻塞后续。
7. 更新 plan/README.md 的文档状态与变更记录；00 §12 索引去掉“待写”。
8. 输出“冻结清单”：表名/字段名/端点/WS 消息名/capability 字段/错误码，后续步骤不得擅自改名。

## 验收清单
- [ ] 01–04、06 均存在，plan/ 内相对链接无死链；README 状态表与变更记录已更新。
- [ ] 02 表数 = USER_BASIC + 14 张 pk_*；roomCode CHAR(6) UNIQUE；全部时间列 VARCHAR(16)；无外键。
- [ ] 04 的每个端点都能在 02 找到落地表；每个错误码都有触发场景。
- [ ] 04 的客户端消息/服务端事件覆盖三族的亮牌、贡牌、扣底、出牌、结算、收桌与重连。
- [ ] 03 的 capability 字段 snake_case，与 05/07 的能力一致，无“文档里没有、代码里冒出来”的开关。
- [ ] 05 的 56 个 card_key 与 07 rank 映射无冲突。
- [ ] 金用例计数在 00 / README / 07 三处一致。
- [ ] 未决问题 ≤5 条，且不阻塞 S1。

## 硬约束
- 只改 plan/ 与 docs/ 下的 .md；不建 code/backend、不装依赖、不跑构建。
- 规则语义只引用 07 章节号，不复述条文；冲突以 07 为准。
- 不新增玩法，不加任何货币相关字段。
- 不擅自改表名前缀 `pk_`、族标识、邀请码正则。

## 完成后必须输出
1. 改动文件清单（路径 + 改了什么）。
2. 验收结果（逐条勾选 + 关键 grep/链接检查结果）。
3. 遗留问题（未决项、需要用户拍板处）。
````

---

## S1 · 仓库骨架与后端空跑

> **什么时候做**：S0 通过后。此步不接 MySQL、不含业务逻辑，只保证“能起来、能退出、能测”。

````text
【好友扑克 · S1 · 仓库骨架与后端空跑】

## 目标
建立 code/backend/src 分层骨架与可运行空服务：/api/health、统一错误体、配置与日志、静态托管占位、pytest 基线。

## 前置
S0 通过；git 工作区干净；Python 3.11、Node 20 可用。

## 必须先读
- plan/01-系统架构设计.md（分层、目录映射、可观测性）
- plan/04-协议设计.md（错误体、/api/health）
- code/README.md、docs/系统总览.md
- ../../majiang/code/backend/src/{main/app.py, main/api/router.py, config/basicSettings.py, config/localSettings.py, common/loggingCommon.py, common/miscCommon.py, pytest.ini}

## 任务
1. 建目录与 `__init__.py`：main/api、processor、game/families、realtime、common、config、schemas、database、tools、tests；`code/backend/log/`、`code/backend/data/` 各放 `.gitkeep`。
2. `config/basicSettings.py`：`VERSION="0.1.0"`、BACKEND_DIR/CODE_DIR/LOG_DIR/DATA_DIR、`PUBLIC_URL="/pokerapp"`、`API_PREFIX="/api"`、SECRET_KEY/TOKEN_TTL_HOURS、CORS、ACCOUNT_*（URL/注册开关/找回开关/角色映射）、turnTimeout 默认、SPECTATE_*（10/40/60）、CHAT_*、邀请码正则常量；环境变量前缀 `POKER_`。
3. `config/localSettings.py`：照抄 majiang 的结构与命名（env 覆盖层、local/test/prod 分组），口令不进默认值。
4. `common/miscCommon.py`：`nowYMDHMS()`（Asia/Shanghai，`%Y-%m-%d %H:%M:%S`）、JSON 序列化与空值归一、`maskLogin`。
5. `common/loggingCommon.py`：控制台 + `log/poker.log` RotatingFileHandler，`requestID`，接管 uvicorn 日志。
6. `main/app.py`：FastAPI(title/version)、CORS、挂 router、`GET /api/health`、`/api/*` 未知路径返回 JSON 404、存在 dist 时把 `/pokerapp` 挂为静态目录；启动打印版本与配置摘要（不打印口令）。
7. `schemas/common.py`：`ApiError{code,message,detail}`；统一异常处理器。
8. `main/deps.py`：`current_user` 占位（401 UNAUTHORIZED），S3 再实现。
9. `requirements.txt`（fastapi、uvicorn[standard]、pydantic v2、PyJWT、pymysql、DBUtils、python-multipart、pytest、httpx，锁定主版本）、`pytest.ini`、`tests/conftest.py`、`tests/test_health.py`、`tests/test_errors.py`。
10. `.env.example`；`.gitignore` 补 `code/backend/log/`、`code/backend/data/`、`.venv/`、`dist/`、`node_modules/`。
11. README 增加“本地启动”段（`cd code/backend/src && python -m uvicorn main.app:app --port 8010`）。

## 验收清单
- [ ] 服务启动成功；`curl /api/health` 返回 `{"ok":true,"version":"0.1.0",...}`。
- [ ] `curl /api/nope` 返回 404 JSON（`code=NOT_FOUND`），不是 HTML。
- [ ] `pytest -q` ≥2 passed；`python -c "import main.app"` 不连库、不报缺依赖。
- [ ] `grep -rn "pymysql\|mysqlCommon" main processor` 无命中。
- [ ] 目录结构与 code/README.md 一致，不存在 `code/backend/*.py`。
- [ ] 日志只写 `code/backend/log/poker.log`，仓库内无新增运行期文件。

## 硬约束
- 不建业务表、不写 MySQL、不实现登录。
- game/ 不得 import main/processor/realtime。
- 运行期产物不得进 git。
- 一个 commit：`chore(S1): backend skeleton and health endpoint`。

## 完成后必须输出
1. 改动文件清单。
2. 验收结果（命令 + 实际输出摘要）。
3. 遗留问题（依赖版本告警、静态托管待定项）。
````

---

## S2 · 表定义与生成链路

> **什么时候做**：S1 通过后。数据库先行，后续所有数据层改造依赖本步。

````text
【好友扑克 · S2 · 表定义与生成链路】

## 目标
落地 USER_BASIC 与 14 张 pk_*.txt，跑通 mysqlCodeGenerator → mergeMysqlCommon → initTables → seedPresets 全链路；空库可建表、可灌种子，mysqlCommon 成为唯一数据入口。

## 前置
S1 通过；本机 MySQL 8.0 可用；已建空库 poker_data、poker_test 与账号 pkapp（utf8mb4）。

## 必须先读
- plan/02-数据库设计.md 全文（生成器约束、表定义、索引、种子）
- plan/01-系统架构设计.md（数据访问红线、连接池）
- ../../majiang/code/backend/src/{database/mysqlCodeGenerator.py, database/*.txt, common/mysqlHandle.py, common/mysqlCommon.py, tools/genTableCode.ps1, tools/mergeMysqlCommon.py, tools/initTables.py, config/mysqlSettings.py}

## 任务
1. 复制 `database/mysqlCodeGenerator.py`（保留版本头，不改生成逻辑）。
2. 按 02 逐字写 `database/userBasic.txt` + 14 个 `pk_*.txt`；检查：单空格、无 Tab、COMMENT 无 % 与 #、首列 `recID INT AUTO_INCREMENT PRIMARY KEY`。
3. 写 `database/indexes.txt`（按 02 索引表）。
4. `config/mysqlSettings.py`：local/test/prod 映射、dbW/dbR、口令只取环境变量、`MYSQL_SKIP_CONNECT=1` 时 `mysqlDB=None`。
5. `common/mysqlHandle.py`：DBUtils.PooledDB（blocking=True、ping=1）、begin/commit/rollback、ping 失败重连一次。
6. `common/mysqlCommon.py`：生成区标记 + 手写 USER_BASIC 7 函数（同名同签名）+ `transaction()` + `normalizeJsonValue4DB` + JSON 列清单 + 表名常量。
7. `tools/genTableCode.ps1`、`tools/mergeMysqlCommon.py`、`tools/initTables.py`、`tools/seedPresets.py`。
8. 种子：3 族（shuangkou/gongzhu/guandan）+ 3 套预置模板（JSON 来自 03，`presetFlag='1'`）+ 内置皮肤 `cc0-classic`。
9. 执行生成 → 合并 → 建表 → 种子；写入第一条 `pk_schema_version`。
10. 测试：`tests/test_mysql_common.py`（无库或 `MYSQL_SKIP_CONNECT=1` 时 skip），覆盖 JSON 空串归一与事务回滚。

## 验收清单
- [ ] `SHOW TABLES` = USER_BASIC + 14 张 pk_*。
- [ ] `SHOW CREATE TABLE pk_room`：`roomCode CHAR(6) UNIQUE`、`recID INT AUTO_INCREMENT`。
- [ ] `SHOW CREATE TABLE USER_BASIC` 列数与 contentHub 一致（44 列）。
- [ ] `pk_rule_family` = 3 行；`pk_rule_template` 预置 = 3 行；`pk_skin` 内置 = 1 行。
- [ ] `initTables.py` 连跑两次不报错、不丢数据。
- [ ] 插入 `ruleSnapshot=''` 不报 3140（normalizeJsonValue4DB 生效）。
- [ ] `MYSQL_SKIP_CONNECT=1 python -c "import common.mysqlCommon"` 不阻塞、不建连。
- [ ] 生成 → 合并重跑两次，手写区无 diff。

## 硬约束
- 只走 `readFromFile()` 路径（`-i pk_xxx.txt`），禁止原生 DDL。
- 禁止 DROP、禁止手改 `auto_generated/`。
- 业务层禁止裸 SQL；无 ORM；无外键。
- 口令不写进代码/文档/日志；时间列统一 VARCHAR(16)。
- 一个 commit：`feat(S2): table definitions and code generation pipeline`。

## 完成后必须输出
1. 新增/修改文件清单。
2. 生成与建表命令 + 输出摘要（表数、种子数、版本记录）。
3. 遗留问题（未实现的手写查询、生成器告警）。
````

---

## S3 · 账号接入与 JWT

> **什么时候做**：S2 通过后。先打通“能登录”，再谈群与业务。

````text
【好友扑克 · S3 · 账号接入与 JWT】

## 目标
登录/注册/找回口令/改密/登出全部转发 contentHub 账号服务；登录成功后同步 USER_BASIC 并签发本地 JWT。本地不校验口令、不建账号表。

## 前置
S2 通过；账号服务可达（`ACCOUNT_SERVICE_URL`，默认 http://127.0.0.1:8160/acis）；有可用测试账号。

## 必须先读
- plan/04-协议设计.md（认证、注册与找回口令、错误码）
- plan/01-系统架构设计.md（账号链路）
- plan/02-数据库设计.md 的 USER_BASIC
- ../../majiang/code/backend/src/{common/accountClient.py, common/securityCommon.py, processor/accountService.py, main/api/auth.py, main/deps.py}

## 任务
1. 移植 `common/accountClient.py`：CMD 常量、30 秒超时、异常收敛（不可用 → 503）。
2. `common/securityCommon.py`：HS256，`sub=loginID`、`role`、`iat/exp`，签发与校验。
3. `processor/accountService.py`：login、syncUserBasic（存在则只更新差异、不存在则插入）、register、logout、changePassword、resetPassword、verifyCode、options；角色映射（账号服务管理员 → admin，其余 member）。
4. `main/api/auth.py`（按 04）：`POST /api/auth/login|register|logout|password|password/reset|verify-code`、`GET /api/auth/me|options`。
5. `main/deps.py`：`current_user`、`require_admin`；JWT 失效统一 401。
6. 验证码限流：60 秒冷却、5 次失败锁定（进程内计数）。
7. `.env.example` 补 `ACCOUNT_*`、`SECRET_KEY`；启动只打印账号服务可达性，不阻塞。
8. 测试用 monkeypatch 假账号服务，覆盖成功/失败/不可用/注册关闭/验证码错误。

## 验收清单
- [ ] 正确账号口令 → `token + user`（**不含群列表**，S4 才有）。
- [ ] 错误口令 → `ACCOUNT_AUTH_FAILED`，不泄露账号是否存在。
- [ ] 账号服务停机 → 503 `ACCOUNT_SERVICE_UNAVAILABLE`，USER_BASIC 无新增。
- [ ] 首登插入 USER_BASIC、二次登录无变化字段不 update。
- [ ] JWT 篡改/过期 → 401。
- [ ] `grep -rn "passwd\|password" log/` 无明文口令；响应不回显口令。
- [ ] 注册开关关闭 → 403 且账号服务零调用；未发码/错码/重复账号分别命中 04 的错误码。
- [ ] 重置口令后旧口令失败、新口令成功；同一验证码二次提交失败。
- [ ] options 与实际开关一致；冷却与锁定生效。

## 硬约束
- 本地绝不校验口令；passwd 不进日志、不回显、不落库。
- 不新增账号表；USER_BASIC 44 列不改。
- JWT 不放群信息；账号服务异常不得产生半登录状态（不签 token）。
- 一个 commit：`feat(S3): account service integration and JWT`。

## 完成后必须输出
1. 文件清单。
2. 验收结果（一次真实登录的请求/响应摘要，已脱敏）。
3. 遗留问题（角色命名差异、注册开关、验证码通道）。
````

---

## S4 · 好友群实体与数据隔离

> **什么时候做**：S3 通过后。先把隔离跑通，再改业务端点。

````text
【好友扑克 · S4 · 好友群实体与数据隔离】

## 目标
实现 pk_group / pk_group_member / pk_user_pref 的读写与权限校验，提供群与成员接口，把“群上下文”固化为 deps，并落审计。

## 前置
S3 通过（JWT 可用）。

## 必须先读
- plan/01-系统架构设计.md（群上下文、数据访问）
- plan/04-协议设计.md（群与用户偏好端点）
- plan/02-数据库设计.md（三张表字段与索引）
- plan/00-总体规划.md §3、§4.2

## 任务
1. `processor/groupService.py`：
   - createGroup（创建者 OWNER + 成员记录 + pref.lastGroupID，单事务）
   - listMyGroups（join member，状态 ACTIVE）、getGroup、updateGroup（owner/admin）
   - listMembers、addMember（账号服务校验，04 定义；参考 AIA0，并同步 USER_BASIC）、updateMember、removeMember
   - transferOwner（同一事务，owner 唯一）
   - assertMember(loginID, groupID) / assertGroupAdmin
2. `main/api/groups.py`（按 04）：群列表/创建/详情/修改/成员增删改/转让/用户偏好。
3. `main/deps.py`：`current_group`（从路径或 query 解析 + 校验成员）、`require_group_admin`、`require_system_admin`。
4. 审计写 `pk_audit_log`：GROUP_CREATE / GROUP_UPDATE / MEMBER_ADD / MEMBER_UPDATE / MEMBER_REMOVE / OWNER_TRANSFER。
5. `tools/bootstrapGroup.py`：按 `--owner/--name/--code` 建首个群（幂等）。
6. 测试：隔离矩阵（成员/非成员/跨群/admin/owner）。

## 验收清单
- [ ] 建群返回 group；成员表有 OWNER；`pk_user_pref.lastGroupID` 已写。
- [ ] 同一 groupCode 重复创建 → 409（或幂等返回，二选一并保持一致）。
- [ ] 添加不存在账号 → `ACCOUNT_USER_NOT_FOUND`；已在群 → 400。
- [ ] 非成员 `GET /api/groups/{code}` → 403 `NOT_GROUP_MEMBER`。
- [ ] 非 admin 增删成员 → 403 `NOT_GROUP_ADMIN`；owner 不能被移除。
- [ ] 转让后新旧 owner 角色正确且 owner 唯一。
- [ ] 群停用后房间/模板/皮肤接口返回 `GROUP_DISABLED`。
- [ ] 审计记录存在且 detailJson 可解析。
- [ ] 跨群错误不泄露资源是否存在（统一文案）。

## 硬约束
- 群域查询必须 SQL 带 groupID，不得内存过滤。
- 禁止数据库外键；关系由事务保证。
- 成员角色只允许 OWNER / ADMIN / MEMBER。
- 一个 commit：`feat(S4): groups, members and data isolation`。

## 完成后必须输出
1. 文件清单。
2. 验收结果（隔离用例的命令与结果）。
3. 遗留问题（成员邀请方式、owner 转让 UI）。
````

---

## S5 · 规则族注册、模板与快照

> **什么时候做**：S4 通过后。本步只做“族注册 + 参数校验 + 快照冻结”，不写玩法引擎。

````text
【好友扑克 · S5 · 规则族注册、模板与快照】

## 目标
注册三族（shuangkou / gongzhu / guandan），落地 capability 与参数 schema、模板 CRUD（预置只读、群模板可复制可改）、开桌参数校验与规则快照冻结。

## 前置
S4 通过；03-规则族设计.md 已冻结（S0 产出）。

## 必须先读
- plan/03-规则族设计.md 全文
- plan/00-总体规划.md §4.3、§5.3、D6
- plan/02-数据库设计.md 的 pk_rule_family / pk_rule_template / pk_room.ruleSnapshot
- plan/07-规则细则.md §0.4、§0.5，以及三族“变体开关/开桌参数”小节（1.10、2.9、2.11、3.9）
- ../../majiang/code/backend/src/{game/families/registry.py, processor/ruleService.py, main/api/rules.py, schemas/rule.py}

## 任务
1. `game/families/registry.py`：`register(family)` / `get(code)` / `list_families()`；导入期自检 capability 完整（字段、默认值、类型、范围）；每族带 `ready` 标志，引擎未实现前为 `false`（S8/S10/S11 逐个置 true），`game.start` 据此拒绝。
2. 三族包 `game/families/{shuangkou,gongzhu,guandan}/`，每包含 `capability.py`、`presets.py`、`params.py`：声明 `familyCode、displayName、decks、players、patterns、actions、params[]、switches[]`；参数项含 `{key,type,min,max,enum,default,label,scope}`，全部 snake_case。
3. `processor/ruleService.py`：
   - 列族/列模板（预置 `presetFlag='1'` 只读 + 本群模板）
   - 建模板/改模板/停用/复制预置到群（记录创建者）
   - `buildSnapshot(familyCode, templateID, overrides)`：读模板 → 合并默认 → 逐项校验 → 生成 `{snapshotVersion:1, ruleFamilyCode, templateID, templateName, params, frozenAt}`
   - 校验：未知参数 `RULE_PARAM_UNKNOWN`；越界/类型错 `RULE_PARAM_OUT_OF_RANGE`；跨字段冲突 `RULE_PARAM_CONFLICT`
   - 限时独立处理（07 §0.5）：模板**不存** `turnTimeout`，此处只提供 `validateTurnTimeout()`（`enabled=false` 忽略 seconds，`enabled=true` 仅 10–120），由 S6 的 `game.start` 合并进本场快照
4. `main/api/rules.py`（按 04）：族列表、模板列表/详情/创建/修改/停用/复制、快照预览。
5. 种子校对：`seedPresets.py` 的 3 套预置与 03 §预置模板逐字段一致。
6. 测试：三族参数矩阵、预置不可改、未知字段、上下界、快照冻结（改模板不影响已生成快照）。

## 验收清单
- [ ] `GET /api/rules/families` 返回 3 族，capability 可解析，无未声明开关；三族 `ready=false`。
- [ ] `ready=false` 的族可开桌但 `game.start` 返回 `RULE_ENGINE_NOT_READY`（S6 验证）。
- [ ] 预置模板不可改（403/`TEMPLATE_READONLY`），复制到群后可改。
- [ ] 非法参数逐项返回具体字段与原因，不整包 500。
- [ ] `turnTimeout={enabled:true,seconds:9}` 与 `121` 被拒；`enabled:false,seconds:0` 通过；模板 JSON 中不出现 `turnTimeout` 键。
- [ ] 快照生成后修改模板，旧快照逐字节不变。
- [ ] 非本群模板不可见；跨群引用 → 403。
- [ ] `pytest` 覆盖三族参数校验且全绿。

## 硬约束
- 族差异只通过 capability 表达，路由里禁止 `if family == "..."`。
- 快照只增字段不删字段；生成后不可变。
- 不实现玩法引擎、不做结算。
- 一个 commit：`feat(S5): rule family registry, templates and snapshots`。

## 完成后必须输出
1. 文件清单（每族 capability/presets/params）。
2. 验收结果（参数校验矩阵与快照冻结证据）。
3. 遗留问题（尚缺的族能力、需要用户确认的参数默认值）。
````

---

## S6 · 房间与实时骨架

> **什么时候做**：S5 通过后。本步打通“开空房、进房、聊天、观战、重连”，开局因无引擎而被明确拒绝。

````text
【好友扑克 · S6 · 房间与实时骨架】

## 目标
实现房间 REST、6 位邀请码、RoomActor 内存房态、WS 握手与快照、座位/准备/聊天/观战/重连/收桌；`game.start` 在引擎未就绪时返回 `RULE_ENGINE_NOT_READY`。

## 前置
S5 通过；04 的 WS 消息表已冻结。

## 必须先读
- plan/04-协议设计.md（房间资源、WS 信封、消息与事件、错误码、断线重连）
- plan/01-系统架构设计.md（RoomActor 生命周期、单进程边界）
- plan/00-总体规划.md §4.4、§5.2、D4、D13
- plan/05. UI设计规范.md §4.5.3（状态表现，供快照字段设计）
- ../../majiang/code/backend/src/{processor/roomService.py, realtime/room.py, realtime/manager.py, realtime/snapshot.py, realtime/persist.py, main/ws.py}

## 任务
1. `processor/roomService.py`：createRoom（校验群成员 + 模板可见 → `buildSnapshot` → 邀请码随机 6 位、冲突重试 ≤5 → 写 pk_room → 注册 Actor）、listRooms（本群 OPEN/PLAYING）、getByCode（**不校验群成员**）、closeRoom（房主 / 群主 / 群管理员）。
2. `realtime/manager.py`：`code → RoomActor`；按需从 pk_room + 快照恢复；启动时把残留的 OPEN/PLAYING 房按 01/02 定义置为中断并关闭，避免幽灵房。
3. `realtime/room.py`：4 槽位、按 loginID 的连接列表、`asyncio.Lock`、ready 集合、聊天令牌桶、观战绑定（一人一目标、每座 10、保留 60 秒）、`closed`/`finalized`、turnTimeout 定时器框架（`enabled=false` 时不建定时器）。
4. `realtime/snapshot.py`：`state.snapshot` 固定字段（room / seats / self_seat / legal / turn / deadline / lastSeq / schemaVersion）；无引擎时 `game` 为空、`legal.actions=[]`、座位只给 `hand_count`。
5. `main/ws.py`：`/ws/rooms/{room_code}?token=...`；首帧 `room.welcome`；信封 `{type,data,seq,ts}`；`ping/pong`；错误用 `error` + 关闭码；客户端 `lastSeq` 重连补增量（无增量则整包）。
6. 消息实现：`seat.take`（入座/等待阶段换座；仅第 2、3 位可换，第 1、4 位或开局后拒绝 `SEAT_NOT_SELECTABLE`；占座冲突 `SEAT_TAKEN`、越界 `SEAT_INVALID`）、`seat.leave`、`seat.ready`、`game.start`（仅房主；无引擎 → `RULE_ENGINE_NOT_READY`；写入开局时的 `turnTimeout`）、`game.action`（无引擎 → `NO_ENGINE`）、`room.chat`（≤200 字、限流）、`room.close`、`spectate.target`。
7. `realtime/persist.py`：聊天落 `pk_room_message`；开局/收桌状态落 `pk_room`；房间创建即落库。
8. 权限：客队凭码可进可入座；观战者不可准备/开局/出牌；非本群成员看不到群房列表与战绩入口。
9. 测试：座位、满座观战、断线重连、聊天限流、收桌、邀请码、跨群隔离。

## 验收清单
- [ ] 群大厅只列本群 OPEN 房；跨群请求群房列表 → 403。
- [ ] `GET /api/rooms/code/{code}` 与 WS 握手不要求群成员；6 位码非法格式 → 400。
- [ ] 4 座满后第 5 人进入观战；选择目标后只看到该座位信息；每座第 11 人 → `SPECTATE_TARGET_FULL`。
- [ ] 全部 ready 后 `game.start` → `RULE_ENGINE_NOT_READY`，房间仍 WAITING，不落 pk_game。
- [ ] 聊天超 200 字被拒、5 秒 3 条限流生效、消息落库。
- [ ] 断线重连带 `lastSeq` 取快照，手牌/座位/轮次一致；全程无自动出牌。
- [ ] 房主、群主、群管理员均可收桌（群主/管理员不要求入座）；`roomStatus=CLOSED` + 广播。
- [ ] 默认关闭限时时快照 `deadline` 为 null，且无定时器副作用。
- [ ] 进程重启后残留房被关闭，无“能进不能玩”的幽灵房。

## 硬约束
- 房态只在内存，不新增观战/座位表；重启只丢未结算的一局。
- 单进程（`--workers 1`），不得引入多进程共享状态。
- 客队凭码直接进房，**不做房主审批**。
- 群域查询必须带 groupID；唯一例外是按码取房与 WS 握手。
- 不实现玩法判定与结算。
- 一个 commit：`feat(S6): rooms and realtime skeleton`。

## 完成后必须输出
1. 文件清单（后端 API / realtime / schemas）。
2. 验收结果（含一次 5 人进房与一次断线重连的日志摘要）。
3. 遗留问题（引擎接入点、限时调度待接）。
````

---

## S7 · 前端骨架与设计系统

> **什么时候做**：S6 通过后。先出“登录 → 选群 → 大厅 → 规则”四页，再做牌桌。

````text
【好友扑克 · S7 · 前端骨架与设计系统】

## 目标
搭建 Vue 3 + TypeScript + Vite + Tailwind + Pinia 前端，落地 05 的设计 token、组件类、路由守卫与登录/好友群/大厅/规则四页，含牌面资源加载与缺图回退。

## 前置
S6 通过；`code/frontend/public/cards/cc0-classic/` 已有 56 个 SVG；Node 20+。

## 必须先读
- plan/05. UI设计规范.md §1–§4.4、§5、§7、§8
- plan/04-协议设计.md（auth / groups / rules 端点与错误码）
- plan/02-数据库设计.md 的 pk_rule_family / pk_rule_template（字段名对齐）
- ../../majiang/code/frontend/{vite.config.ts, tailwind.config.js, src/api/http.ts, src/stores, src/components/common}

## 任务
1. 初始化 `code/frontend`：package.json、tsconfig、vite.config（`base: "/pokerapp/"`，dev 代理 `/pokerapi` → `http://127.0.0.1:8010/api`、`/pokerws` → `ws://127.0.0.1:8010/ws`，`ws: true`）、tailwind/postcss、index.html、main.ts、App.vue。
2. 设计系统：`tailwind.config.js` 落 felt/gold/cream/ink/vermilion/jade/amber/group/guest 全套色阶、`font-sans`/`font-num`、`shadow-table/card/gold`、动效与 reduced-motion；`styles/main.css` 落 `.glass/.glass-soft/.btn-gold/.btn-ghost/.btn-danger-ghost/.field/.felt-panel/.divider-gold/.text-gold-gradient/.asset-slot` 与 `.badge-*`、`.score-chip`。
3. `src/api/http.ts`：`VITE_API_BASE`（默认 `/pokerapi`）+ Authorization Bearer；错误取 `code/message/detail`；401 清 token 跳 `/login`。
4. `src/stores/`：auth（token/me/options）、group（列表/当前群/lastGroupID）、rules（族/模板/快照预览）。
5. 路由：`/login`、`/groups`、`/`、`/rules`、`/room/:code`（占位）、`/history`（占位）、`/admin/skins`（占位）、`/404`；守卫 `requiresAuth`、`requiresGroup`、`requiresAdmin`；已登录访问 `/login` 跳 `/`。
6. `AppHeader`：品牌 + 群切换器 + 大厅/规则/战绩 + 用户胶囊；`<768px` 折叠为品牌 + 群 + 汉堡菜单。
7. 页面：
   - `LoginView`：手机号 + 口令、错误条、找回口令入口、注册入口按 `options.register_enabled`、服务状态点 + 版本号。
   - `GroupsView`：卡片网格（群名/角色/成员数/默认族与皮肤）、创建群、空状态；不出现“家庭”字样。
   - `LobbyView`：统计条（本群场次/我的场次/最近胜场，**无任何余额**）、我的牌桌列表、6 位数字邀请码入房、快速入口、创建牌桌弹窗（族 tab → 模板卡 → 房间参数 → 创建）。
   - `RulesView`：族 tab + 模板列表（预置金色“预置”角标、只读）、右侧按 capability 动态渲染、规则说明只链到 07 章节。
8. 组件：`CodeInput`（6 格、inputmode=numeric、粘贴过滤、填满自动查询）、`RoomCreateModal`、`TemplateForm`、`CardFace` + `utils/cards.ts`（card_key、rank 映射、alt 文案、onerror → CSS 牌面回退）。
9. 响应式：`<640px` 单列、动作条 `env(safe-area-inset-bottom)`、不出现 tooltip；`667×375` 横屏不压缩牌宽。
10. 版本号：`package.json` 与登录页镜像 `config/basicSettings.py` 的 VERSION。

## 验收清单
- [ ] `npm ci && npm run build` 成功，dist 内资源路径带 `/pokerapp/`。
- [ ] 登录 → 选群 → 大厅 → 规则四页可走通；无群跳 `/groups`；非管理员访问 `/admin/skins` 被拦。
- [ ] 邀请码只能输数字、粘贴非法字符被过滤、满 6 位自动查询、错误提示在格下方。
- [ ] 创建牌桌弹窗按族切换模板，参数不合法时按钮禁用并逐项提示。
- [ ] 预置模板只读并有琥珀提示；不显示族不支持的开关。
- [ ] 删除任意一张牌面 SVG，该张回退 CSS 牌面且无控制台 error。
- [ ] 375×667 与 667×375 两视口无横向滚动、按钮可点、字体 200% 不溢出。
- [ ] 全站 grep 无筹码/房卡/充值/上下分/金币字样。
- [ ] 无本地规则推断（不出现前端计算的“可出牌型列表”）。

## 硬约束
- 不硬编码群/模板/牌面清单，全部来自接口与 capability。
- 不改 56 个 SVG 内容，只改文件名与 CSS 呈现。
- 客户端不判定合法性与大小。
- 一个 commit：`feat(S7): frontend skeleton and design system`。

## 完成后必须输出
1. 文件清单（按 基础/设计系统/页面/组件 分组）。
2. 验收结果（构建输出 + 两视口截图说明 + 缺图回退验证）。
3. 遗留问题（移动端细节、待 S9 接入的牌桌占位）。
````

---

## S8 · 拱猪引擎

> **什么时候做**：S7 通过后。这是 M2 的核心：先把状态机最浅的玩法跑通。

````text
【好友扑克 · S8 · 拱猪引擎】

## 目标
按 07 第 2 章实现拱猪（一副/两副）完整引擎：发牌、明暗亮三态、出牌与跟牌校验、方片对子比较、亮牌限制、逐张权重计分、满贯/满红/空压、场次累计与结束；接入 RoomActor，开一局能打完并落库。

## 前置
S7 通过；05/07 已冻结；`pk_game/pk_game_player/pk_game_round` 已建。

## 必须先读
- plan/07-规则细则.md §0.1–0.5、§2.1–§2.11、§4、§5.1–§5.4（拱猪相关条目）
- plan/03-规则族设计.md（引擎契约、快照参数）
- plan/04-协议设计.md（game.start / game.action / event.* 形状）
- ../../majiang/code/backend/src/{game/engine.py, game/hand.py, game/settle_up.py, realtime/persist.py}

## 任务
1. `game/cards.py`：`Card{id,suit,rank,deck}`、牌堆构造、`seed` 可注入 PRNG 洗牌、按 52N 去王发放；`game/base.py` 固化引擎契约：
   `from_snapshot()` / `public_state(viewer_seat)` / `legal_actions(seat)` / `apply(seat, action)` / `is_finished()`，纯函数、无 IO。
2. `game/families/gongzhu/`：
   - `engine.py`：状态机 `INIT → DEAL → REVEAL → PLAY → SETTLE → NEXT_ROUND / MATCH_END`；`PLAY` 内 `LEAD/FOLLOW`。
   - `reveal.py`：每张可亮牌独立三态 `none/dim/bright`；强制补亮（已 3 张亮第 4 张）；暗亮**不得向他人泄露牌面**（`public_state` 只给“n 张暗亮”）。
   - `compare.py`：单张按点数；两副牌两种出牌：同花色+同点数的对子、或两张非对；`♦ 对子 > 任意两非对 > ♠/♥/♣ 对子`；对子之间只比点数。
   - `validate.py`：有该花色必跟、领对子必跟对、明亮牌在该花色首次出牌时不得领出/跟出（仅剩一张例外）、缺门可垫、暗亮不受限。
   - `score.py`：`w = none 1 / dim 2 / bright 4`，猪羊变压器逐张求和，红桃 A 取最高权重；`S = 猪 + 羊 + 红桃`；满贯与满红翻正；`mT` 未亮为 0、Σ=0 取 1；空压 `25 × mT`；单局分 ×1 直接累加。
   - `session.py`：跨局累计；`|累计| ≥ targetScore` 或打满 `roundLimit` 结束；排名分高者输。
3. RoomActor 接入：`game.start` 建引擎写 `pk_game`（含快照、seed）；`game.action` 校验并推进；`SETTLE` 写 `pk_game_round`（含 `eventsJson`）与 `pk_game_player` 累计；`MATCH_END` 收桌；registry 中 gongzhu 的 `ready` 置 true。
4. 事件：`event.dealt / event.reveal / event.played / event.trick_won / event.settled / event.match_ended`；每步写不可变事件日志 `{seq, seat, action, cards, ts}`。
5. 测试 `tests/game/test_gongzhu_*.py`：
   - 07 §5.4 拱猪全部金用例（5、6、6b、6c、7、8、8b、9、9b–9l、10f、10g、10、10b–10e）；
   - 04 §2.11 场次参数（targetScore/roundLimit/allowDimReveal）；
   - 同 seed 两次发牌一致；暗亮快照不含牌面。

## 验收清单
- [ ] 两副 104 张、每人 26；一副 52 张、每人 13；无王。
- [ ] 两副满贯标准值：未亮 800 / 全暗亮 6400 / 一明一暗 16800 / 全明亮 25600；一副 400 / 1600 / 6400。
- [ ] 空压 25×mT：单暗 50、单明 100、双暗 100、一明一暗 150、双明 200。
- [ ] 两张猪：暗+未亮 −300、双暗 −400、一明一暗 −600、双明 −800。
- [ ] 明亮牌首次出牌限制、仅剩一张例外、缺门可垫、一明一暗只限明张，全部按 07 §2.5/2.10 拒绝或放行。
- [ ] 方片对子最大、其余对子最小、对子间只比点数，三条用例结果与 07 §2.6 一致。
- [ ] 强制补亮在第 4 张牌亮起时自动执行并广播。
- [ ] 一局可经 WS 完整打完，`pk_game_round` 有事件日志，重放同 seed 结果一致。
- [ ] `targetScore=1000` 命中即收桌；`roundLimit` 与 targetScore 先到者结束。
- [ ] `grep -rn "import main\|pymysql\|os.environ" game/` 无命中。

## 硬约束
- 引擎纯函数：不触库、不读环境变量、不写文件；随机只来自 seed。
- 规则一律以 07 为准；07 未覆盖的先问，不臆造；不得套用其他平台倍率。
- 单局分 ×1，不做 ×12 折算。
- 暗亮牌面对他人保密，快照与事件都不得泄露。
- 一个 commit：`feat(S8): gongzhu engine and gold cases`。

## 完成后必须输出
1. 文件清单（cards/base/gongzhu 各模块）。
2. 验收结果（金用例清单与逐条结果、一次完整对局的落库摘要）。
3. 遗留问题（未覆盖的变体、性能观察）。
````

---

## S9 · 牌桌前端通用骨架与拱猪联调

> **什么时候做**：S8 通过后。牌桌骨架一次做好，三族后续只加差异。

````text
【好友扑克 · S9 · 牌桌前端通用骨架与拱猪联调】

## 目标
按 05 §4.5 实现通用牌桌：ScoreBoard、四席、牌河、手牌（重复折叠 ×n）、动作条、聊天、结算、观战、断线重连；先与拱猪联调，能完整打完一场。

## 前置
S8 通过；WS 快照与事件在本地可复现。

## 必须先读
- plan/05. UI设计规范.md §4.5（4.5.1–4.5.5）、§4.8、§5.3、§6、§7、§8
- plan/04-协议设计.md（WS 消息/事件、错误码）
- plan/07-规则细则.md §2.5.1（亮牌三态与 UI 要求）
- ../../majiang/code/frontend/src/{stores/game.ts, components/table/*, views/RoomView.vue}

## 任务
1. `src/stores/game.ts`：WS 连接（`VITE_WS_BASE` 默认 `/pokerws`，生产由 Nginx 转发到后端 `/ws`；带 token + room_code）、`state.snapshot` 全量替换、`event.*` 增量、`lastSeq`、断线指数退避重连、重连后整包快照且**不补播历史动效**。
2. `RoomView`：`ScoreBoard`（房名/邀请码/族与模板/庄家/副数/连接）、座位区（上/左/右/自己）、牌河（一墩一圈、最后一家 `ring-gold-300`）、手牌区与动作条、聊天抽屉。
3. `SeatBox`：昵称、身份徽标（房主/群主/客队/庄家/观战人数）、手牌张数、连接状态、轮到 `breathe`、倒计时 ≤5s 变红（仅限时开启时渲染）。
4. `HandCards`：默认点数降序 + 花色序；可切按花色；同 `card_key` 折叠 `×n` 且**任何情况下不隐藏数量**；点击角标展开；选中 `translateY(-10px)` + `shadow-gold`；不可用牌 `opacity-45`；键盘 ←→/Enter/Space/Esc。
5. `ActionBar`：按钮文案取 `legal.actions[].label`；`legal` 为空显示“等待其他玩家”；原因提示 `text-[13px]` 常驻；不做本地合法性推断。
6. `Badge`：拱猪明亮实线金底“亮”、暗亮虚线琥珀“暗”、分牌 `score-chip`；角标为独立 DOM，不插在牌面 `v-if` 链中间。
7. 状态：等待（四座牌背 + 准备/开始）、发牌逐张 `deal .18s`（reduced-motion 瞬时）、轮到你、询问窗口、结算 `ResultModal`、整场 `GAME OVER`、提前收桌、断线、观战横幅。
8. `SpectatePanel`：4 张座位卡 + 围观 x/10、满员置灰、切换/取消跟随；观战者不渲染手牌与动作条。
9. `ChatDrawer`：桌面右栏 / 手机底部抽屉、200 字、系统播报与玩家消息不同底色（本期不做音效）。**注：桌面版式在 I3 改为右侧浮层抽屉（05 §4.5.1/§4.8），本步按当时版式实现即可，不必提前改。**
10. 响应式与可访问性：375×667 与 667×375 完成整场；手牌 ≥48px 只滚动不压缩；动作条 `env(safe-area-inset-bottom)`；`alt` 文案按 05 §8。

## 验收清单
- [ ] 375×667 与 667×375 各完成一整场拱猪（发牌→亮牌→出牌→结算→下一局→收桌）。
- [ ] 同 `card_key` 两张显示 `×2`，展开后可见两张且牌 ID 不丢。
- [ ] 动作条与牌面高亮完全跟随服务端 `legal`；断网后按钮不可用，重连恢复。
- [ ] 亮牌后他人视角只看到“暗亮 n 张”，看不到牌面。
- [ ] 限时关闭时页面无倒计时元素；开启 10/120 秒边界可用，超时文案不含“逃跑”。
- [ ] 断线重连后手牌、轮次、当前动作与断线前一致，无重复动效。
- [ ] 观战：只显示目标手牌，切换/取消跟随可用，目标离座回到选择层。
- [ ] 结算面板显示本局得分、累计分、明暗亮贡献；提前收桌有“本场提前结束”标注。
- [ ] 全站无筹码/房卡/充值/上下分字样；缺图回退正常。
- [ ] `npm run build` 无 TS 错误。

## 硬约束
- 不在前端计算合法性、大小与得分。
- 不改 WS 协议形状；只消费 04 的字段。
- 牌面缺失必须回退，不允许空白牌或整桌报错。
- 一个 commit：`feat(S9): table UI and gongzhu integration`。

## 完成后必须输出
1. 文件清单（store / 组件 / 视图 / 样式）。
2. 验收结果（手工矩阵 + 一次完整对局的截图说明 + 构建输出）。
3. 遗留问题（动效细节、待三族接入的扩展位）。
````

---

## S10 · 升级(双扣)引擎与牌桌差异

> **什么时候做**：S9 通过后。三族里结构最复杂的一族，单独立步。

````text
【好友扑克 · S10 · 升级(双扣)引擎与牌桌差异】

## 目标
按 07 第 1 章实现升级(双扣)：级牌与主牌序、无主局、亮主/反主、底牌算法、扣底、牌型（单/对/拖拉机/甩牌）、跟牌与毙牌、抓分、抠底、升级与轮庄，打到过 A；前端补齐该族展示差异。

## 前置
S9 通过；拱猪已能完整打完（骨架可复用）。

## 必须先读
- plan/07-规则细则.md §0.1–0.5、§1.1–§1.11、§4、§5.1–§5.4（升级相关条目）
- plan/03-规则族设计.md 的 shuangkou capability
- plan/05. UI设计规范.md §4.5.2（升级列）
- ../../majiang/code/backend/src/game/families/generic（引擎分层参考）

## 任务
1. `game/families/shuangkou/trump.py`：级牌 2→A、主花色/无主（亮王）、有主与无主两套牌力序；主级牌 > 副级牌 > 主花色 A；无主时级牌降为普通点数，且不存在主花色牌。
2. `bottom.py`：`B = 4N` 向下调到 `(牌数 − B) % 人数 == 0` 且 `B ≥ 4`；算不出则配置非法；底分 = 新底牌 5/10/K 合计；扣底后张数不变。
3. `bidding.py`：发牌中亮主（单张/对级牌）、反主（更多张数/更高花色）、亮王为无主且不可被花色反；无人亮主翻底定主、坐庄归属按 07 §1.3；记录 `{level, suit|null, dealerSeat}`。
4. `patterns.py`：单张、对子（同花色同点）、拖拉机（按主牌序或副牌同花色相邻级别，多副可多组）、甩牌；有主局级牌不入副牌连对，但主序相邻的不同级可连对（07 §1.2/§1.5）。
5. `follow.py`：有花色必跟、对子必跟对、拖拉机按**总张数**对齐；毙牌结构与张数要求；无主局只能用王毙（07 §1.6）；甩牌被管住按 strict 强制改出最小一组合法牌。
6. `trick.py`：逐组按牌力序比较、同型同点先出为大；赢轮收分牌并领出；无 Pass。
7. `settle.py`：末轮归属标记；**仅闲家赢末轮**触发抠底 `底分 × 末手张数 × 2`；庄家保底则底分作废；`T` 与升级表（0/＜40/＜40N/≥40N）；`floor(T/40) − N`；两队各自级别；庄家轮换（07 §1.9）。
8. `session.py`：打 A 时本方须在 A 上赢一局才过 A；过 A 即 `MATCH_END`。
9. RoomActor 接入与落库（复用 S8 通道），registry 中 shuangkou 的 `ready` 置 true；事件 `event.bid / event.counter / event.bottom / event.played / event.trick_won / event.settled / event.match_ended`。
10. 前端差异：桌头常驻级牌/主花色（`♠♥♣♦` + 中文名）或独立胶囊“无主 · 仅大小王”、庄家、本局分、抠底提示位；主牌/级牌金框；动作条亮主/反主/出牌/跟牌/过；扣底阶段选牌 UI。
11. 测试：07 §5.4 升级全部金用例（1、1b、2、3、4、16–35）+ 底牌算法表（1/2/3/4 副）+ 无主局 3 条 + 主序连对 2 条 + 结算表。

## 验收清单
- [ ] 2 副 108 张、底 8、每人 25；3 副 4 人自动取 10、每人 38；4 副取 16、每人 50；强制底 12 的 3 副 4 人配置被拒。
- [ ] 有主局 ♠7♠7 + ♠8♠8 不构成拖拉机；无主局构成；`♠7♠7 + ♥7♥7` 与 `小王小王 + ♠7♠7 + ♥7♥7` 构成拖拉机。
- [ ] 毙牌 2 对 vs 2 对合法、0 对 vs 2 对非法；甩牌被管住强制改出最小组合。
- [ ] 抠底：底 10 + 5 张甩牌 → 100；单张 → 20；拖拉机 4 张 → 120；庄家赢末轮 → 0。
- [ ] 结算：T=0 → 庄家 +3；T=80（2 副）→ 上台不升级；T=120 → 升 1 级；T=70+抠底 100=170 → 上台升 2 级。
- [ ] 无主局主牌仅 2N 张王；级牌降普通；一对小王 vs 一对大王判大王大。
- [ ] 无人亮主时坐庄归属与 07 §1.3 一致；庄家对家/下家轮庄正确。
- [ ] 一场可打到过 A 并收桌；事件日志可重放。
- [ ] 前端显示级牌/主花色/无主/庄家/本局分/抠底提示；限时关闭时不渲染任何倒计时元素。

## 硬约束
- 不做抄底；抠底倍率固定「末手张数 × 2」，不提供按牌型的 2 的幂模式。
- 规则一律以 07 为准；跨局状态机只由 `(快照, 事件) → 新状态` 派生。
- 引擎不触库、不读 env；随机只来自 seed。
- 前端不计算合法性；主花色颜色不承载规则含义。
- 一个 commit：`feat(S10): shuangkou engine and table differences`。

## 完成后必须输出
1. 文件清单（trump/bottom/bidding/patterns/follow/trick/settle/session）。
2. 验收结果（金用例逐条 + 底牌算法表 + 一场完整对局摘要）。
3. 遗留问题（6 人 3 副、罚分变体等未启用项）。
````

---

## S11 · 掼蛋引擎与牌桌差异

> **什么时候做**：S10 通过后。逢人配求解与贡牌状态机是本步重点。

````text
【好友扑克 · S11 · 掼蛋引擎与牌桌差异】

## 目标
按 07 第 3 章实现掼蛋：12 种牌型、炸弹层级、逢人配求解（最大合法解 + 记录所代牌）、贡牌/还贡/抗贡、升级与过 A、接风与报牌；前端补齐该族展示差异。

## 前置
S10 通过；掼蛋过 A 门槛的默认口径已在 03/04 冻结（默认“头游 + 队友非末游即过”，另留“必须双下”开关）。

## 必须先读
- plan/07-规则细则.md §0.1–0.5、§3.1–§3.10、§4、§5.1–§5.4（掼蛋相关条目）
- plan/03-规则族设计.md 的 guandan capability
- plan/05. UI设计规范.md §4.5.2（掼蛋列）
- plan/06-实施计划.md（本族验收清单）

## 任务
1. `game/families/guandan/patterns.py`：单张、对子、三同张、三带一、三带二、四带二（配牌任意两张、非炸弹）、顺子（≥5）、同花顺（≥5）、连对（恰 3 对）、钢板（恰 2 组三张）、炸弹（4–8 张）、天王炸。
2. `compare.py`：炸弹层级 `4 张炸 < 5 张炸 < 同花顺 < 6 张炸 < 7 张炸 < 8 张炸 < 天王炸`；普通牌型同型同张数才可比；顺子/同花顺只同张数可比；同点先出为大。
3. `wild.py`：红桃级牌 2 张为逢人配，可代除王外任意牌；枚举合法组合并取“能成立且最大”的解；记录 `declaredWild`；不可代王、不可组成天王炸；补同花顺可充当所需花色；补三带二按更大者（作三张）并明示。
4. `tribute.py`：第 2 局起发牌后执行；进贡最大牌（红桃级牌除外）、还贡 ≤10、单下/双下分配、贡牌等大按顺时针、抗贡（单下 2 大王 / 双下合计 2 大王）、贡后手牌数不变。
5. `session.py`：级牌 2→A；升级 +3/+2/+1；打 A 过 A 条件与“三次不过退回 2”；接风（对家）、报牌阈值、结束时机。
6. RoomActor 接入与落库，registry 中 guandan 的 `ready` 置 true；事件 `event.tribute / event.return_tribute / event.anti_tribute / event.played / event.pass / event.settled / event.match_ended`。
7. 前端差异：级牌、逢人配（金虚线“配”，**永远显示原牌红桃级牌**）、上下游、贡牌状态；动作条贡牌/还贡/抗贡/出牌/过；系统播报逢人配所代牌。
8. 测试：07 §5.4 掼蛋金用例（11–15、36–39）+ 12 种牌型识别 + 炸弹层级 + 逢人配多解 + 贡牌/抗贡 + 过 A 与三次退回。

## 验收清单
- [ ] 2 副 108 张、每人 27；级牌 8 张、红桃级牌 2 张。
- [ ] 打 10 时 `2,3,4,♥10,6` 可组 23456 顺子；`45678`/`78910J` 合法；4 张顺子被拒。
- [ ] 6 张顺子与 5 张顺子不可互压；同花顺压 5 张炸、不压 6 张炸；天王炸最大。
- [ ] 4 张 6 + 2 张红桃级牌 = 6 张炸，可压同花顺。
- [ ] 逢人配补顺子/对子/炸弹均取最大合法解，`declaredWild` 落事件日志；代王与天王炸被拒。
- [ ] 单下 2 大王、双下合计 2 大王 → 抗贡，头游先出；贡后双方手牌数不变。
- [ ] 打 A：1+3 过 A；1+4 不过并继续打 A；三次不过退回 2（按开关）。
- [ ] 结束时机（双下第二家出完 / 其余第三家出完）与接风正确。
- [ ] 前端逢人配显示原牌 + “配”角标，播报所代牌；贡牌状态可见。

## 硬约束
- 逢人配只在服务端求解，客户端不做；多解按最大合法解并记录。
- 规则一律以 07 为准；不引入 07 未定义的牌型或开关。
- 引擎不触库、不读 env；随机只来自 seed。
- 一个 commit：`feat(S11): guandan engine and table differences`。

## 完成后必须输出
1. 文件清单（patterns/compare/wild/tribute/session）。
2. 验收结果（金用例逐条 + 逢人配求解样例 + 一场完整对局摘要）。
3. 遗留问题（过 A 门槛最终口径、报牌阈值、连游奖励等未启用项）。
````

---

## S12 · 战绩、统计、排行与回放

> **什么时候做**：S11 通过后。三族都能打完，才有可看的战绩。

````text
【好友扑克 · S12 · 战绩、统计、排行与回放】

## 目标
按 04 实现场次列表/详情/个人统计/群排行与事件日志回放；前端 `/history` 三 tab + 只读回放，客队场次标注且只在“我的场次”出现。

## 前置
S11 通过；`pk_game/pk_game_player/pk_game_round/eventsJson` 已在三族落库。

## 必须先读
- plan/00-总体规划.md §4.5、§11
- plan/04-协议设计.md（history 端点、分页、权限、排行口径）
- plan/02-数据库设计.md（pk_game* 字段与索引）
- plan/05. UI设计规范.md §4.6
- ../../majiang/code/backend/src/{processor/historyService.py, main/api/history.py}

## 任务
1. `processor/historyService.py`：
   - `listMyGames(loginID, beforeID, limit)`：含跨群客队场次；默认 30、最大 100。
   - `getGameDetail(gameID, loginID)`：仅参与者可看；返回快照摘要、逐局得分、参与者、事件日志游标。
   - `getMyStats(loginID)`：场次、胜场、各玩法分布。
   - `getGroupRanking(groupID)`：按 04 口径（默认只统计本群成员在本群房间的场次，客队不计）；SQL 聚合，禁止 N+1。
   - `getReplay(gameID, roundNo, fromSeq)`：按 `seq` 顺序返回事件，校验参与者。
2. `main/api/history.py`（按 04）：场次、详情、统计、排行、回放。
3. 前端 `HistoryView`：我的场次 / 群排行 / 场次详情三 tab；客队场次“客队”角标；按局展开；回放只读（无操作按钮），角标与牌桌一致。
4. 回放渲染复用 S9 的牌面与角标组件，不新建一套视觉。
5. 测试：权限矩阵、分页、聚合 SQL 次数、回放确定性。

## 验收清单
- [ ] 我的场次含跨群客队场次；非参与者看详情 → 403。
- [ ] 群排行不出现客队；排序与 04 口径一致。
- [ ] 列表分页 `beforeID` 正确、limit 上限 100、无重复。
- [ ] 详情逐局得分与 `pk_game_player` 累计一致（三族各一例）。
- [ ] 回放按 `seq` 重放牌面与播报，与当时结算一致；无写操作入口。
- [ ] 列表查询 SQL 次数为常数（N+1 检查）。
- [ ] 375px 下三 tab 与回放可读，不遮挡。

## 硬约束
- 回放只读；不提供任何动作按钮。
- 群排行只统计群域数据；客队场次只进“我的场次”。
- 不改事件日志形状；缺日志的老场次显示“无回放”而非报错。
- 一个 commit：`feat(S12): history, stats, ranking and replay`。

## 完成后必须输出
1. 文件清单（后端/前端）。
2. 验收结果（权限矩阵、SQL 次数、回放对比）。
3. 遗留问题（排行口径待调、历史数据兼容）。
````

---

## S13 · 皮肤（内置牌组托管 + 管理页只读）

> **什么时候做**：S12 通过后。一期只落地内置牌组，不开放上传（05 §5.5）。

````text
【好友扑克 · S13 · 皮肤（内置牌组托管 + 管理页只读）】

## 目标
按 05 §5 托管内置 `cc0-classic` 牌组与皮肤清单接口（含 ETag 与长缓存），`/admin/skins` 只读展示 56 个槽位与回退说明；按 05 §5.5 一期**不实现上传**。

## 前置
S12 通过；56 个 SVG 与 LICENSE/README 已在 `code/frontend/public/cards/cc0-classic/`。

## 必须先读
- plan/05. UI设计规范.md §5.1–§5.5、§4.7、§9
- plan/02-数据库设计.md 的 pk_skin / pk_skin_asset
- plan/04-协议设计.md（皮肤端点、缓存头）
- ../../majiang/code/backend/src/{processor/skinService.py, main/api/skins.py}（仅参考结构与缓存策略）

## 任务
1. 校验 56 个 card_key 文件齐全、`viewBox="0 0 1500 2100"`、许可文件存在；写 `tests/test_card_assets.py` 断言清单。
2. `processor/skinService.py`：`listSkins(groupID)` 返回内置皮肤 + 本群皮肤（本期只有内置）、`fallback="cc0-classic"`、`assets` 映射到 `/pokerapp/cards/cc0-classic/{key}.svg`、ETag 计算。
3. `main/api/skins.py`：清单/单皮肤详情（按 04）；`/api/skins` 支持 `If-None-Match` → 304。
4. 静态资源缓存：部署侧对带版本目录用 `public, max-age=31536000, immutable`，未带版本用短缓存；后端不代理图片。
5. 前端 `SkinsView`：内置皮肤预览卡（一张正面 + 牌背）、56 槽位网格、缺图显示 `.asset-slot` 与“将回退内置牌面”、上传入口**不渲染**（按一期范围）、毡面只读说明。
6. `CardFace` 复用：onerror → CSS 牌面；整皮肤不可用回退 `cc0-classic`。

## 验收清单
- [ ] 56 个 card_key 全部有文件，画布一致，LICENSE 与来源 README 保留。
- [ ] `GET /api/skins` 返回内置皮肤与 `fallback`；ETag 生效（二次请求 304）。
- [ ] 删除任意一张 SVG：该张回退 CSS，牌桌无报错；其余张正常。
- [ ] 静态资源响应头含长缓存；图片路径为 `/pokerapp/cards/cc0-classic/{key}.svg`。
- [ ] `/admin/skins` 仅群主/管理员/系统管理员可进；普通成员 403。
- [ ] 页面无上传按钮、无“保存即生效”的暗示；毡面为只读说明。
- [ ] 全站无货币字样；SVG 内容未被改动（逐字节对比上游）。

## 硬约束
- 一期不实现上传、不做皮肤物理删除；复用 S2 的 pk_skin / pk_skin_asset，不新增表。
- 文件名与路径固定，不接受用户输入路径。
- 不改 SVG 内容；替换牌组必须同时更新来源与许可。
- 一个 commit：`feat(S13): builtin card skin and read-only admin page`。

## 完成后必须输出
1. 文件清单。
2. 验收结果（56 键清单、304、缺图回退）。
3. 遗留问题（自定义皮肤上传、毡面资源）。
````

---

## S14 · 部署、发版与运维

> **什么时候做**：S13 通过后、正式试玩前。先能安全发版与回滚。

````text
【好友扑克 · S14 · 部署、发版与运维】

## 目标
落地 systemd + Nginx（`/pokerapp/` 静态、`/pokerapi/` 转发 `/api`、`/pokerws/` 升级 WS）、`code/deploy/` 与 `code/ops/` 脚本、备份恢复与回滚演练，并补齐 docs 的开发/部署/运维三篇。

## 前置
S13 通过；主机、目录与凭据由环境变量或本机配置提供（不写入仓库与文档），与 majiang 同机并复用 Nginx，路径前缀区分。

## 必须先读
- plan/06-实施计划.md（发版与回滚）
- docs/系统总览.md
- ../../majiang/code/{deploy,ops} 与 docs/{部署.md,运维与备份.md}
- plan/01-系统架构设计.md（部署拓扑）

## 任务
1. `code/deploy/`：`build.sh`（后端 rsync 排 `.env`/`__pycache__`，前端 npm ci + build）、`release.sh`（备份 → 同步 → pip → systemctl restart → 健康检查）、`rollback.sh`、`check_state.sh`（存在 PLAYING 时拒绝发版）。
2. `code/ops/`：`backup.sh`（mysqldump + 前端 dist + 版本号，保留 N 份）、`cleanup_logs.sh`、`healthcheck.sh`（`/api/health` + 账号服务 + 进程）。
3. Nginx：`/pokerapp/` 静态（`try_files` 回退 index.html）、`/pokerapi/` 去前缀转发 8010、`/pokerws/` 带 `Upgrade` 头；资源长缓存；HTTPS 证书复用主机现有配置。
4. systemd `poker.service`：`User`、`WorkingDirectory=.../src`、`ExecStart=python -m uvicorn main.app:app --host 127.0.0.1 --port 8010 --workers 1`、`Restart=always`、日志走 journald。
5. `.env`（不在仓库）：`SECRET_KEY`、`ACCOUNT_*`、MySQL 口令、`POKER_ENV=prod`；权限 640；复用主机已有的账号服务、MySQL 与 Redis，不新建实例，只建 poker 库与账号。
6. 备份与恢复演练：空库恢复 → 启动 → 登录 → 开桌可进。
7. 回滚演练：回滚上一版代码 + 保留数据库，服务可启动、可登录、老场次可查。
8. 文档：`docs/开发指南.md`（本地启动、表变更流程、调试）、`docs/部署.md`（首次部署、发版、回滚）、`docs/运维与备份.md`（备份、日志、健康检查、故障处理）。
9. 版本：`config/basicSettings.py VERSION`、`package.json`、登录页三处同步；发布记录写 `plan/`。

## 验收清单
- [ ] 首次部署后 `https://<host>/pokerapp/` 可登录、可开桌；`/pokerapi/health` 正常。
- [ ] WSS 连接正常，`/pokerws/` 升级头正确。
- [ ] 静态资源长缓存，index.html 短缓存（发版即生效）。
- [ ] `release.sh` 在 `PLAYING` 存在时拒绝执行；正常发版后有健康检查与备份路径输出。
- [ ] `rollback.sh` 回滚后服务可启动、可登录、老场次可查。
- [ ] 备份恢复演练成功；日志按日轮转、可清理。
- [ ] 仓库内无 `.env`、无口令、无 dist/node_modules。
- [ ] 重启进程只丢未结算的一局，已结算场次完整。

## 硬约束
- 发版前必须备份；禁止 `DROP` 与破坏性 DDL。
- 单进程 `--workers 1`；不得引入多进程共享房态。
- 口令只走环境变量；脚本不打印敏感值。
- 仓库与文档不得出现主机名、SSH 账号、私钥路径与服务器目录；部署脚本用环境变量/参数接收。
- 一个 commit：`chore(S14): deploy, ops and docs`。

## 完成后必须输出
1. 文件清单（deploy/ops/docs）。
2. 验收结果（发版、回滚、备份恢复的实际输出摘要，脱敏）。
3. 遗留问题（监控告警、证书续期、容量观察）。
````

---

## S14A · 音效系统

> **什么时候做**：S14 通过后、S15 试玩前。既有 S1–S15 编号不变，本插入步骤用 S14A 标识。

````text
【好友扑克 · S14A · 音效系统】

## 目标
按 plan/08-音效规划.md 实现纯前端音效：自制 CC0 合成音、服务端事件驱动、偏好可持久化、异常静音降级。协议零改动，后端零改动，S15 试玩带着音效一起验收。

## 前置
S14 通过；`plan/08-音效规划.md` 已存在；Node 20+、Python 3.11、`ffmpeg` 可用；后端 `sound_enabled / sound_volume / chat_sound` 与 `GET/PATCH /api/prefs` 已就绪。

## 必须先读
- plan/08-音效规划.md 全文（唯一权威：音效键、触发、优先级、降级、资源规格）
- plan/04-协议设计.md §4 用户偏好、§9.5 服务端事件全表
- plan/05. UI设计规范.md §4.8、§8、§9
- code/frontend/src/stores/game.ts（applyEvent / handleMessage 是接线点）
- code/frontend/src/api/groups.ts、src/stores/group.ts、src/components/table/ScoreBoard.vue、src/components/table/ChatDrawer.vue
- code/deploy/nginx/poker.conf.template
- ../../majiang/code/frontend/src/audio/{soundKeys.ts,audioManager.ts,useGameSounds.ts,soundPrefs.ts}（控制架构参照，事件与素材不可照搬）

## 任务
1. 文档同步：
   - `plan/05. UI设计规范.md` §4.8 改为正式条款，§8 补音效可访问性，§9 增验收项；
   - `plan/06-实施计划.md` 阶段总览加 S14A 行、新增 S14A 小节、§1 编号规则改为「既有编号不变、插入步骤用 S14A」、总验收补音效项；
   - `plan/README.md` 阅读顺序加 08、权威来源加「音效触发与资源只认 08」、维护规则加「改音效先改 08」、冻结清单 G 补 `/pokerapp/audio/sfx/`、变更记录加一行；
   - `plan/00-总体规划.md` §12 文档索引加 08 链接；本文件状态表与附录同步 S14A。
2. 素材与生成：新增 `code/frontend/scripts/gen_sfx.py`（标准库 wave + ffmpeg，确定性 seed）与 `code/frontend/public/audio/sfx/*.mp3` + `LICENSE.md`；文件名与 08 §3 音效键一一对应，逐条登记合成参数并声明 CC0 1.0。
3. 音频模块：新增 `code/frontend/src/audio/soundKeys.ts`、`audioManager.ts`、`useGameSounds.ts`、`soundPrefs.ts`；`mapEventToSounds()` 必须是纯函数；共享 08 §4 的并发/去重/抑制/恢复静音常量；单键失败只静音该键。
4. 接线：`src/stores/game.ts` 的 `applyEvent()` 与 `handleMessage()` 挂钩；`state.snapshot`、`state.delta`、`silent=true`、系统播报不发声；重连 800ms 静音期不补播。
5. 偏好与 UI：`src/api/groups.ts` 的 `updatePrefs()` 与 `src/stores/group.ts` 补齐三个字段；`ScoreBoard.vue` 加音效按钮（总开关、音量 0–100 步进 5、试听 `play`、聊天子开关）；`ChatDrawer.vue` 实现聊天聚焦静音。
6. 测试：`code/frontend/src/audio/__tests__/soundMap.spec.ts` 覆盖三族专属事件、炸弹阈值、`declared_wild`、`points` 正负、`mode`、`passed`、静默事件与 `round_no` 去重；`package.json` 加 `vitest` 与 `npm run test`。
7. 部署：`code/deploy/nginx/poker.conf.template` 加 `location ^~ /pokerapp/audio/`（30 天缓存），`docs/部署.md` 缓存表同步；`.gitignore` 不改，音效直接入库。

## 验收清单
- [ ] 08 §3 音效键全部有对应 MP3，单文件 ≤40KB、总计 ≤500KB，`LICENSE.md` 参数齐全；`gen_sfx.py --check` 通过且重复生成一致。
- [ ] `npm run test` 全绿；`npm run typecheck && npm run build` 成功；后端 `pytest -q` 全绿。
- [ ] WS 事件表、后端代码、数据库表结构零改动（`git diff` 核对）。
- [ ] 首次手势前无声；解锁后 `event.dealt` 有声；聊天聚焦时出牌与聊天提示静音；系统播报不响。
- [ ] 总开关关闭或音量 0 时完全无声；单键 404 仅该键静音，其余键与对局正常，无 `console.error`。
- [ ] 后台标签页挂起、回前台 800ms 静音且不补播；断线重连不补播历史音效。
- [ ] 三族专属事件各触发一次：升级亮主/反主/抠底；拱猪明暗亮/逼亮与收猪收羊的正负分反馈；掼蛋贡牌/还贡/抗贡/逢人配/过 A。
- [ ] `/pokerapp/audio/sfx/<key>.mp3` 返回 200 且 `Cache-Control: public, max-age=2592000`。
- [ ] 全站无动物音、无 ToneForge 依赖、无外部素材；音效不是唯一信息通道。（S14A 合成音阶段口径；随后追加的 `voice-xiaoyi` 报牌人声见 08 §1 决策 3 与 05 §4.8，不属本条禁止范围。）
- [ ] 05 / 06 / README / 00 索引与本文件状态表均已回写。

## 硬约束
- 不改后端、不改 `04` 协议、不新增 WS 消息或 `sound` 字段。
- 不引入 ToneForge、不下载第三方素材、不做动物叫声。（S14A 合成音阶段硬约束；追加的 `voice-xiaoyi` 人声素材按构建期入库，见 08 §1 决策 3 / §2.2。）
- 音频异常绝不阻断对局；失败只 `console.debug`，不 `console.error`。
- 音效只是补充反馈，文字/颜色/角标仍是主通道。
- 一个 commit：`feat(S14A): frontend sound effects with CC0 synthesized assets`。

## 完成后必须输出
1. 改动文件清单。
2. 验收结果（生成检查、单测、构建、真机浏览器矩阵、缓存头）。
3. 遗留问题（主观听感、缓存替换策略）。
````

---

## S15 · 群内试玩、问题台账与发布

> **什么时候做**：S14A 通过后。真人在群里打一轮，收问题再收尾。

````text
【好友扑克 · S15 · 群内试玩、问题台账与发布】

## 目标
在真实好友群里把三族各打至少一场，收集问题台账，修完阻断项，回写文档与验收记录，完成首个正式版本发布。

## 前置
S14A 通过；至少 1 个群、4 名真实玩家、1 台手机 + 1 台桌面。

## 必须先读
- plan/00-总体规划.md §11 验收总则
- plan/07-规则细则.md §5.3 校验清单、§5.4 金用例、§6 待确认清单
- plan/06-实施计划.md（验收与发布）
- plan/README.md（文档回写规则）

## 任务
1. 试玩覆盖：升级(双扣) 一场打到过 A；拱猪 一场打到 ±1000；掼蛋 一场过 A。每场至少一次跨群客队入房与一次断线重连。
2. 记录台账：`plan/试玩问题台账.md`（编号、现象、复现步骤、影响、处置、状态）。
3. 分级处理：阻断（打不完/错判/丢数据）当天修；体验项排期；规则争议先改 07 再改代码。
4. 修完后回归：`pytest` 全绿 + 07 §5.4 金用例逐条复核 + 移动端两视口。
5. 文档回写：README 阶段表、plan/README 文档状态与变更记录、04 若字段有增补同步更新。
6. 发布：定版号（建议 `v1.0.0`），三处版本号一致，写 `plan/v1.0.0-发布记录.md`（时间、版本、指纹、备份路径、已知问题）。
7. 输出验收报告：三族各一场的场次号、结算数据、回放可复现结论。

## 验收清单
- [ ] 三族各完成至少一场，场次可在“我的场次”查到，回放可复现。
- [ ] 跨群客队入房与聊天正常；客队看不到群列表/战绩。
- [ ] 断线重连后手牌、轮次、当前动作一致；无自动出牌。
- [ ] 375×667 与 667×375 全程可操作，手牌不重叠动作条。
- [ ] 音效按 08 §9 验收：三族专属事件可听、静音降级有效、聊天聚焦无声。
- [ ] 全站无筹码/房卡/充值/上下分/金币字样。
- [ ] 07 §5.4 金用例逐条通过，一条不通即不发布。
- [ ] 发布记录含版本、时间、备份路径、回滚方法、已知问题。
- [ ] 台账中阻断项全部关闭，体验项有排期。

## 硬约束
- 规则争议只改 07 与引擎，不在代码里“临时按感觉”处理。
- 不删台账中未解决的问题，只改状态。
- 发布前必须有可回滚的备份点。
- 一个 commit（或按修复分批）：`release(S15): v1.0.0 trial and acceptance`。

## 完成后必须输出
1. 文件清单（台账、发布记录、验收报告、代码修复）。
2. 验收结果（三场对局摘要 + 回放结论 + 移动端矩阵）。
3. 遗留问题（未修体验项、下一版计划）。
````

---

## I0 · 拱猪计分与赢家口径修正

> **什么时候做**：S15 试玩发现赢家反了之后，修正批次第一步。口径属规则语义变更，必须文档先行。

````text
【好友扑克 · I0 · 拱猪计分与赢家口径修正】

## 目标
按用户口径「超出 正负 1000(峰值)为输，每局正分为赢」修正拱猪的单局赢家与全场胜负：单局正分为赢，全场累计越过 ±1000 峰值者判负。规则文档、后端、前端、测试口径一致。

## 前置
S15 已试玩；先按 plan/改正错误.md 第 4 条核对现象与根因。用户拍板两个边界：无人得正分时是否取分最高者为赢家、越过 ±1000 者是否直接记全场末名（见该条「待确认」，未拍板则先按最保守实现并在输出里标注）。

## 必须先读
- plan/改正错误.md 第 4 条（唯一问题台账）
- plan/07-规则细则.md §2.11（约 658-665 行）、§5 胜负表（约 829 行）
- code/backend/src/game/families/gongzhu/session.py 全文（ranking/winnerSeat/loserSeat/winCounts/shouldEnd）
- code/backend/src/game/families/gongzhu/engine.py _settleRound（约 692-751 行）
- code/backend/src/game/families/gongzhu/score.py（确认计分本身已是正分有利）
- code/frontend/src/components/table/ResultModal.vue（rows/isWinner 与总账文案）
- tests/game/test_gongzhu_engine.py、test_gongzhu_session.py

## 任务
1. 先改 plan/07-规则细则.md §2.11 与胜负表：写明「单局分最高且为正者为本局赢家」「全场累计越过 ±1000 峰值时结束，越界者判负」，并处理两个待确认边界；升版本号与变更记录（参照 plan/README.md 变更记录写法）。规则未改完不得动代码。
2. 后端 code/backend/src/game/families/gongzhu/session.py：ranking 改为累计分从高到低（rank=1 为最高分）；winnerSeat = ranking()[0]；loserSeat = ranking()[-1]；winCounts 取单局分最高且为正者（无人正分按前置拍板处理）；同步 docstring 与 asDict 注释口径。
3. engine.py _settleRound（约 707 行）：本局赢家由 min(deltas) 改为「分最高且为正」的口径，与 session.ranking()[0] 一致；winner_seat 下发不变。核对 _last_pig_counts 首引逻辑不受影响。
4. shouldEnd/targetHit 维持 |累计分| >= targetScore（±1000 峰值）判定，确认越界者判负在 ranking 与前端总账都能体现。
5. 前端 ResultModal.vue：总账文案「累计总账（分低者优）」改为「分高者优」（约 301 行）；isWinner 仍直接取 result.winner_seat，不改展示结构。
6. 测试：更新 test_gongzhu_engine.py:80 的 winner_seat == ranking()[0] 断言语料，新增「正分为赢、负分输」金用例；更新 test_gongzhu_session.py 的 ranking/winCounts/winner 用例；跑全量 pytest。

## 验收清单
- [ ] 07 文档口径与用户原话一致，版本号与变更记录已回写。
- [ ] 一局 deltas = [-400, 0, +20, -120] 时 winner_seat 为 +20 的座位，不再是最低分座位。
- [ ] ranking 从高到低，rank=1 与 winner_seat 一致；winCounts 只在正分胜时计数。
- [ ] 累计分越过 ±1000 时 shouldEnd 结束且越界者排名末位（按拍板口径）。
- [ ] ResultModal 总账文案为「分高者优」，赢家高亮落在 win seat；仍是 05 §4.5.3 的结算浮层，不新增整页跳转。
- [ ] `cd code/backend/src && pytest -q` 全绿（无新增 skip）。
- [ ] `cd code/frontend && npm run build` 通过。

## 硬约束
- 规则语义只在 07 定义，先改文档再改代码；不得只改代码放过文档。
- 计分公式（score.py 羊 +100/猪负/红桃负）不改，只改胜负判定方向。
- 不改 protocol 冻结字段与事件形状；winner_seat 字段名保持。
- 本步不动牌桌骨架：只改 ResultModal 的文案与赢家高亮，位置沿用 05 §4.5.3 的结算浮层；桌面骨架改版（05 §4.5.1）统一在 I3 做，毡面、牌位、手牌行一律不动。
- 一个 commit：`fix(I0): gongzhu winner by positive score and peak threshold`。

## 完成后必须输出
1. 改动文件清单（07/session/engine/ResultModal/测试）。
2. 验收结果（pytest 与 build 输出摘要、两个边界的拍板与实现说明）。
3. 遗留问题（若有未拍板边界或关联条目受影响）。
````

---

## I1 · 牌面文字与手牌整理

> **什么时候做**：I0 通过后。三项均为展示层且互不依赖，合在一步降低联调成本。

````text
【好友扑克 · I1 · 牌面文字与手牌整理】

## 目标
一次完成三件事：(a) 牌面裸键 C9/D4 显示为中文叫法（梅花9/方片4，三族）；(b) 升级手牌新增「主牌」排序档，主牌归拢、主花色靠左；(c) 重复牌最多错开显示 2 张、角标保留 ×N，三族都应用。对应 plan/改正错误.md 第 6、8、9 条。手牌的位置与尺寸保持现状（底部居中一行），本步只改组件内部渲染与排序；桌面骨架改版在 I3 落地，届时按 05 §4.5.1 摆放。

## 前置
I0 通过；先按 plan/改正错误.md 第 6/8/9 条核对现象与根因。术语已拍板用「梅花」不改 `SUIT_NAMES`；重复牌已拍板「最多错开 2 张、保留 ×、三族都应用」。

## 必须先读
- plan/改正错误.md 第 6、8、9 条
- plan/05. UI设计规范.md §4.5.1（手牌行位置与尺寸）、§4.5.4（手牌与选择）、§4.5.5（摊牌区，确认手牌与摊牌不重排）
- code/frontend/src/utils/cards.ts（SUIT_NAMES 第 11 行、cardInfo().alt 第 130 行、rankOf/suitOrderOf）
- code/frontend/src/components/table/HandCards.vue（goldKeys 72-98、groups 122-147、排序 chip 275-294、折叠 311-364、×N 角标 417-427）
- code/frontend/src/views/RoomView.vue（sortMode 33/36-38/207-209/442-458）
- code/frontend/src/styles/main.css（.hand-scroll 289-300、.hand-group 714-718、.hand-count 731-747、.sort-chip 761-774、窄屏 1081-1083）
- code/backend/src/game/families/shuangkou/trump.py（SUIT_NAMES 66-69、suitName 100-105、isTrump 150-160、describe 217-229）
- 三族生成 label 处：gongzhu/validate.py、gongzhu/engine.py、shuangkou/follow.py、guandan/engine.py；guandan/wild.py declaredText
- types.ts TrumpView（362-372）

## 任务
1. 后端新增统一「牌键→中文」纯函数（可放 code/backend/src/game/cards.py，复用 shuangkou/trump.py 的 SUIT_NAMES/suitName 与 cards.py 的 rankLabel，避免反向依赖），输入 C9 / SQ#0 / JOKER_BIG，输出「梅花9」「黑桃Q」「大王」。
2. 用该函数替换三族生成 label 处的裸键拼接：首引/出/一对/跟/垫/明亮/暗亮/进贡/还贡/出牌组合 label，以及含裸牌键的错误 message；guandan/wild.py 的 declaredText 一并处理。保持 label 其余措辞不变。
3. 前端 cardInfo(key).alt 已是中文牌名，替换 stores/game.ts 进贡/还贡 flash、ResultModal.vue brightList、HandCards.vue 数量角 aria-label 的裸键。
4. 主牌排序：把 goldKeys 判定抽成 isTrumpKey(key, trumpView) 纯函数，供金框与排序复用；groups 增加 sortMode === 'trump' 分支（主牌在前、组内主花色靠左、再按点数/级牌/王序，非主牌沿用花色→点数降序）；HandCards 模板加第三个「主牌」chip；RoomView sortMode 类型扩为 'rank'|'suit'|'trump' 并兼容旧 localStorage 值。掼蛋无 trump 时不显示该 chip。
5. 重复牌错开：折叠态渲染最多 2 张浅扇（按索引 translateX/负 margin 叠放），保留点击代表牌整组选中语义；角标继续用 ×N（可复用 CardBadge variant="count"）；main.css 补位移/层级样式，展开态与窄屏不错位、角标仍可点。
6. 补后端 label 金用例断言（中文牌名），跑 pytest 与 npm run build。

## 验收清单
- [ ] 动作按钮显示「垫 方片4」「首引 梅花2」等中文，无 C9/D4 裸键；错误提示同样中文。
- [ ] SUIT_NAMES 保持「梅花」，05/07 文档无需改口径。
- [ ] 升级手牌可切「主牌/花色/点数」三档；主牌归拢在最左、主花色靠左；无 trump 玩法不显示主牌档。
- [ ] 重复牌折叠态最多错开 2 张、角标 ×2/×4 保留且可点展开；窄屏与展开态不错位。
- [ ] 手牌行仍保持底部居中一行（牌宽 64/72/48px），三档 chip 与 ×N 角标不把该行撑高或换行；I3 骨架改版后仍按 05 §4.5.1 居中。
- [ ] `pytest -q` 全绿；`npm run build` 通过。

## 硬约束
- 前端不得本地推断牌型；合法性仍以服务端 legal.actions 为准。
- 不改协议字段与事件形状，只改 label/message 文案与排序展示。
- 术语统一「梅花/方片」，禁止引入「草花/方块/红心」。
- 本步不改牌桌骨架：手牌行位置、毡面、牌位、动作条一律保持现状；桌面骨架改版统一在 I3 做，届时按 05 §4.5.1 落地。
- 一个 commit：`feat(I1): readable card labels and hand sorting`。

## 完成后必须输出
1. 改动文件清单（后端 label 函数与三族、前端 cards.ts/HandCards/RoomView/main.css、测试）。
2. 验收结果（中文 label 样例、三档排序与 ×N 表现的实证、pytest/build 摘要）。
3. 遗留问题（回放 ReplayBoard 口径是否需同步等）。
````

---

## I2 · 拱猪亮牌阶段「不亮牌」选项

> **什么时候做**：I1 通过后。涉及冻结协议与规则口径，先确认待确认项再动手。

````text
【好友扑克 · I2 · 拱猪亮牌阶段「不亮牌」选项】

## 目标
为拱猪亮牌阶段手里有可亮牌（猪/羊/变压器/红桃 A）的座位提供显式「不亮牌」选项，使其不必被强制明亮也能进入出牌。对应 plan/改正错误.md 第 7 条。

## 前置
I1 通过；先按 plan/改正错误.md 第 7 条核对。必须先由用户拍板三件事：(a)「不亮」是按座位整局都不亮还是对单张不亮；(b) 是否废除「已亮 3 张第 4 张强制明亮」（07 §2.5 第 432 行、§2.10 第 646 行）还是仅显式不亮时豁免；(c) 新增动作 id 是否走冻结协议升级。未拍板不得改代码。

## 必须先读
- plan/改正错误.md 第 7 条（含与第 11 条的语义差异）
- plan/07-规则细则.md §2.5（375-438）、§2.5.1（440-494）、§2.10（638-647）
- plan/README.md 第 83-85、95 行（冻结事件/动作/参数键）
- code/backend/src/game/families/gongzhu/reveal.py（validateReveal 122-145、forcedCard 156-165、initialStates 93-95）
- code/backend/src/game/families/gongzhu/engine.py（legal_actions 395-415、apply 446-458、_applyReveal 460-504、_applyPlay 543-560）
- code/backend/src/game/families/gongzhu/params.py
- ActionBar.vue、stores/game.ts、RoomView.vue act()
- tests/game/test_gongzhu_reveal.py、test_gongzhu_engine.py

## 任务
1. 按拍板结果先改 plan/07-规则细则.md §2.5/§2.10/§5.4 与 plan/README.md 冻结动作 id/参数键（若新增 reveal_skip 则 8→9 并同步 plan/04-协议设计.md），升版本与变更记录。
2. reveal.py：validateReveal 接受「空牌=不亮」语义（或新增独立校验）；forcedCard 对已选择不亮的持有者失效；forcedCard 的统计范围明确为全局还是按座位（按拍板）。
3. engine.py：legal_actions 在有可亮牌座位生成显式「不亮」动作；apply 分发该动作；GongzhuRound 增加按座位的「已表态/跳过」集合；_applyReveal 去掉无条件的自动补明（或按豁免条件门控）；亮牌窗关闭粒度按拍板决定（保持首引 play 关闭，或所有座位表态后关闭）。
4. params.py：新增跳过开关（如 allow_no_reveal）及与 allow_dim_reveal 的冲突规则。
5. 前端：ActionBar.vue 的 others 兜底或显式分支渲染「不亮牌」按钮（文案必须带对象，与升级「不亮主」区分，05 §4.5.2），提示文案同步；stores/game.ts 增 skip 发送与事件处理；RoomView.vue 确认兜底透传覆盖新动作 id。按钮加在当前动作条的明亮/暗亮同一排，不新增底栏或独立面板（动作条浮层化在 I3 落地，本步不提前改）。
6. 测试：更新 test_gongzhu_reveal.py 中「逼亮为基线」的断言（58-80 行）为拍板口径；新增「显式不亮」与「不亮者不被强制补明」用例；跑 pytest 与 npm run build。

## 验收清单
- [ ] 07 与 README 冻结项口径按拍板更新，版本/变更记录回写。
- [ ] 有可亮牌座位出现「不亮牌」按钮，点击后该座位不再出现明亮/暗亮按钮且可推进到出牌。
- [ ] 「不亮牌」按钮与明亮/暗亮同排，未新增底栏、未遮挡手牌（动作条浮层化在 I3 统一改版）。
- [ ] 选择不亮的持有者不会被 forcedCard 强制补明（按拍板）。
- [ ] 亮牌窗能正常关闭进入 PHASE_PLAY，四家无卡死。
- [ ] 与第 11 条「不亮主」语义不混淆，文档与按钮文案区分清楚。
- [ ] pytest -q 全绿；npm run build 通过。

## 硬约束
- 冻结协议变更必须先改 plan/README.md 与 04，再改代码。
- 暗亮只有计数、不下发牌面的隐私边界不变。
- 不得用 pass 动作充当不亮（拱猪明确拒绝 pass）。
- 本步不改牌桌骨架：动作条保持现状（浮层化在 I3 落地），新按钮只加在当前动作条内，不新增底栏。
- 一个 commit：`feat(I2): gongzhu explicit no-reveal option`。

## 完成后必须输出
1. 文件清单（规则/协议/后端/前端/测试）。
2. 验收结果（三个拍板项的实现说明 + pytest/build + 走局观察）。
3. 遗留问题（与第 11 条的一致性、协议升级影响）。
````

---

## I3 · 桌面骨架对齐 majiang + 桌面摊牌展示（三族通用）

> **什么时候做**：I2 通过后。桌面骨架重构 + 跨三族数据契约变更，先在 05 补设计口径（§4.5.1/§4.5.5）。

````text
【好友扑克 · I3 · 桌面骨架对齐 majiang + 桌面摊牌展示（三族通用）】

## 目标
两件事一起做，因为共用同一块牌桌舞台：

1. **桌面骨架**：把牌桌从「顶栏多行卡片 + 整卡座位 + 右栏聊天 + 底部 dock」改成 majiang 式一屏牌桌——单行顶栏、观战条独占一行、全宽毡面（`max-w-[1120px]`、圆角 28px）、内层出牌矩形、四席位牌位贴毡面留白带、自己只留内联小条 + 底部居中手牌、动作条改浮层、聊天改右侧浮层抽屉。版式唯一权威是 plan/05. UI设计规范.md §4.5.1，参照实现是 `../../majiang/code/frontend/src/views/RoomView.vue`。
2. **四方位摊牌区**：在内层矩形里按席位摊开已出/已收牌面，修上一墩收牌姓名，把红桃/猪/羊/变压器分牌标明收到者，明亮牌显示牌面。口径见 05 §4.5.5。

对应 plan/改正错误.md 第 1、2、3、5 条。本步**只做桌面端**：手机端不套这套骨架，另出独立客户端（I3A / 05 §4.9）。

## 前置
I2 通过；先按 plan/改正错误.md 第 1/2/3/5 条核对。已确认第 5 条适用三族，非拱猪专属。用户已拍板两条版式口径：(a) 桌面布局必须参照 majiang，不再沿用「整卡 SeatBox + 右栏聊天 + 底部 dock」的旧版式；(b) 摊牌区落在毡面内层出牌矩形内，四方位为对家上 / 左家左 / 右家右 / 自己下，圆心居中。

## 必须先读
- plan/改正错误.md 第 1、2、3、5 条
- plan/05. UI设计规范.md §4.5.1（桌面骨架：结构图 + 尺寸表）、§4.5.2（族信息胶囊）、§4.5.3（状态）、§4.5.5（四方位摊牌区）、§4.8（聊天浮层）、§7（断点降级）、§9（验收项 11–13）
- plan/07-规则细则.md §1.3/§2.5（各族明牌来源）
- 参照实现（只读）：../../majiang/code/frontend/src/views/RoomView.vue（header/观战条/毡面/底部手牌/动作条浮层）、components/table/{ScoreBoard,PlayerSeat,DiscardRiver,HandTiles}.vue
- code/backend/src/game/base.py（public_state 契约）、code/backend/src/realtime/snapshot.py（buildSnapshot/ seatView 69-180）
- 三族 engine.py 的 public_state/_trickView/to_state：shuangkou 285-352/380-393/956-1005、gongzhu 268-324/333-346/783-820、guandan 319-392/440-460/1042-1079
- gongzhu/engine.py _resultView 369-381（缺 detail）、_revealDetail 753-766
- code/frontend/src/views/RoomView.vue（room-stage 骨架 341-422、room-dock 424-480）、components/table/{SeatBox,TrickArea,ChatDrawer,ScoreBoard}.vue、styles/main.css（`.room-stage` 414-467、`.room-dock` 697-718、`.hand-*` 710-747）
- code/frontend/src/stores/game.ts（event.played 461-492、trick_settled 497-516、normalizeSnapshot 121-142、applySnapshot 337-348）
- types.ts TrickView 472-478、SeatView 430-453、Snapshot 554-593
- components/table/TrickArea.vue、CardFace.vue、CardBadge.vue

## 任务
1. 先回写 plan/05. UI设计规范.md（§4.5.1 骨架、§4.5.2 族信息胶囊、§4.5.3 状态、§4.5.5 摊牌区、§4.8 聊天、§7 断点、§9 验收），07 只补「明牌来源」一句、不改规则；口径确认后再动代码。
2. 顶栏：牌桌路由不渲染 AppHeader；ScoreBoard 改单行（`min-h-14`，左组 房名/邀请码/群徽标/模板胶囊，右组 局数·庄家·余牌·连接·皮肤/音效/聊天/收桌），族内信息收成毡面右上留白带的 `.table-chip` 胶囊行，删除现有第二行 `score-stats` 统计块。
3. 观战条：从「牌桌内横幅」改为顶栏下方独立一行 `h-9`，文案「正在观战：X · n/10」+「切换」+「取消跟随」；观战时以被关注者为底边本家视角（`right/across/left` 顺时针）。
4. 毡面骨架：新增 `.felt-panel`（`max-w-[1120px]`、`rounded-[28px]`、`shadow-table`、`p-3`、撑满高度）与内层 `.felt-inner`（`rounded-2xl`、`bg-felt-950/25`、`1px rgba(247,243,232,.06)`）；页面容器改 `h-screen overflow-hidden`，拆掉 `.room-dock` 骨架（手牌与动作条按第 5 条移入毡面内），动作条改 `absolute inset-x-0 bottom-24` 浮层。
5. 四席改造：对家改小名牌 `seat-plate`（贴毡面顶部居中、≤440px、只留头像/昵称/徽标/张数）；左家/右家改 `96–140px` 竖留白带内的横卡；自己改毡面底部内联小条（头像 + 昵称 + 累计分/本局分）+ 下一行居中手牌；SeatBox 不再渲染整卡玻璃面板，`.room-stage` 网格按 05 §4.5.1 重排（top / left+river+right / self+hand）。
6. 摊牌区：新增 `components/table/ExposedZone.vue`，3×3 网格四方位 + 圆心（余牌数 / 第 M 墩）；按席位摊开已公开牌面并贴「昵称 · 出 N / 收 N」；分牌 `score-chip` 标收到者；明亮牌 `CardFace` + `badge-reveal`、暗亮只显计数；`TrickArea` 只保留内层上缘的「上一墩 X 收 N 张」文字条，不重复渲染牌面。
7. 数据契约：后端为三族补按席位公开字段（`played_by_seat` 或 `trick.history`）；双扣/拱猪把 `captured` 从 `to_state()` 提升到公开视图，至少含红桃/猪/羊/变压器四类分牌牌面；掼蛋用事件日志累计；已有明牌来源（拱猪 `bright_cards`/`detail.reveal`、掼蛋 `tribute`、双扣 `bottom`）纳入同一摊牌视图。
8. `gongzhu/engine.py _resultView` 带 `detail`，避免快照刷新冲掉结算亮牌明细。
9. 前端 store 与聊天：`event.trick_settled` 保存 `winner_seat` 进 `lastTrick` 并累计 `played_by_seat`；RoomView 传 `:last-trick-winner`；`TrickArea.winnerName` 改用 `winner_seat`（修第 1 条）；聊天由右栏改右侧浮层抽屉（顶栏入口 + 遮罩）。
10. 测试与走局：三族各补快照字段与摊牌数据用例；`pytest -q` + `npm run build`；1440×900 截图与 05 §4.5.1 逐项对照，并在 1440/1280/1024/768 各过一遍（手机端见 I3A）。

## 验收清单
- [ ] 05 §4.5.1/§4.5.2/§4.5.3/§4.5.5/§4.8/§7/§9 已按本步回写并升版本，与 07、本文件无冲突。
- [ ] 1440×900 下骨架与参照图同构：顶栏单行（左右两组）、观战条独占一行、毡面圆角 28px + 内层出牌矩形、对家牌位贴顶居中、左右横卡垂直居中、自己内联小条 + 底部居中手牌、动作条浮层不占布局。
- [ ] 桌面端整页无纵向滚动条，牌桌一屏装完；1024/1280/1440 均成立，768 走同一入口的窄版降级（骨架结构不变）；手机端不在本步范围（见 I3A）。
- [ ] 聊天为右侧浮层抽屉，开关前后毡面宽度不变；族信息胶囊单行可横向滚动，未把顶栏撑成两行。
- [ ] 「上一墩 X 收 N 张」中 X 为本墩赢家（winner_seat），不再是首引者。
- [ ] 红桃/猪/羊/变压器分牌在桌面摊牌区与结算都标明收到者姓名。
- [ ] 明亮牌显示牌面、暗亮只显计数，隐私边界不变。
- [ ] 三族均有四方位摊牌区，重连后能由快照补齐历史牌面。
- [ ] 拱猪结算亮牌明细在快照刷新后不丢失。
- [ ] `cd code/backend/src && pytest -q` 全绿；`cd code/frontend && npm run build` 通过。

## 硬约束
- 版式以 05 §4.5.1/§4.5.5 为唯一权威；majiang 只作参照实现，不得照搬麻将的牌种、吃碰杠胡与字段。
- 桌面骨架只在 `lg+`（≥1024px）成立；`<1024` 在同一入口内收窄，不改结构、不转单列；手机端不在本步范围，不动 `mobile.html`（I3A 才建）。
- 手牌明文只给本人；摊牌区只展示已打出/已公开（明亮/贡牌/底牌）牌面，不得泄露他人手牌。
- 三族字段形状尽量统一，族差异放各自子对象，不改既有 trick 核心字段。
- 前端不本地推断规则，只消费服务端公开字段。
- 一个 commit：`feat(I3): majiang-style table skeleton and exposed cards`。

## 完成后必须输出
1. 文件清单（05/07/三族 engine/snapshot/ScoreBoard/SeatBox/ExposedZone/RoomView/main.css/store/测试）。
2. 验收结果（1440×900 截图与 05 §4.5.1 逐项对照结论 + 5 视口结论 + 三族走局 + pytest/build）。
3. 遗留问题（回放 ReplayBoard 是否同步摊牌、TrickArea 与摊牌区的边界、桌面窄窗是否还要再收一档；手机端另出独立客户端，见 I3A）。
````

---

## I3A · 移动端独立客户端（`mobile.html` → `/pokermobile/`）

> **什么时候做**：I3 通过后。桌面骨架定稿再出手机端，避免两端同时改版互相返工。

````text
【好友扑克 · I3A · 移动端独立客户端】

## 目标
手机端不套 05 §4.5.1 的桌面骨架（四席 + 内层矩形 + 整排手牌 + 浮层动作条在 375×667 里会被压到不可用），照 majiang 的做法单出一套移动客户端：`mobile.html` 独立入口、`npm run build:mobile` 独立产物 `dist-mobile`、部署 `/pokermobile/`；路由只保留打牌闭环，牌桌横屏三段式 + 独立动作槽。口径以 05 §4.9（移动客户端）、§7（三端策略）为准。

## 前置
I3 通过（桌面骨架与摊牌区已定稿）；05 §1/§3/§4.5/§4.9/§5.2/§7/§9 已按双端回写；01/06 的路径前缀尚未含 `/pokermobile/`，本步一并补。

## 必须先读
- plan/05. UI设计规范.md §4.9（移动客户端入口/构建/路由/布局）、§7（三端策略）、§5.2（手机牌宽 48px、摊牌 44px）、§4.5.5（摊牌方位顺序）
- plan/01-系统架构设计.md 路径前缀段（373、391、483 行）、plan/06-实施计划.md（198、330、420 行）
- 参照实现（只读）：../../majiang/code/frontend/{vite.config.ts、mobile.html}、src/mobile/{main.ts、router.ts、App.vue、views/MobileRoomView.vue、components/LandscapeGate.vue、composables/useViewportHeight.ts、composables/useOrientation.ts、styles/mobile.css}
- code/frontend/{vite.config.ts、index.html、package.json}、src/{main.ts、router/index.ts、styles/main.css}
- code/frontend/src/components/table/{ActionBar.vue、ResultModal.vue、SpectatePanel.vue、CardFace.vue}
- code/deploy/{build.sh、release.sh}、code/deploy/nginx/poker.conf.template、docs/部署.md

## 任务
1. 先回写 05 §4.9 与 §7，并核对 01/06 的路径前缀不冲突；文档先行。
2. 双入口：新增 `mobile.html`（`viewport-fit=cover`、`maximum-scale=1`、`color-scheme: dark`、iOS 全屏 meta）；`vite.config.ts` 按 mode 切 `base`（`/pokerapp/` ↔ `/pokermobile/`）、`outDir`（`dist` ↔ `dist-mobile`）与 `rollupOptions.input`（`index.html` ↔ `mobile.html`）；`package.json` 增 `dev:mobile`、`build:mobile`。
3. 视图根：新建 `src/mobile/{main.ts、App.vue、router.ts、views/、components/、styles/mobile.css}`；共用 `src/{stores、api、audio、types、utils}` 与 `src/styles` 主题，移动端只做增量覆盖；复用桌面 `ActionBar`/`ResultModal`/`SpectatePanel`/`CardFace`。
4. 路由范围：只保留 `/login`、`/groups`、`/`、`/room/:code`、`/history`；规则模板、皮肤、成员管理不实现，落 `DesktopOnlySheet`「这项请在电脑上操作」；守卫与桌面同源。
5. 移动牌桌：纵向三段（顶栏信息带 → 左右 62px 竖条 + 对家横条 + 中央内层摊牌 → 自己小条 + 手牌），动作条占**独立底部槽位**、不覆盖手牌；牌桌只在横屏可用，竖屏给横屏引导（尽力全屏 + 锁横屏，失败引导手动旋转，可「先这样看」）；`100dvh` + `env(safe-area-inset-*)`，首帧写入 `--app-vh` 防地址栏抖动。
6. 摊牌区复用：四方位顺序与桌面一致（对家上 / 左家左 / 右家右 / 自己下），手牌 48px、摊牌 44px 不压缩，圆心保留余牌数与第 M 墩。
7. 部署与发版：`nginx/poker.conf.template` 增 `/pokermobile/`（`index mobile.html`、SPA 回退 mobile.html、`assets/` 长缓存）；`build.sh` 同时产出 dist 与 dist-mobile 并各自打 tar；`release.sh` 分别原子替换两个目录；`docs/部署.md` 缓存表、回滚与验收命令同步。
8. 回归：桌面端零变化（`npm run build` 产物结构与 `/pokerapp/` 行为不变）；`npm run build:mobile` 通过；两端各登录 / 开桌 / 打完一局。
9. 文档回写：01 路径前缀、06 实施计划、README 前缀清单与变更记录、本文件状态表 I3A。

## 验收清单
- [x] `npm run build` 与 `npm run build:mobile` 均通过；产物分别为 `dist/index.html`、`dist-mobile/mobile.html`，资源路径分别带 `/pokerapp/`、`/pokermobile/`；互不混入对方 HTML。
- [ ] `/pokermobile/` 可登录、可进群、可开桌、可在 667×375 横屏打完一局，WS 连同一后端。（未实测：本机 MySQL 3307 与后端 8010 不可用）
- [x] 375×667 竖屏进牌桌只出横屏引导；「先这样看」可用，转横屏自动消失，再转竖屏重新出现。
- [x] 移动端动作条占独立槽位不遮手牌；手牌 48px 单行横向滚动、摊牌 44px 完整可见；桌面四方位语义不变（手机在 375 高下改两行紧凑版式：左上对家右 / 自己 + 圆心）。
- [x] 规则模板 / 皮肤 / 成员管理在移动端给「请用电脑」，无半成品页面。
- [ ] 桌面端零回归：`/pokerapp/` 入口、布局与产物解压结构与 I3 验收时一致。（构建产物结构与入口已核对；整局走局未实测）
- [ ] Nginx 两前缀均可访问，`/pokermobile/assets|cards|audio/` 长缓存，SPA 回退各指自己的 HTML。（配置已写，未部署验证）
- [x] 01/06/README/05/本文件的状态与路径前缀已回写。

## 硬约束
- 移动端不改协议、不改后端、不改表结构；只加前端入口与视图。
- 桌面骨架（05 §4.5.1）不为手机让步；手机也不复用桌面 §4.5.1 骨架，两端排布各自独立。
- 两份产物互不包含对方 HTML；任一端都不出现整页纵向滚动条。
- 手机端不得出现桌面专属入口（皮肤 / 规则编辑 / 成员管理只给提示）。
- 一个 commit：`feat(I3A): standalone mobile client at /pokermobile/`。

## 完成后必须输出
1. 文件清单（mobile.html、vite/package、src/mobile/*、deploy/nginx/docs、文档回写）。
2. 验收结果（两个 build 摘要 + 两端走局 + 竖屏引导 + 桌面零回归证据）。
3. 遗留问题（是否需要 App 壳 / 二维码入口、移动端回放是否后续补）。
````

---

## I4 · 升级跟牌部分缺门无出牌按键

> **什么时候做**：I3 通过后。后端规则 bug，前端不改。

````text
【好友扑克 · I4 · 升级跟牌部分缺门无出牌按键】

## 目标
修复升级(双扣)「领出 N 张、跟牌家手里有该花色但不足 N 张」时无法出牌的 bug：允许先跟完手里全部该花色、其余用副牌垫够 N 张。对应 plan/改正错误.md 第 10 条。

## 前置
I3 通过；先按 plan/改正错误.md 第 10 条核对。确认根因在后端 validateFollow/enumerateFollows，前端行为符合设计不改。

## 必须先读
- plan/改正错误.md 第 10 条
- plan/07-规则细则.md §1.6（195-198）、§1.7（229-230）、§5.4 用例 34/35
- code/backend/src/game/families/shuangkou/follow.py：validateFollow 167-207、_minimalFollow 310-332、_minimalRuff 335-353、enumerateFollows 356-401
- shuangkou/patterns.py isTractor/patternOf（160-209）
- shuangkou/engine.py legal_actions 412-457、_applyPlay 跟牌分支
- shuangkou/trick.py beats（无需改，确认即可）
- tests/game/test_shuangkou_follow.py、test_shuangkou_patterns.py

## 任务
1. 先改 plan/07-规则细则.md §1.6：补「有 F 但 0<count(F)<N 时，先跟出全部 F，不足部分用副牌垫，垫牌视为最小、不参与比大小」口径，升版本与变更记录。
2. validateFollow()：把 `if pool:` 拆三支——len(pool)>=expected 保持现状（全出该组 + 对子数检查）；0<len(pool)<expected 要求打出的牌包含 pool 全部牌、其余任意副牌补足、对子要求按手里该组实际能凑出的算；not pool 保持缺门垫牌/毙牌逻辑。
3. enumerateFollows()：0<len(pool)<expected 时 source 不能只取 pool，改为「全部 pool 牌 + 从 hand-pool 取 expected-len(pool) 张」组合；确保 _minimalFollow 构造的「2 方片+2 副牌」能通过 validateFollow 并出现在 options；必要时给 partial-follow 生成若干可选组合。
4. 不改 engine.py legal_actions 与 trick.py beats（比较逻辑对 mixed 垫牌判最小已正确）。
5. 补测试：test_shuangkou_follow.py 新增「领 ♦7♦7♦8♦8、跟家 2 方片 + 2 副牌合法且出现在 legal」「2 方片却出 4 张全副牌非法」；test_shuangkou_patterns.py 新增 ♦7♦7♦8♦8 在级牌非 7 为 TRACTOR、级牌=7 且有主为 MIXED。跑全量 pytest。

## 验收清单
- [ ] 07 §1.6 已补部分缺门口径并升版本。
- [ ] 领 4 张方片 7788、跟家 2 方片 + 2 副牌时，legal.actions 含对应 play 动作、界面出现「出牌」按钮。
- [ ] 只出 2 方片（张数不足）与出 4 张全副牌（弃方片）均非法。
- [ ] 该垫牌组合参与比较时判为最小，不误赢墩。
- [ ] 完全缺门的垫牌/毙牌行为未回归。
- [ ] pytest -q 全绿。

## 硬约束
- 规则语义先改 07 再改代码；不动计分与比较口径。
- 前端不改，仍只消费 legal.actions。
- 保持现有金用例全绿，不放松其他跟牌约束。
- 本步不动牌桌骨架与摊牌区：I3 定稿的单行顶栏、毡面、四席牌位、浮层动作条一律不改，「出牌」按钮出现在该浮层内。
- 一个 commit：`fix(I4): shuangkou partial-void follow with side cards`。

## 完成后必须输出
1. 文件清单（07/follow.py/两个测试）。
2. 验收结果（复现脚本或走局 + pytest 摘要）。
3. 遗留问题（是否需要给跟牌侧加强制改小兜底等）。
````

---

## I5 · 升级亮主「不亮主」体验确认

> **什么时候做**：I4 通过后。功能是核实已实现，本步以确认为主、增强为辅。

````text
【好友扑克 · I5 · 升级亮主「不亮主」体验确认】

## 目标
确认升级(双扣)亮主阶段「不亮」按钮实测可见可点、能推进到出牌；若不可见或体验不佳再做最小增强。对应 plan/改正错误.md 第 11 条。

## 前置
I4 通过；先按 plan/改正错误.md 第 11 条核对。已核实功能已实现（bidding.py skipOption + engine.py legal_actions 追加），本步不得直接当成「缺功能」重写。

## 必须先读
- plan/改正错误.md 第 11 条（含与第 7 条的语义差异）
- plan/07-规则细则.md §1.3 第 150 行（无人亮主翻底定主）
- code/backend/src/game/families/shuangkou/bidding.py skipOption 148-150、apply 154-200、flipTrump 225-265
- shuangkou/engine.py legal_actions 419-424、_applyBid 484-518、_advanceBid 526-544、_closeBid 546-606、_applyBury 624-669
- ActionBar.vue bids 渲染 57-59/148-157、提示文案 100-102
- stores/game.ts bid 872-876、RoomView.vue act 145-169
- plan/README.md 第 85 行冻结动作 id

## 任务
1. 实测一局：轮到亮主时确认动作条出现「不亮主」按钮（文案按 05 §4.5.2，必须与拱猪「不亮牌」区分）；有可亮牌与无可亮牌两种情况都点一次，确认都能推进 bid_turn，四家表态后进入扣底与出牌；无人亮主时翻底定主生效。
2. 若实测正常：不改代码，只回写 plan/改正错误.md 第 11 条状态为「已确认无需改」并在输出说明。
3. 若「不亮主」看不到/点不到：排查可见性与样式（btn-ghost 次级、混在一排亮主按钮里），做最小增强让它更醒目；动作 id 复用 reveal_trump+空牌保持不变；增强只落在 I3 定稿的动作条浮层内（05 §4.5.1），不新增底栏或面板。
4. 文案统一：服务端 `bidding.py skipOption()` 的 label 若仍是「不亮」，改为「不亮主」并同步相关测试；前端只渲染服务端 label，不自行改字。
5. 仅当用户明确要求「不亮主」成为独立动作时：新增 skip_bid id，改 bidding.py/engine.py、plan/README.md 第 85 行与 plan/04-协议设计.md、ActionBar.vue、stores/game.ts、types.ts，并补测试；否则不做。
6. 跑 pytest 与 npm run build。

## 验收清单
- [ ] 亮主阶段「不亮主」按钮实测可见可点，有/无可亮牌都能提交并推进。
- [ ] 按钮文案为「不亮主」、拱猪为「不亮牌」，两处同屏或前后出现不会混淆（05 §4.5.2）。
- [ ] 四家表态后进入扣底与出牌，无人亮主时翻底定主，无卡死。
- [ ] 与拱猪第 7 条「不亮分牌」语义区分清楚，未误改拱猪逻辑。
- [ ] 改正错误.md 第 11 条状态按实测回写。
- [ ] pytest -q 与 npm run build 通过（若有代码改动）。

## 硬约束
- 功能已实现，优先确认与最小增强，禁止无依据重写亮主流程。
- 改独立动作 id 必须先改冻结协议文档（README/04）。
- 不改翻底定主与坐庄规则。
- 本步不改牌桌骨架；按钮位置与样式沿用 I3 定稿的动作条浮层（05 §4.5.1）。
- 一个 commit（仅当有改动）：`fix(I5): make no-bid option discoverable`。

## 完成后必须输出
1. 改动文件清单（可能为空）。
2. 验收结果（实测走局记录、是否需增强的结论）。
3. 遗留问题（独立动作 id 是否留作后续）。
````

---

## I6 · 验收与回归

> **什么时候做**：I0–I5 全部通过后，作为修正批次收尾。

````text
【好友扑克 · I6 · 验收与回归】

## 目标
对 plan/改正错误.md 全部 11 条逐条回归验收，三族各走一局并检查回放，桌面与移动两端各打完一局，确认修正无回归、文档口径一致。

## 前置
I0–I5 均通过且状态已回写；全部代码改动已提交为各自可回退 commit。

## 必须先读
- plan/改正错误.md 全文（11 条 + 关联与待确认汇总）
- plan/step-prompts.md 当前状态表与附录 A（I0–I6、I3A 行）
- plan/05. UI设计规范.md §4.5.1（桌面骨架）、§4.5.5（四方位摊牌区）、§4.9（移动客户端）、§7（三端策略）、§9（验收项 11–15）
- plan/README.md 变更记录
- docs/开发指南.md（发版前自检）

## 任务
1. 后端全量：`cd code/backend/src && pytest -q`，要求全绿、无新增 skip。
2. 前端双端构建：`cd code/frontend && npm run build`（含 vue-tsc）与 `npm run build:mobile` 均通过，产物分别落 `dist`、`dist-mobile`。
3. 三族各走完整一局并回放，逐条核对改正现象：拱猪核对第 1/3/4/7 条，升级核对第 8/10/11 条，三族共同核对第 5/6/9 条，拱猪分牌核对第 2 条。
4. 核对文档口径：07 §1.3/§1.6/§2.5/§2.11、05 §4.5.1 桌面骨架与 §4.5.5 摊牌区、05 §4.9 移动客户端、README 冻结 id 与代码一致。
5. 双端布局回归：桌面 1440/1280/1024/768 四视口截图按 05 §4.5.1 逐项核对（顶栏单行、观战条独立一行、毡面圆角与内层矩形、四席牌位、手牌行、动作条浮层、聊天浮层抽屉），并确认桌面端整页无纵向滚动；移动端 667×375 横屏打完一局、375×667 竖屏只出横屏引导。
6. 两文档一致性自检：05 §4.5.1/§4.5.2/§4.5.3/§4.5.5/§4.9/§4.8/§7/§9 与本文件 I0–I6/I3A（布局口径、每步范围、按钮文案）无冲突；有冲突先改文档再收尾。
7. 回写 plan/step-prompts.md 状态表 I0–I6 为已完成日期、plan/改正错误.md 各条状态、plan/README.md 变更记录与文档状态；写发布记录（如 plan/v0.2.x-修正批次.md）。
8. 更新版本号三处（config/basicSettings.py VERSION、package.json、登录页 __APP_VERSION__）。

## 验收清单
- [ ] 11 条改正逐条有验收结论（通过/遗留），与台账状态一致。
- [ ] `pytest -q` 全绿、`npm run build` 与 `npm run build:mobile` 均通过。
- [ ] 三族各一局可打完并回放，无卡死、无规则回归。
- [ ] 文档口径（07/05/README）与代码一致，版本号三处一致。
- [ ] 桌面 1440/1280/1024/768 截图与 05 §4.5.1 逐项一致（顶栏单行、观战条、毡面内层、四席牌位、手牌行、动作条浮层、聊天浮层），桌面端均无整页纵向滚动。
- [ ] 移动端 `/pokermobile/` 667×375 横屏打完一局，375×667 竖屏只出横屏引导，动作槽不遮手牌（05 §4.9）。
- [ ] 05 与本文件对桌面布局、移动客户端、I0–I6/I3A 每步范围的描述一致，无互相矛盾的条款。
- [ ] 状态表、变更记录、发布记录均已回写。

## 硬约束
- 发版前必须有可回滚备份点；不删除台账中未解决的问题，只改状态。
- 任一金用例不通即不验收，先修再发。
- 桌面骨架与 05 §4.5.1 不一致不算验收通过；不得以「功能可用」放过版式偏差。
- 一个 commit：`release(I6): fix batch v0.2.x trial acceptance`。

## 完成后必须输出
1. 文件清单（台账/状态表/变更记录/发布记录/版本三处）。
2. 验收结果（11 条逐条结论 + pytest/build + 三族走局摘要）。
3. 遗留问题（未修体验项与下一版计划）。
````

---

## 附录 A · 步骤与里程碑对照

| 步骤 | 里程碑 | 交付 |
| --- | --- | --- |
| S0 | M0.5 | 01–04、06 文档与口径冻结 |
| S1 | M1 | 后端骨架与 /api/health |
| S2 | M1 | USER_BASIC + 14 张 pk_* + 生成链路 |
| S3 | M1 | 登录链路与 JWT |
| S4 | M1 | 群实体与数据隔离 |
| S5 | M1 | 三族注册、模板与快照 |
| S6 | M1 | 房间与实时骨架（可开空房、可进大厅） |
| S7 | M1 | 前端四页与设计系统 |
| S8 | M2 | 拱猪引擎 |
| S9 | M2 | 牌桌前端与拱猪联调（一场拱猪可打完） |
| S10 | M3 | 升级(双扣)引擎与差异 |
| S11 | M3 | 掼蛋引擎与差异（三族全通） |
| S12 | M4 | 战绩、排行、回放 |
| S13 | M4 | 内置皮肤托管 |
| S14 | M5 前 | 部署、发版、回滚 |
| S14A | M5 前 | 音效系统（自制 CC0 合成音 + 前端模块 + 偏好 UI + 缓存） |
| S15 | M5 | 群内试玩与发布 |
| I0 | M6 · 修正批次 | 拱猪计分与赢家口径修正（改正 #4） |
| I1 | M6 · 修正批次 | 牌面文字与手牌整理（改正 #6/#8/#9） |
| I2 | M6 · 修正批次 | 拱猪亮牌阶段「不亮牌」选项（改正 #7） |
| I3 | M6 · 修正批次 | 桌面骨架对齐 majiang + 桌面摊牌展示（改正 #1/#2/#3/#5） |
| I3A | M6 · 修正批次 | 移动端独立客户端 `mobile.html` → `/pokermobile/`（05 §4.9） |
| I4 | M6 · 修正批次 | 升级跟牌部分缺门无出牌按键（改正 #10） |
| I5 | M6 · 修正批次 | 升级亮主「不亮主」体验确认（改正 #11） |
| I6 | M6 · 修正批次 | 验收与回归（覆盖全部 11 条） |

## 附录 B · 每步固定输出格式

```text
## 改动文件
- path: 说明

## 验收结果
- [x] 条目 —— 命令/证据
- [ ] 未通过条目 —— 原因

## 遗留问题
- 问题 / 影响 / 建议下一步
```

## 附录 C · 待办与已知遗留

| 项 | 状态 |
| --- | --- |
| 掼蛋过 A 门槛 | 默认 1+3；“必须双下”留开关；S0 记录为 ❓ |
| 金用例计数口径 | 00 §11 写 52 条，07 §5.4 实际条数更多；S0 统一 |
| 抄底 / 甩牌罚分 / 6 人 3 副 | 不启用，仅保留文档说明 |
| 拱猪一副牌 ×12 | 不做，单局分 ×1；跨副数平衡用不同模板 targetScore |
| 自定义皮肤上传 | 一期不做（05 §5.5），表与占位已留 |
| 音效 | S14A 实施；自制 CC0 合成音，协议零改动，详见 08-音效规划.md |
| AI 托管 | 不在本项目范围 |
| 报牌人声 | S14A 合成音阶段不做；随后按 08 §1 决策 3 追加 `voice-xiaoyi`（205 条 zh-CN-XiaoyiNeural 人声，构建期入库、无服务端 TTS），05 §4.8 为现行口径 |
| 观战名单 / 观战历史 | 不做；只展示每座人数，关系只存内存 |
| 多进程 / 横向扩容 | 不做；单进程房态在内存 |
