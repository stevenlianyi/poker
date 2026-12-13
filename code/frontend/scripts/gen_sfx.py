#!/usr/bin/env python3
"""生成好友扑克的 CC0 合成音效（plan/08 §6）。

标准库 `wave` 按确定性 seed 合成 PCM，再经 ffmpeg 转 MP3（单声道 44.1kHz、112kbps）。
文件名与 08 §3 的 25 个音效键一一对应；逐键参数登记在 public/audio/sfx/LICENSE.md。

用法：
    python code/frontend/scripts/gen_sfx.py            # 生成并校验
    python code/frontend/scripts/gen_sfx.py --check    # 只校验（含重复生成一致性）
"""

from __future__ import annotations

import argparse
import hashlib
import math
import random
import shutil
import subprocess
import sys
import tempfile
import wave
from pathlib import Path
from typing import Dict, List, Tuple

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "public" / "audio" / "sfx"
SAMPLE_RATE = 44100
BITRATE = "112k"
MAX_FILE_BYTES = 40 * 1024
MAX_TOTAL_BYTES = 500 * 1024
MAX_DURATION_S = 1.0
ATTACK_S = 0.006
DECAY_POWER = 1.5

# [起始Hz, 终止Hz, 时长秒, 波形]；wave ∈ sine/triangle/square/saw
Segment = Tuple[float, float, float, str]


class Sfx:
    def __init__(self, desc: str, segments: List[Segment], noise: float, seed: int) -> None:
        self.desc = desc
        self.segments = segments
        self.noise = noise
        self.seed = seed

    @property
    def duration(self) -> float:
        return round(sum(seg[2] for seg in self.segments), 3)


# 08 §3 的 25 个键；参数为自制风格化反馈音，无任何外部素材
SPEC: Dict[str, Sfx] = {
    "deal": Sfx("发牌轻响", [(820, 380, 0.09, "triangle")], 0.12, 101),
    "turn": Sfx("轮到提示", [(880, 1180, 0.10, "sine")], 0.02, 102),
    "play": Sfx("出牌短击", [(620, 480, 0.08, "triangle")], 0.10, 103),
    "sweep": Sfx("甩牌扫过", [(380, 900, 0.18, "sine")], 0.45, 104),
    "combo": Sfx("连击双音", [(660, 660, 0.07, "square"), (990, 990, 0.09, "square")], 0.04, 105),
    "bomb": Sfx("炸弹冲击", [(180, 90, 0.22, "saw")], 0.35, 106),
    "big_bomb": Sfx("王炸强击", [(120, 60, 0.30, "saw"), (240, 120, 0.16, "square")], 0.50, 107),
    "wild": Sfx("逢人配", [(740, 1480, 0.16, "sine")], 0.06, 108),
    "pass": Sfx("过牌", [(300, 220, 0.07, "sine")], 0.05, 109),
    "trick": Sfx("一轮收口", [(520, 780, 0.12, "triangle")], 0.08, 110),
    "score_gain": Sfx("得分上行", [(600, 900, 0.14, "sine"), (1200, 1200, 0.06, "sine")], 0.03, 111),
    "score_loss": Sfx("失分下行", [(600, 300, 0.16, "triangle")], 0.06, 112),
    "settled": Sfx("局结算", [(523, 523, 0.10, "sine"), (659, 659, 0.10, "sine"), (784, 784, 0.14, "sine")], 0.02, 113),
    "match_over": Sfx("整场结束", [(440, 440, 0.12, "square"), (554, 554, 0.12, "square"), (659, 659, 0.18, "square")], 0.03, 114),
    "auto": Sfx("限时代打", [(420, 520, 0.12, "triangle")], 0.10, 115),
    "chat": Sfx("聊天提示", [(1046, 1046, 0.06, "sine"), (1318, 1318, 0.08, "sine")], 0.02, 116),
    "bid": Sfx("亮主窗口", [(700, 900, 0.12, "triangle")], 0.05, 117),
    "trump": Sfx("定主", [(560, 840, 0.16, "square")], 0.06, 118),
    "counter": Sfx("反主", [(900, 450, 0.18, "saw")], 0.18, 119),
    "bottom": Sfx("抠底揭晓", [(300, 600, 0.20, "triangle")], 0.22, 120),
    "reveal_bright": Sfx("拱猪明亮", [(880, 1100, 0.12, "sine")], 0.04, 121),
    "reveal_dim": Sfx("拱猪暗亮", [(520, 440, 0.12, "sine")], 0.08, 122),
    "tribute": Sfx("进贡还贡", [(480, 360, 0.14, "triangle")], 0.08, 123),
    "anti_tribute": Sfx("抗贡", [(640, 960, 0.18, "square")], 0.12, 124),
    "ace": Sfx("过 A", [(660, 880, 0.12, "square"), (880, 1174, 0.12, "square"), (1174, 1174, 0.18, "square")], 0.03, 125),
}

KEYS = list(SPEC)


def wave_value(phase: float, shape: str) -> float:
    s = math.sin(phase)
    if shape == "sine":
        return s
    if shape == "triangle":
        return (2 / math.pi) * math.asin(s)
    if shape == "square":
        return 1.0 if s >= 0 else -1.0
    if shape == "saw":
        return 2 * ((phase / (2 * math.pi)) % 1.0) - 1.0
    raise ValueError(f"未知波形: {shape}")


def pcm_of(spec: Sfx) -> bytes:
    """按 seed 合成 16-bit 单声道 PCM；同参数恒同字节。"""
    rng = random.Random(spec.seed)
    total = spec.duration
    frames: List[int] = []
    offset = 0.0
    for start_hz, end_hz, duration, shape in spec.segments:
        count = int(round(duration * SAMPLE_RATE))
        for i in range(count):
            t = offset + i / SAMPLE_RATE
            ratio = i / max(1, count - 1)
            freq = start_hz + (end_hz - start_hz) * ratio
            value = wave_value(2 * math.pi * freq * t, shape)
            if spec.noise:
                value = value * (1 - spec.noise) + rng.uniform(-1.0, 1.0) * spec.noise
            attack = min(1.0, t / ATTACK_S)
            decay = max(0.0, 1.0 - t / total) ** DECAY_POWER
            envelope = attack * decay
            sample = max(-1.0, min(1.0, value * envelope * 0.82))
            frames.append(int(round(sample * 32767)))
        offset += duration

    return b"".join(frame.to_bytes(2, "little", signed=True) for frame in frames)


def write_wav(path: Path, pcm: bytes) -> None:
    with wave.open(str(path), "wb") as handle:
        handle.setnchannels(1)
        handle.setsampwidth(2)
        handle.setframerate(SAMPLE_RATE)
        handle.writeframes(pcm)


def ffmpeg_bin(name: str) -> str:
    found = shutil.which(name)
    if not found:
        raise RuntimeError(f"找不到 {name}，请安装 ffmpeg")
    return found


def encode(wav: Path, mp3: Path) -> None:
    subprocess.run(
        [
            ffmpeg_bin("ffmpeg"), "-y", "-v", "error",
            "-i", str(wav),
            "-ac", "1", "-ar", str(SAMPLE_RATE), "-b:a", BITRATE,
            "-map_metadata", "-1", "-fflags", "+bitexact", "-flags:a", "+bitexact",
            str(mp3),
        ],
        check=True,
    )


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def is_mp3(path: Path) -> bool:
    head = path.read_bytes()[:4]
    return head[:3] == b"ID3" or (len(head) >= 2 and head[0] == 0xFF and (head[1] & 0xE0) == 0xE0)


def duration_of(path: Path) -> float:
    probe = shutil.which("ffprobe")
    if probe:
        try:
            result = subprocess.run(
                [probe, "-v", "error", "-show_entries", "format=duration",
                 "-of", "default=noprint_wrappers=1:nokey=1", str(path)],
                check=True, capture_output=True, text=True,
            )
            return float(result.stdout.strip())
        except (subprocess.CalledProcessError, ValueError):
            pass
    # 兜底：按 CBR 比特率估算
    return path.stat().st_size * 8 / (112 * 1000)


def license_rows() -> List[str]:
    rows = [
        "| 文件 | 说明 | 合成参数（频率→频率 · 波形 · 时长） | 噪声 | 包络 | 总时长 | seed |",
        "| --- | --- | --- | --- | --- | --- | --- |",
    ]
    for key in KEYS:
        spec = SPEC[key]
        segments = "；".join(f"{a:.0f}→{b:.0f}Hz · {shape} · {dur:.3f}s" for a, b, dur, shape in spec.segments)
        rows.append(
            f"| `{key}.mp3` | {spec.desc} | {segments} | {spec.noise:.2f} | "
            f"attack {int(ATTACK_S * 1000)}ms + exp^{DECAY_POWER} | {spec.duration:.3f}s | {spec.seed} |"
        )
    return rows


def write_license(directory: Path) -> None:
    rows = license_rows()
    text = "\n".join(
        [
            "# 好友扑克 · 合成音效许可与参数",
            "",
            "本目录 25 个 MP3 均由 `code/frontend/scripts/gen_sfx.py` 使用 Python 标准库",
            "`wave` 按固定 seed 合成 PCM、经 ffmpeg 转码生成；不含任何第三方素材、",
            "动物录音或报牌人声。",
            "",
            "## 许可",
            "",
            "**CC0 1.0 Universal（Public Domain Dedication）**。作者放弃与本目录素材相关的",
            "全部著作权与邻接权，允许任何人复制、修改、分发、商业使用，无需署名。",
            "许可全文：https://creativecommons.org/publicdomain/zero/1.0/",
            "",
            "## 转码参数",
            "",
            "`-ac 1 -ar 44100 -b:a 112k`，`-map_metadata -1`，bitexact；单文件 ≤40KB、总计 ≤500KB。",
            "确定性 seed 保证同参数重复生成字节一致；换素材须改名或加 `?v=`（08 §7）。",
            "",
            "## 逐文件合成参数",
            "",
            *rows,
            "",
        ]
    )
    (directory / "LICENSE.md").write_text(text, encoding="utf-8")


def generate(directory: Path) -> None:
    directory.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="poker_sfx_") as tmp:
        tmpdir = Path(tmp)
        for key in KEYS:
            pcm = pcm_of(SPEC[key])
            wav = tmpdir / f"{key}.wav"
            write_wav(wav, pcm)
            encode(wav, directory / f"{key}.mp3")
    write_license(directory)


def check(directory: Path) -> int:
    problems: List[str] = []
    if not directory.is_dir():
        print(f"[FAIL] 目录不存在: {directory}")
        return 1

    files = sorted(path for path in directory.glob("*.mp3"))
    names = sorted(path.name for path in files)
    expected = sorted(f"{key}.mp3" for key in KEYS)
    if names != expected:
        missing = sorted(set(expected) - set(names))
        extra = sorted(set(names) - set(expected))
        problems.append(f"音效键不匹配：缺 {missing}，多 {extra}")

    total = 0
    for path in files:
        size = path.stat().st_size
        total += size
        if not is_mp3(path):
            problems.append(f"{path.name}: 非 MP3 文件头")
        if size > MAX_FILE_BYTES:
            problems.append(f"{path.name}: {size}B 超过 {MAX_FILE_BYTES}B")
        seconds = duration_of(path)
        if seconds > MAX_DURATION_S:
            problems.append(f"{path.name}: {seconds:.3f}s 超过 {MAX_DURATION_S}s")
    if total > MAX_TOTAL_BYTES:
        problems.append(f"总计 {total}B 超过 {MAX_TOTAL_BYTES}B")

    license_path = directory / "LICENSE.md"
    if not license_path.is_file():
        problems.append("缺少 LICENSE.md")
    else:
        text = license_path.read_text(encoding="utf-8")
        if "CC0 1.0" not in text:
            problems.append("LICENSE.md 未声明 CC0 1.0")
        for row in license_rows():
            if row.startswith("| ---") or row.startswith("| 文件"):
                continue
            if row not in text:
                problems.append(f"LICENSE.md 缺少参数行: {row[:48]}...")

    # 重复生成一致性：同参数重新生成到临时目录，逐文件比对 SHA-256
    with tempfile.TemporaryDirectory(prefix="poker_sfx_check_") as tmp:
        regenerated = Path(tmp)
        generate(regenerated)
        for key in KEYS:
            target = directory / f"{key}.mp3"
            if not target.is_file():
                continue
            if sha256(target) != sha256(regenerated / f"{key}.mp3"):
                problems.append(f"{key}.mp3: 重复生成字节不一致")

    count = len(files)
    print(f"音效键 {count}/{len(KEYS)}；总计 {total}B / 上限 {MAX_TOTAL_BYTES}B；LICENSE 与重复生成校验完成")
    for item in problems:
        print(f"[FAIL] {item}")
    if problems:
        return 1
    print("[OK] gen_sfx --check 通过")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="只校验资源，不覆盖已有文件")
    args = parser.parse_args()

    try:
        ffmpeg_bin("ffmpeg")
    except RuntimeError as exc:
        print(f"[FAIL] {exc}")
        return 1

    if args.check:
        return check(OUT)

    generate(OUT)
    return check(OUT)


if __name__ == "__main__":
    sys.exit(main())
