# 好友扑克 · 合成音效许可与参数

本目录 25 个 MP3 均由 `code/frontend/scripts/gen_sfx.py` 使用 Python 标准库
`wave` 按固定 seed 合成 PCM、经 ffmpeg 转码生成；不含任何第三方素材、
动物录音或报牌人声。

## 许可

**CC0 1.0 Universal（Public Domain Dedication）**。作者放弃与本目录素材相关的
全部著作权与邻接权，允许任何人复制、修改、分发、商业使用，无需署名。
许可全文：https://creativecommons.org/publicdomain/zero/1.0/

## 转码参数

`-ac 1 -ar 44100 -b:a 112k`，`-map_metadata -1`，bitexact；单文件 ≤40KB、总计 ≤500KB。
确定性 seed 保证同参数重复生成字节一致；换素材须改名或加 `?v=`（08 §7）。

## 逐文件合成参数

| 文件 | 说明 | 合成参数（频率→频率 · 波形 · 时长） | 噪声 | 包络 | 总时长 | seed |
| --- | --- | --- | --- | --- | --- | --- |
| `deal.mp3` | 发牌轻响 | 820→380Hz · triangle · 0.090s | 0.12 | attack 6ms + exp^1.5 | 0.090s | 101 |
| `turn.mp3` | 轮到提示 | 880→1180Hz · sine · 0.100s | 0.02 | attack 6ms + exp^1.5 | 0.100s | 102 |
| `play.mp3` | 出牌短击 | 620→480Hz · triangle · 0.080s | 0.10 | attack 6ms + exp^1.5 | 0.080s | 103 |
| `sweep.mp3` | 甩牌扫过 | 380→900Hz · sine · 0.180s | 0.45 | attack 6ms + exp^1.5 | 0.180s | 104 |
| `combo.mp3` | 连击双音 | 660→660Hz · square · 0.070s；990→990Hz · square · 0.090s | 0.04 | attack 6ms + exp^1.5 | 0.160s | 105 |
| `bomb.mp3` | 炸弹冲击 | 180→90Hz · saw · 0.220s | 0.35 | attack 6ms + exp^1.5 | 0.220s | 106 |
| `big_bomb.mp3` | 王炸强击 | 120→60Hz · saw · 0.300s；240→120Hz · square · 0.160s | 0.50 | attack 6ms + exp^1.5 | 0.460s | 107 |
| `wild.mp3` | 逢人配 | 740→1480Hz · sine · 0.160s | 0.06 | attack 6ms + exp^1.5 | 0.160s | 108 |
| `pass.mp3` | 过牌 | 300→220Hz · sine · 0.070s | 0.05 | attack 6ms + exp^1.5 | 0.070s | 109 |
| `trick.mp3` | 一轮收口 | 520→780Hz · triangle · 0.120s | 0.08 | attack 6ms + exp^1.5 | 0.120s | 110 |
| `score_gain.mp3` | 得分上行 | 600→900Hz · sine · 0.140s；1200→1200Hz · sine · 0.060s | 0.03 | attack 6ms + exp^1.5 | 0.200s | 111 |
| `score_loss.mp3` | 失分下行 | 600→300Hz · triangle · 0.160s | 0.06 | attack 6ms + exp^1.5 | 0.160s | 112 |
| `settled.mp3` | 局结算 | 523→523Hz · sine · 0.100s；659→659Hz · sine · 0.100s；784→784Hz · sine · 0.140s | 0.02 | attack 6ms + exp^1.5 | 0.340s | 113 |
| `match_over.mp3` | 整场结束 | 440→440Hz · square · 0.120s；554→554Hz · square · 0.120s；659→659Hz · square · 0.180s | 0.03 | attack 6ms + exp^1.5 | 0.420s | 114 |
| `auto.mp3` | 限时代打 | 420→520Hz · triangle · 0.120s | 0.10 | attack 6ms + exp^1.5 | 0.120s | 115 |
| `chat.mp3` | 聊天提示 | 1046→1046Hz · sine · 0.060s；1318→1318Hz · sine · 0.080s | 0.02 | attack 6ms + exp^1.5 | 0.140s | 116 |
| `bid.mp3` | 亮主窗口 | 700→900Hz · triangle · 0.120s | 0.05 | attack 6ms + exp^1.5 | 0.120s | 117 |
| `trump.mp3` | 定主 | 560→840Hz · square · 0.160s | 0.06 | attack 6ms + exp^1.5 | 0.160s | 118 |
| `counter.mp3` | 反主 | 900→450Hz · saw · 0.180s | 0.18 | attack 6ms + exp^1.5 | 0.180s | 119 |
| `bottom.mp3` | 抠底揭晓 | 300→600Hz · triangle · 0.200s | 0.22 | attack 6ms + exp^1.5 | 0.200s | 120 |
| `reveal_bright.mp3` | 拱猪明亮 | 880→1100Hz · sine · 0.120s | 0.04 | attack 6ms + exp^1.5 | 0.120s | 121 |
| `reveal_dim.mp3` | 拱猪暗亮 | 520→440Hz · sine · 0.120s | 0.08 | attack 6ms + exp^1.5 | 0.120s | 122 |
| `tribute.mp3` | 进贡还贡 | 480→360Hz · triangle · 0.140s | 0.08 | attack 6ms + exp^1.5 | 0.140s | 123 |
| `anti_tribute.mp3` | 抗贡 | 640→960Hz · square · 0.180s | 0.12 | attack 6ms + exp^1.5 | 0.180s | 124 |
| `ace.mp3` | 过 A | 660→880Hz · square · 0.120s；880→1174Hz · square · 0.120s；1174→1174Hz · square · 0.180s | 0.03 | attack 6ms + exp^1.5 | 0.420s | 125 |
