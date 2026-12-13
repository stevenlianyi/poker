"""S13 牌面资源清单断言（05 §5.1–§5.4、§9）。

只读文件，不连数据库、不起服务：
  1) 56 个 `card_key` 与 05 §5.1 一字不差，目录里没有多余或缺失的 SVG；
  2) 画布：52 张点数牌 `167.0869141×242.6669922`，2 王 + 2 牌背 `1500×2100`；
  3) 许可与来源：`LICENSE.txt` / `README.md` 存在且可追溯到 §5.4 的两个上游；
  4) 资源自身不画轮廓（§5.4）：不存在 `stroke-width:0.5`，点数牌白底为 `stroke:none`。

逐字节对比上游需要本地素材副本（`poker-assets/`），不在仓库内；
这两条由 `README.md` 的来源记录与「只有描边一行不同」的说明锁定，测试断言该记录仍在。
"""

from __future__ import annotations

from pathlib import Path

CARD_DIR = (
    Path(__file__).resolve().parents[3] / "frontend" / "public" / "cards" / "cc0-classic"
)

SUIT_LIST = ("S", "H", "C", "D")
RANK_LIST = ("2", "3", "4", "5", "6", "7", "8", "9", "10", "J", "Q", "K", "A")
NUMERIC_KEYS = [f"{suit}{rank}" for suit in SUIT_LIST for rank in RANK_LIST]
SPECIAL_KEYS = ["JOKER_SMALL", "JOKER_BIG", "BACK_BLUE", "BACK_RED"]
CARD_KEYS = NUMERIC_KEYS + SPECIAL_KEYS

NUMERIC_VIEWBOX = 'viewBox="0 0 167.0869141 242.6669922"'
SPECIAL_VIEWBOX = 'viewBox="0 0 1500 2100"'

UPSTREAM_VECTOR_CARDS = "https://code.google.com/archive/p/vector-playing-cards/"
UPSTREAM_CC0_DECK = "https://github.com/AustinGabriel/Public-Domain-and-CC0-Playing-Cards"
CC0_DECK_COMMIT = "3765067c32fcef42a30e87022332db729658e7cd"


def test_card_keys_are_the_fifty_six_of_spec():
    """05 §5.1：四花色各 13 + 2 王 + 2 牌背，顺序固定。"""
    assert len(NUMERIC_KEYS) == 52
    assert len(CARD_KEYS) == 56
    assert len(set(CARD_KEYS)) == 56
    # 花色内点数顺序：2…10、J、Q、K、A（A 在 K 之后，不是字典序）
    assert NUMERIC_KEYS[:13] == [f"S{rank}" for rank in RANK_LIST]
    assert NUMERIC_KEYS[12] == "SA"
    assert SPECIAL_KEYS == ["JOKER_SMALL", "JOKER_BIG", "BACK_BLUE", "BACK_RED"]


def test_every_card_key_has_one_svg_file():
    """56 个键全部有文件，且目录里没有第 57 个 SVG。"""
    assert CARD_DIR.is_dir(), f"牌组目录不存在：{CARD_DIR}"

    files = {path.stem: path for path in CARD_DIR.glob("*.svg")}
    assert set(files) == set(CARD_KEYS), (
        f"缺失：{sorted(set(CARD_KEYS) - set(files))}；"
        f"多余：{sorted(set(files) - set(CARD_KEYS))}"
    )
    for key, path in files.items():
        assert path.name == f"{key}.svg"
        assert path.stat().st_size > 0, f"{path.name} 是空文件"


def test_numeric_cards_use_the_spec_viewbox():
    """52 张点数牌：`viewBox="0 0 167.0869141 242.6669922"`（05 §5.2）。"""
    for key in NUMERIC_KEYS:
        text = (CARD_DIR / f"{key}.svg").read_text(encoding="utf-8", errors="ignore")
        assert NUMERIC_VIEWBOX in text, f"{key}.svg 画布不是 167.0869141×242.6669922"
        assert 'viewBox="0 0 1500 2100"' not in text, f"{key}.svg 混入了 1500×2100 画布"


def test_jokers_and_backs_use_the_spec_viewbox():
    """2 张王 + 2 张牌背：`viewBox="0 0 1500 2100"`（5:7，05 §5.2）。"""
    for key in SPECIAL_KEYS:
        text = (CARD_DIR / f"{key}.svg").read_text(encoding="utf-8", errors="ignore")
        assert SPECIAL_VIEWBOX in text, f"{key}.svg 画布不是 1500×2100"
        assert "viewBox=\"0 0 167.0869141 242.6669922\"" not in text


def test_assets_do_not_draw_their_own_outline():
    """05 §5.4：资源自身不画轮廓，边界只靠 CSS `shadow-card`。

    S9 删掉了点数牌白底路径的 `0.5pt` 黑色描边；若再次出现，混排会露出黑线。
    """
    for key in CARD_KEYS:
        text = (CARD_DIR / f"{key}.svg").read_text(encoding="utf-8", errors="ignore")
        assert "stroke-width:0.5" not in text, f"{key}.svg 又画回了 0.5pt 描边"
    for key in NUMERIC_KEYS:
        text = (CARD_DIR / f"{key}.svg").read_text(encoding="utf-8", errors="ignore")
        assert "fill:#FFFFFF;stroke:none" in text, f"{key}.svg 白底没有去掉描边"


def test_license_and_source_readme_are_kept():
    """05 §5.4 / §9.9：牌组目录保留 `LICENSE.txt` 与来源 `README.md`。"""
    licensePath = CARD_DIR / "LICENSE.txt"
    readmePath = CARD_DIR / "README.md"
    assert licensePath.is_file() and licensePath.stat().st_size > 1024
    assert readmePath.is_file() and readmePath.stat().st_size > 512

    licenseText = licensePath.read_text(encoding="utf-8", errors="ignore")
    assert "CC0 1.0 Universal" in licenseText
    assert "Creative Commons" in licenseText

    readmeText = readmePath.read_text(encoding="utf-8", errors="ignore")
    assert UPSTREAM_VECTOR_CARDS in readmeText
    assert UPSTREAM_CC0_DECK in readmeText
    assert CC0_DECK_COMMIT in readmeText
    assert "56" in readmeText
    # 改名对照：王与牌背的取用文件必须仍在 README 里，替换牌组时对照得上
    assert "black joker 1.svg" in readmeText
    assert "red joker 1.svg" in readmeText
    assert "card back blue.svg" in readmeText
    assert "card back red.svg" in readmeText
