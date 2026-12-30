"""把 SRT / WebVTT / 纯文本转写稿统一解析成 Cue 列表。

设计取向：解析阶段不做任何「猜测性修复」。时间码写错就原样标成非法，
让规则层去报，而不是悄悄改对——质检工具自己改数据是最危险的事。
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import List, Optional

_TS_FULL = re.compile(
    r"^\s*(\d{1,3}):(\d{2}):(\d{2})[,.](\d{1,3})\s*-->\s*(\d{1,3}):(\d{2}):(\d{2})[,.](\d{1,3})"
)
_TS_SHORT = re.compile(r"^\s*(\d{1,3}):(\d{2})[,.](\d{1,3})\s*-->\s*(\d{1,3}):(\d{2})[,.](\d{1,3})")


def _ms(h: str, m: str, s: str, frac: str) -> int:
    return ((int(h) * 60 + int(m)) * 60 + int(s)) * 1000 + int(frac.ljust(3, "0")[:3])


@dataclass
class Cue:
    """一条字幕。start_ms / end_ms 为 None 表示该行没有时间码（纯文本转写稿）。"""

    index: int                     # 在文件中的出现顺序（1 起）
    label: str = ""                # 文件里写的序号，可能为空或不连续
    start_ms: Optional[int] = None
    end_ms: Optional[int] = None
    lines: List[str] = field(default_factory=list)
    lineno: int = 0                # 该块在原文件中的起始行号
    timecode_error: str = ""       # 非空表示时间码行无法解析

    @property
    def text(self) -> str:
        return "\n".join(self.lines)

    @property
    def timed(self) -> bool:
        return self.start_ms is not None and self.end_ms is not None

    @property
    def duration_ms(self) -> int:
        if not self.timed:
            return 0
        return self.end_ms - self.start_ms

    def timecode(self) -> str:
        if self.timecode_error:
            return self.timecode_error
        if not self.timed:
            return "-"
        return "%s --> %s" % (fmt_ms(self.start_ms), fmt_ms(self.end_ms))


def fmt_ms(ms: Optional[int]) -> str:
    if ms is None:
        return "-"
    ms = max(0, int(ms))
    h, rem = divmod(ms, 3600000)
    m, rem = divmod(rem, 60000)
    s, milli = divmod(rem, 1000)
    return "%02d:%02d:%02d,%03d" % (h, m, s, milli)


def _parse_timecode(line: str):
    """返回 (start_ms, end_ms) 或 None。"""
    m = _TS_FULL.match(line)
    if m:
        g = m.groups()
        return _ms(g[0], g[1], g[2], g[3]), _ms(g[4], g[5], g[6], g[7])
    m = _TS_SHORT.match(line)
    if m:
        g = m.groups()
        return _ms("0", g[0], g[1], g[2]), _ms("0", g[3], g[4], g[5])
    return None


def parse_srt(text: str) -> List[Cue]:
    text = (text or "").replace("\r\n", "\n").replace("\r", "\n").lstrip("\ufeff")
    raw_lines = text.split("\n")
    cues: List[Cue] = []
    i = 0
    n = len(raw_lines)
    while i < n:
        if not raw_lines[i].strip():
            i += 1
            continue
        block_start = i + 1
        block: List[str] = []
        while i < n and raw_lines[i].strip():
            block.append(raw_lines[i])
            i += 1
        cue = Cue(index=len(cues) + 1, lineno=block_start)
        # 找到时间码行：规范写法是 -->，但也认 -> 这类手误，否则会被当成正文放过去
        tc_pos = -1
        for k, ln in enumerate(block):
            if "-->" in ln or "->" in ln:
                tc_pos = k
                break
        if tc_pos < 0:
            # 整块都没有时间码：当作纯文本块
            cue.lines = [ln.strip() for ln in block if ln.strip()]
            if cue.lines:
                cues.append(cue)
            continue
        if tc_pos > 0:
            cue.label = block[0].strip()
        parsed = _parse_timecode(block[tc_pos])
        if parsed is None:
            cue.timecode_error = block[tc_pos].strip()
        else:
            cue.start_ms, cue.end_ms = parsed
        cue.lines = [ln.strip() for ln in block[tc_pos + 1:]]
        cues.append(cue)
    return cues


def parse_vtt(text: str) -> List[Cue]:
    text = (text or "").replace("\r\n", "\n").replace("\r", "\n").lstrip("\ufeff")
    raw_lines = text.split("\n")
    cues: List[Cue] = []
    i = 0
    n = len(raw_lines)
    while i < n:
        ln = raw_lines[i]
        s = ln.strip()
        if not s or s.upper().startswith("WEBVTT") or s.startswith("NOTE") or s.startswith("STYLE"):
            i += 1
            continue
        if "-->" not in s and "->" not in s:
            # 可能是 cue identifier 行，下一行才是时间码
            if i + 1 < n and ("-->" in raw_lines[i + 1] or "->" in raw_lines[i + 1]):
                label = s
                i += 1
                s = raw_lines[i].strip()
            else:
                i += 1
                continue
        else:
            label = ""
        block_start = i + 1
        cue = Cue(index=len(cues) + 1, label=label, lineno=block_start)
        parsed = _parse_timecode(s)
        if parsed is None:
            cue.timecode_error = s
        else:
            cue.start_ms, cue.end_ms = parsed
        i += 1
        body: List[str] = []
        while i < n and raw_lines[i].strip():
            body.append(raw_lines[i].strip())
            i += 1
        cue.lines = body
        cues.append(cue)
    return cues


def parse_transcript(text: str) -> List[Cue]:
    """纯文本转写稿：一行一条，没有时间码。"""
    text = (text or "").replace("\r\n", "\n").replace("\r", "\n").lstrip("\ufeff")
    cues: List[Cue] = []
    for k, ln in enumerate(text.split("\n"), 1):
        s = ln.strip()
        if not s:
            continue
        cues.append(Cue(index=len(cues) + 1, lines=[s], lineno=k))
    return cues


def parse(text: str, fmt: str = "auto") -> List[Cue]:
    fmt = (fmt or "auto").lower()
    if fmt == "srt":
        return parse_srt(text)
    if fmt in ("vtt", "webvtt"):
        return parse_vtt(text)
    if fmt in ("txt", "transcript"):
        return parse_transcript(text)
    head = (text or "")[:400].lstrip("\ufeff")
    if head.lstrip().upper().startswith("WEBVTT"):
        return parse_vtt(text)
    if "-->" in head:
        return parse_srt(text)
    return parse_transcript(text)
