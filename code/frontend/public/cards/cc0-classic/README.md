# cc0-classic · 内置牌面

好友扑克的内置牌组，SVG 矢量，共 **56 个资源键**：52 张点数牌（2–A）+ 2 张王 + 2 张牌背。

## 来源与许可

- 上游：<https://github.com/AustinGabriel/Public-Domain-and-CC0-Playing-Cards>
- 取自分支 `main`，提交 `3765067c32fcef42a30e87022332db729658e7cd`，下载日期 2026-12-11。
- 许可：**CC0 1.0 Universal**（公共领域贡献）。完整法律文本见同目录 [LICENSE.txt](LICENSE.txt)。署名不是必须，但保留本文件便于溯源。
- 未改动图形内容，只把上游英文文件名重命名为本项目的 `card_key`（下表），文件本体逐字节保持原样。

## 文件命名

| 本项目键 | 上游文件 |
| --- | --- |
| `S2` … `S10`、`SJ`、`SQ`、`SK`、`SA` | `svg cards/card fronts/spades/{2…10, jack, queen, king, ace} of spades.svg` |
| `H…`、`C…`、`D…` | 同上，`hearts` / `clubs` / `diamonds` 三个目录 |
| `JOKER_SMALL` | `svg cards/card fronts/jokers/black joker.svg`（规则中的小王，rank 16） |
| `JOKER_BIG` | `svg cards/card fronts/jokers/red joker.svg`（规则中的大王，rank 17） |
| `BACK_BLUE` | `svg cards/card backs/card back blue.svg` |
| `BACK_RED` | `svg cards/card backs/card back red.svg` |

花色前缀：`S` 黑桃、`H` 红桃、`C` 梅花、`D` 方片。点数后缀沿用牌面字面值，`A` 为 Ace；对应规则模型里的 `rank` 见 [`plan/05. UI设计规范.md`](../../../../../plan/05.%20UI%E8%AE%BE%E8%AE%A1%E8%A7%84%E8%8C%83.md) §5.1。

## 技术参数

- 画布 `viewBox="0 0 1500 2100"`，宽高比 `5:7 ≈ 0.7143`（标准扑克比例）。
- 图形自带白色牌底与圆角；**不绘制阴影**，由 CSS 提供，避免与选中位移冲突。
- 浏览器直接访问示例：`/pokerapp/cards/cc0-classic/SA.svg`（部署前缀随 Nginx 挂载点变化）。
- 资源键与渲染状态的完整规格以 `plan/05. UI设计规范.md` 为唯一权威。
