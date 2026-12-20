# 好友扑克

好友群里打三种牌的服务端权威实现：**升级(双扣)（别名：双抠 / 拖拉机 / 80 分）**、**拱猪（一副 / 两副）**、**掼蛋**。

自建的理由只有三条：规则按我们自己的口径跑、每局有记录可回放、跨群来一桌人发个邀请码就行。

## 现在到哪了

| 阶段 | 状态 |
| --- | --- |
| M0 规则定稿 | ✅ [plan/07-规则细则.md](plan/07-规则细则.md) v0.5.0（62 条金用例；U9 回归全绿） |
| M0.5 规划文档 | ✅ [plan/00-总体规划.md](plan/00-总体规划.md) v0.2；01–04、06 草案 v0.1（04 v0.6、06 v0.5 已按 U/W 批次回写）；[05. UI设计规范.md](plan/05.%20UI设计规范.md) v0.9 已实施（W1 实现、W2 验收通过：整理牌组合候选循环）；step-prompts U0–U9 已完成，W0–W2 完成 |
| M1 骨架 | ✅ S1–S7：骨架、表结构生成、账号与 JWT、好友群隔离、规则族与模板、房间与实时、前端骨架 |
| M2 拱猪跑通 | ✅ S8–S9（拱猪引擎与牌桌联调） |
| M3 三玩法 | ✅ S10–S11（升级(双扣)、掼蛋引擎与牌桌差异） |
| M4 战绩与回放 | ✅ S12–S13（战绩/统计/排行/回放、内置皮肤） |
| M6 试玩修正批次 | ✅ I0–I6 / I3A（v0.2.1，2026-12-14） |
| M7 牌桌 UI 叠放批次 | ✅ U0–U5（2026-12-15；手牌竖列叠放、整理牌、只显示最后一轮、拱猪收获行、移动端同步） |
| M8 邀请码与竞拍亮主 | ✅ U6–U9（v0.3.0，2026-12-15；无群大厅邀请码入口、升级亮主四家同时竞拍、统一验收） |
| M9 整理牌组合批次 | ✅ W0–W2 完成（2026-12-20；整理牌组合候选循环；W2 浏览器三族桌面/手机验收通过，已随 v0.3.7 发版） |
| M10 试玩修订批次 | ✅ v0.3.8（2026-12-20；本局打几大号徽标、贡牌/还贡仅贡牌阶段显示、手牌点数排序按本族牌点大小、掼蛋取消三带一） |

## 目录

```
poker/
├─ plan/     唯一规划来源：00 总体规划、01~06 设计文档、07 规则细则
├─ docs/     运行视角说明：系统总览 / 开发指南 / 部署 / 运维与备份
└─ code/
   ├─ backend/src/    FastAPI 后端（main / processor / game / realtime / common / config / database / tools / tests）
   ├─ frontend/       Vue 3 + Vite + Tailwind
   ├─ deploy/         发版与回滚脚本
   └─ ops/            备份、清理、监控
```

三条硬约束：

1. 后端代码整体下沉一层，一律 `code/backend/src/*`。
2. 运行期产物与代码分离：日志只进 `code/backend/log`，附属数据只进 `code/backend/data`。
3. 表结构只通过 `database/*.txt` + 生成器变更，业务层禁止裸 SQL 与 ORM。

## 关键口径（与线上平台不同，别照抄别人的）

| 项 | 本项目口径 |
| --- | --- |
| 升级(双扣) | 升级型：有庄家、底牌、5/10/K 分牌、抠底。跑牌型（温州 / 千变 / 百变）**不在范围内** |
| 抠底 | `底分 × 末手张数`，**仅闲家赢末轮**触发；底牌 `4N` 向下取整到整除且 ≥4 张 |
| 升级(双扣)无主局 | **亮大王/小王即无主**：主花色为空，主牌 = `2N` 张王 + `4N` 张四色级牌（级牌仍是主牌） |
| 拱猪亮牌 | 逐张权重求和：未亮 1 / 暗亮 2 / 明亮 4（两张都明亮 = 8，不叠乘） |
| 拱猪对子 | **方片对子最大**，其余花色对子最小（跨牌型判定：♠KK 输给 ♠A2） |
| 拱猪场次 | 累计分达 ±1000 结束（开桌可选）；暗亮是否允许开桌可选 |
| 掼蛋抗贡 | 按常用口径：合计 2 张大王即抗贡 |

完整规则见 [plan/07-规则细则.md](plan/07-规则细则.md)。

## 文档入口

| 想了解 | 看这里 |
| --- | --- |
| 产品定位、范围、决策、里程碑 | [plan/00-总体规划.md](plan/00-总体规划.md) |
| 规划文档索引、术语表、维护规则 | [plan/README.md](plan/README.md) |
| 三个玩法的逐条规则 | [plan/07-规则细则.md](plan/07-规则细则.md) |
| 视觉、牌面资源与牌桌交互规范 | [plan/05. UI设计规范.md](plan/05.%20UI设计规范.md) |

## 双端入口与路径

| 端 | 本地开发 | 构建命令 | 线上入口 | 产物入口 |
| --- | --- | --- | --- | --- |
| 桌面 | `npm run dev`（`code/frontend/`） | `npm run build` | `/pokerapp/` | `dist/index.html` |
| 手机 | `npm run dev:mobile`（`code/frontend/`） | `npm run build:mobile` | `/pokermobile/` | `dist-mobile/mobile.html` |

两端共用同一套 REST/WS、Pinia store 与牌面/音效资源；两份产物互不包含对方的 HTML。手机端只有 `/login`、`/groups`、`/`（大厅）、`/room/:code`、`/history` 五条路由，规则模板 / 皮肤 / 成员管理统一给「请用电脑打开」；牌桌只在横屏工作（`667×375`），竖屏出横屏引导。发版脚本 `code/deploy/{build,release,rollback}.sh` 同时处理两端，详见 [docs/部署.md](docs/部署.md)。

## 本地启动

后端（所有命令都在 `code/backend/src` 下执行）：

```bash
python -m venv ../.venv                     # 仓库内已有 code/backend/.venv 可跳过
../.venv/Scripts/python.exe -m pip install -r requirements.txt   # Linux/macOS 用 ../.venv/bin/python
cp .env.example .env                        # 按需改；真实口令不进 git
../.venv/Scripts/python.exe -m uvicorn main.app:app --port 8010
```

- 探活：`curl http://127.0.0.1:8010/api/health` → `{"ok":true,"version":"0.3.0",...}`
- 未知接口：`curl http://127.0.0.1:8010/api/nope` → `{"code":"NOT_FOUND","detail":"接口不存在"}`（JSON，不是 HTML）
- 测试：`../.venv/Scripts/python.exe -m pytest -q`
- 日志只写 `code/backend/log/poker.log`，运行期产物不进 git。

## 表结构与种子

表定义唯一来源是 `database/*.txt`，改表只走这条链路（01 §7.1）：

```bash
# 1) 逐表生成数据层代码（Windows；Linux 用 python 逐个跑 mysqlCodeGenerator.py）
powershell -File tools/genTableCode.ps1
# 2) 合并到 common/mysqlCommon.py 的生成区（手写区不动）
../.venv/Scripts/python.exe tools/mergeMysqlCommon.py
# 3) 建表 + 索引 + 结构版本 v0001（连不上库会直接中止）
../.venv/Scripts/python.exe tools/initTables.py --env local
# 4) 灌种子：3 个玩法族、3 套预置模板、内置皮肤 cc0-classic 与 56 条牌面资源
../.venv/Scripts/python.exe tools/initTables.py --env local --seed
```

- 连接参数走 `POKER_DB_HOST` / `POKER_DB_PORT` / `POKER_DB_NAME` / `POKER_DB_USER` / `POKER_DB_PASSWORD`（见 `.env.example`），口令只进 `.env`。
- 库不可用时 `MYSQL_SKIP_CONNECT=1` 可让整条链路安全导入（相关用例自动 skip）。
- `initTables.py` 只 `CREATE TABLE IF NOT EXISTS` + `CREATE INDEX`，无 `DROP`，重复执行不报错、不丢数据。

## 技术栈

Python 3.11 + FastAPI（单进程，房态在内存）· MySQL 8 · WebSocket · Vue 3 + TypeScript + Vite + Tailwind Pinia · systemd + Nginx。

账号沿用 contentHub（手机号登录 + 本地 JWT），组织单位是**好友群**，不是公司也不是家庭。

## 变更记录

| 日期 | 变更 |
| --- | --- |
| 2026-12-14 | **I3A 手机端独立客户端**：新增 `code/frontend/mobile.html` → `src/mobile/`（五条打牌闭环路由、横屏三段式牌桌 + 独立动作槽、竖屏横屏引导、桌面专属功能提示），`vite.config.ts` 按 mode 切 `base`/`outDir`/入口，新增 `dev:mobile`、`build:mobile`；`ExposedZone` 增 `cardWidth`/`layout` 两个可选属性（桌面调用不变），`HandCards` 增 `cardWidth`。01/06/05/docs 的路径前缀与部署口径改为 `/pokerapp/` + `/pokermobile/` 双入口，`build.sh`/`release.sh`/`rollback.sh`/`backup.sh` 与 Nginx 模板同步支持第二份产物。协议、后端、表结构零改动。 |
| 2026-12-14 | **U0 UI 叠放批次文档**：用户 6 点 UI 要求落成 05 v0.4（手牌竖列叠放/取消横向滚动/超 5 张 ×N、摊牌只显示最后一轮、拱猪自家收获行横向叠放、整理牌按钮、移动端同口径）、04 v0.2（快照 `last_trick`，schema v5）、07 v0.4.2（掼蛋过牌口径明文化）、06 v0.2（§18A U 批次）、改正错误.md #12–#17、step-prompts U0–U6；本步零代码改动。 |
| 2026-12-14 | **V0 大厅邀请码与同时竞拍亮主文档**：用户确认后落成 07 v0.5.0（亮主四家同时竞拍、权重 1张级牌<小王<大王<同花色对级牌<2小王<2大王、同权重服务器收包时间早者胜、首局亮主胜者坐庄、无人亮主翻底、限时未提交按不亮主）、04 v0.3（新增 `event.bid_submitted`、快照 `bid`、BID 无 turn）、05 v0.5（无群大厅邀请码入口 / 同时竞拍 UI / 整理牌改为顺子成竖列、拖拉机不竖排）、06 v0.3（§18B V0–V4）、改正错误 #19–#20、step-prompts V0–V4。本步零代码改动；改正错误 #18 音效弹层层级已直接修复。 |
| 2026-12-15 | **U/V 批次合并**：原 V1–V4 并入 U6–U9（V1→U6 邀请码入口、V2→U7 亮主同时竞拍后端、V3→U8 竞拍前端、V4 与原 U6 合并为 U9 统一验收）；V0 文档立项保留历史。同步 step-prompts、06、04、05、改正错误与 README 的步骤引用；代码与已完成 commit 历史未动。 |
| 2026-12-15 | **U9 统一验收与 v0.3.0**：三族整局、桌面 1440/1280/1024/768、手机 667×375/375×667、无群大厅邀请码/客队路径、`last_trick`/`bid` 重连补齐、`ResultModal`/`ReplayBoard` 回归逐条通过；`pytest` 536 passed / 5 skipped、`npm test` 127、双端构建通过；版本号统一 0.3.0，详见 [plan/v0.3.0-U批次.md](plan/v0.3.0-U批次.md)。 |
| 2026-12-20 | **W0 整理牌组合候选循环文档**：用户提出整理牌按一次出一种方式（3–9 顺子窗口 34567→45678→56789）；拍板保留排序按钮、整理牌改为组合候选循环，覆盖掼蛋多种牌型、升级拖拉机/对子、拱猪对子；炸弹/拖拉机只保留最大组并可拆选；逢人配不补位；候选列表不是出牌白名单，任意合规选择经 `open` 由服务端判定。落成 05 v0.9（§4.5.4/§4.9/§9.16/§6）、改正错误 #21、06 v0.5 §18C（W0–W2）、step-prompts v0.7（W0–W2）与 plan/README；本步零代码改动，W1/W2 待实施。 |
| 2026-12-20 | **W1 整理牌组合候选循环前端**：新增 `handCombos.ts`/`useHandOrganize.ts`；`HandCards` 支持固定张数组合列整组选中+同构变体循环、炸弹/拖拉机最大组拆选（拖拉机按对子组），`RoomView`/`MobileRoomView` 按钮显示当前候选、点排序按钮退出整理、无候选禁用；排序档持久化不变、整理态不持久化；未改后端/协议/schema。`npm test` 181 passed（23 文件）、双端构建通过、后端 `pytest -q` 551 passed / 7 skipped；桌面四视口与手机 667×375 浏览器走局/视口验收留 W2。 |
| 2026-12-20 | **W2 整理牌组合候选循环统一验收**：三族桌面 1440/1280/1024/768 + 手机 667×375 浏览器走查通过；3-9 顺子窗口、9 种掼蛋候选类型、固定同构变体、炸弹 6→5/5→4、升级拖拉机按对子拆、拱猪对子、逢人配不进组合列、排序退出、刷新关闭、无候选禁用、整理不发 WS、`open` 合规接受/非法拒绝；`npm test` 182 passed（23 文件）、双端构建通过、后端 `pytest -q` 551 passed / 7 skipped；验收记录 [plan/W批次-整理牌组合循环-验收记录.md](plan/W批次-整理牌组合循环-验收记录.md)；未改后端/协议/schema，已随 v0.3.7 发版。 |
| 2026-12-20 | **v0.3.7 W 批次整理牌组合候选循环发版**：提交 `bfde757`，版本号两处升 `0.3.7`，后端/协议/schema 零改动。已过闸门（12:20 预检与复检均退出码 0）并完成发版，health version=0.3.7、桌面/手机入口与手机裸路径 200、WSS 101、健康检查 PASS；线上掼蛋 4 机器人 20 局整场走通（`finished=true`、`pass_ace`、正常结算）。详见 [plan/v0.3.7-发布记录.md](plan/v0.3.7-发布记录.md)。 |
| 2026-12-20 | **试玩反馈：贡牌/还贡仅贡牌阶段显示 + 本局打几大号徽标**：掼蛋贡牌/还贡专属行与「贡」「还」角标、族信息胶囊「贡牌」只在贡牌阶段显示，阶段结束后收起；桌面「本局打」改为大号金色主徽标，手机顶栏新增「打 N」徽标（升级(双扣)/掼蛋，拱猪不显示）。仅前端展示层，后端/协议/schema 零改动；`npm test` 188 passed（24 文件）、双端构建通过，本地 Playwright 桌面/手机验证。详见 [plan/改正错误.md](plan/改正错误.md) 与 [plan/05. UI设计规范.md](plan/05.%20UI设计规范.md)。 |
| 2026-12-20 | **试玩反馈（续）：手牌「点数」排序按本族牌点大小**：掼蛋按 王 > 级牌 > A..2（打 4 时级牌 4 排 A 前、2 排最右），升级(双扣)按主/副与级牌序（2 最小），拱猪 2 也按小牌；点数/花色档档内统一走牌力，主牌档保留主牌归拢。仅前端展示层，后端/协议/schema 零改动；`npm test` 198 passed（24 文件）、双端构建通过，本地 Playwright 桌面 1440 校验掼蛋打 4 与升级打 7 主 ♠ 的手牌顺序。详见 [plan/改正错误.md](plan/改正错误.md) 与 [plan/05. UI设计规范.md](plan/05.%20UI设计规范.md)。 |
| 2026-12-20 | **试玩反馈（续 2）：掼蛋取消三带一**：后端移除 `triple_with_one` 牌型（12→11 种），3+1 不构成牌型、不进合法候选；前端整理牌不再生成三带一候选；三带二/四带二/炸弹等不变。07 规则、03 capability、04 协议示例、05 UI 规范与手册同步；后端 `pytest` 551 passed / 7 skipped、前端 `npm test` 198 passed、双端构建通过，本地 Playwright 验证 777+3 被拒。详见 [plan/改正错误.md](plan/改正错误.md)。 |
| 2026-12-20 | **v0.3.8 试玩修订批次发版**：提交 `2398bcb`，版本号两处升 `0.3.8`；本局打几大号徽标、贡牌/还贡仅贡牌阶段显示、手牌点数排序按本族牌点大小、掼蛋取消三带一（牌型 12→11）。预检遇 1 个进行中对局，按闸门等待结束后放行（未绕过/未强制收桌）；health version=0.3.8、桌面/手机入口与手机裸路径 200、WSS 101、健康检查 PASS。详见 [plan/v0.3.8-发布记录.md](plan/v0.3.8-发布记录.md)。 |
