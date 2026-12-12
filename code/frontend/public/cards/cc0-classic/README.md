# cc0-classic · 内置牌面

好友扑克的内置牌组，SVG 矢量，共 **56 个资源键**：52 张点数牌（2–A）+ 2 张王 + 2 张牌背。

## 来源与许可

点数牌（52 张，`S2` … `DA`）：

- 上游：<https://code.google.com/archive/p/vector-playing-cards/>（Byron Knoll，公共领域），经 <https://github.com/notpeter/vector-playing-cards> 分发；本地素材副本 `poker-assets/vector-cards/cards-svg/`，取用日期 2026-12-12。
- 许可：**公共领域**（上游声明「released into the public domain」，另可选 WTFPL）。署名不是必须。

王与牌背（`JOKER_SMALL`、`JOKER_BIG`、`BACK_BLUE`、`BACK_RED`）：

- 上游：<https://github.com/AustinGabriel/Public-Domain-and-CC0-Playing-Cards>，分支 `main`，提交 `3765067c32fcef42a30e87022332db729658e7cd`；本地素材副本 `poker-assets/cc0-deck/`。
- 许可：**CC0 1.0 Universal**，法律文本见同目录 [LICENSE.txt](LICENSE.txt)（覆盖这 4 个文件）。

图形改动：**只有 52 张点数牌删掉了白底路径的 `0.5pt` 黑色描边**（`fill:#FFFFFF;stroke-width:0.5` → `fill:#FFFFFF;stroke:none`），因为牌背与王都没有描边，混排时点数牌多出的那圈黑线会显得脏；52 张点数牌除这一行外与上游逐字节一致。2 张王与 2 张牌背**逐字节未改动**。

## 文件命名

| 本项目键 | 上游文件 |
| --- | --- |
| `S2` … `S10`、`SJ`、`SQ`、`SK`、`SA` | `vector-cards/cards-svg/2S.svg` … `10S.svg`、`JS.svg`、`QS.svg`、`KS.svg`、`AS.svg` |
| `H…`、`C…`、`D…` | 同上，花色后缀换成 `H` / `C` / `D` |
| `JOKER_SMALL` | `cc0-deck/svg cards/card fronts/bonuses/jokers/black joker 1.svg`（黑王，规则中的小王，rank 16） |
| `JOKER_BIG` | `cc0-deck/svg cards/card fronts/bonuses/jokers/red joker 1.svg`（红王，规则中的大王，rank 17） |
| `BACK_BLUE` | `cc0-deck/svg cards/card backs/card back blue.svg` |
| `BACK_RED` | `cc0-deck/svg cards/card backs/card back red.svg` |

上游点数牌是「点数在前、花色在后」（`10C.svg`），本项目是「花色在前、点数在后」（`C10.svg`）；批量改名时注意 `10` 不能拆成 `1` + `0`。

花色前缀：`S` 黑桃、`H` 红桃、`C` 梅花、`D` 方片。点数后缀沿用牌面字面值，`A` 为 Ace；对应规则模型里的 `rank` 见 [`plan/05. UI设计规范.md`](../../../../../plan/05.%20UI%E8%AE%BE%E8%AE%A1%E8%A7%84%E8%8C%83.md) §5.1。

## 技术参数

- 画布：52 张点数牌 `viewBox="0 0 167.0869141 242.6669922"`（约 `1:1.452`）；2 张王与 2 张牌背 `viewBox="0 0 1500 2100"`（`5:7 ≈ 0.7143`）。
- 渲染容器统一按 `5:7` + `object-fit: contain`：王与牌背正好铺满，点数牌左右各让出约 1% 空白（64px 宽时每侧约 1px），见 05 §5.2。
- 全部资源自带白色牌底与圆角，**均无描边**（点数牌的黑描边已删除，王与牌背本来就没有）；**不绘制阴影**，由 CSS `shadow-card` 提供，避免与选中位移冲突。
- 若日后要求 56 张同一画布，可把点数牌内容按 `1500×2100` 重新居中缩放（缩放比 2100/242.667，左右各留约 27 单位白边）；本期不做，保持画布原样。
- 浏览器直接访问示例：`/pokerapp/cards/cc0-classic/SA.svg`（部署前缀随 Nginx 挂载点变化）。
- 资源键与渲染状态的完整规格以 `plan/05. UI设计规范.md` 为唯一权威。
