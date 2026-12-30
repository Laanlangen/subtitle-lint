"""从「转写文本 + 时间点」生成合规字幕文件。

标注流程里最费时间的一步是：文本已经听写好了，时间点也记了，
但要手工拼 SRT、算帧对齐、拆行、压行宽。这里把这一步做成命令。
"""
from __future__ import annotations

import re
from typing import Iterable, List, Optional, Sequence, Tuple

from .parse import Cue, fmt_ms
from .rules import DEFAULT_LIMITS, display_width


def snap(ms: int, frame_ms: int = 40, mode: str = "nearest") -> int:
    """把毫秒对齐到帧边界。"""
    if not frame_ms:
        return int(ms)
    q, r = divmod(int(ms), frame_ms)
    if mode == "floor":
        return q * frame_ms
    if mode == "ceil":
        return (q + (1 if r else 0)) * frame_ms
    return (q + (1 if r * 2 >= frame_ms else 0)) * frame_ms


def wrap(text: str, max_width: int = 42, max_lines: int = 2) -> List[str]:
    """按显示宽度折行，优先在标点/空格处断，CJK 可任意位置断。"""
    text = re.sub(r"\s+", " ", (text or "").strip())
    if not text:
        return []
    if display_width(text) <= max_width:
        return [text]
    words = text.split(" ")
    # 拉丁语种：按词贪心装箱
    if len(words) > 1:
        lines, cur = [], ""
        for w in words:
            cand = (cur + " " + w).strip()
            if display_width(cand) <= max_width or not cur:
                cur = cand
            else:
                lines.append(cur)
                cur = w
        if cur:
            lines.append(cur)
        if len(lines) <= max_lines:
            return lines
    # CJK 或超行数：按字符贪心切
    lines, cur, w = [], "", 0
    for ch in text:
        cw = display_width(ch)
        if w + cw > max_width and cur:
            lines.append(cur)
            cur, w = "", 0
        cur += ch
        w += cw
    if cur:
        lines.append(cur)
    return lines


def build_cues(segments: Sequence[Tuple[str, int, int]],
               max_width: int = 42, max_lines: int = 2,
               frame_ms: int = 40, min_gap_ms: int = 40) -> List[Cue]:
    """segments: [(文本, 开始ms, 结束ms)] → 已折行、已对齐帧、已留最小间隔的 Cue 列表。"""
    out: List[Cue] = []
    prev_end: Optional[int] = None
    for text, start, end in segments:
        start = snap(start, frame_ms, "floor")
        end = snap(end, frame_ms, "ceil")
        if prev_end is not None and start < prev_end + min_gap_ms:
            start = prev_end + min_gap_ms
        if end <= start:
            end = start + max(frame_ms or 40, 40)
        lines = wrap(text, max_width, max_lines)
        out.append(Cue(index=len(out) + 1, label=str(len(out) + 1),
                       start_ms=start, end_ms=end, lines=lines))
        prev_end = end
    return out


def to_srt(cues: Sequence[Cue]) -> str:
    blocks = []
    for i, c in enumerate(cues, 1):
        blocks.append("%d\n%s --> %s\n%s" % (i, fmt_ms(c.start_ms), fmt_ms(c.end_ms), c.text))
    return "\n\n".join(blocks) + "\n"


def to_vtt(cues: Sequence[Cue]) -> str:
    def ts(ms: Optional[int]) -> str:
        return fmt_ms(ms).replace(",", ".")
    blocks = ["WEBVTT", ""]
    for i, c in enumerate(cues, 1):
        blocks.append("%d\n%s --> %s\n%s" % (i, ts(c.start_ms), ts(c.end_ms), c.text))
        blocks.append("")
    return "\n".join(blocks)


def parse_segments(text: str) -> List[Tuple[str, int, int]]:
    """读「转写文本 + 时间点」清单。

    支持两种写法：
      00:00:01,200 --> 00:00:03,400  文本
      1.2-3.4  文本        （秒）
    """
    from .parse import _parse_timecode  # 复用同一套时间码解析

    segs: List[Tuple[str, int, int]] = []
    for raw in (text or "").replace("\r\n", "\n").split("\n"):
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        if "-->" in line:
            head, _, rest = line.partition("-->")
            # 结束时间后面可能直接跟文本，用两个以上空格或制表符分隔
            parts = re.split(r"\s{2,}|\t", rest.strip(), maxsplit=1)
            end_part = parts[0].strip()
            body = parts[1].strip() if len(parts) > 1 else ""
            parsed = _parse_timecode(head.strip() + " --> " + end_part)
            if parsed and body:
                segs.append((body, parsed[0], parsed[1]))
            continue
        m = re.match(r"^(\d+(?:\.\d+)?)\s*-\s*(\d+(?:\.\d+)?)\s{2,}(.+)$", line)
        if m:
            segs.append((m.group(3).strip(), int(float(m.group(1)) * 1000), int(float(m.group(2)) * 1000)))
    return segs
