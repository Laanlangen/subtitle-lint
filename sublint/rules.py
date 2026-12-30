"""规则层：每条 finding 都要能指到「第几条、哪个时间码、哪条规则、原文是什么、怎么改」。

规则分五组：
  time.*   时间轴（重叠 / 乱序 / 时长 / 间隔 / 帧对齐）
  text.*   文本规范（行长 / 行数 / 阅读速度 / 标点 / 空格 / 不可见字符 / 标签）
  consis.* 一致性（数字与占位符不变量、术语表、重复行、空白字幕）
  align.*  双语对齐（仅当给了参考译文时启用）
  de.*     德语排版惯例（引号 / 小数与千位 / 单位空格 / 破折号 / 变音符归一化）

阈值全部可配；关掉某条规则只要把它从 enabled 里去掉。
"""
from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass, asdict
from typing import Dict, Iterable, List, Optional, Sequence

from .parse import Cue, fmt_ms

SEVERITY_ORDER = {"error": 0, "warn": 1, "info": 2}

# ---------------------------------------------------------------- 阈值
DEFAULT_LIMITS = {
    "max_lines": 2,             # 每条字幕最多几行
    "max_chars_per_line": 42,   # 每行最多字符数（CJK 按全角计 2）
    "min_duration_ms": 700,     # 一条字幕最短停留
    "max_duration_ms": 7000,    # 一条字幕最长停留
    "min_gap_ms": 40,           # 相邻两条最小间隔（两帧 @ 25fps = 80ms，此处取下限）
    "max_cps": 17.0,            # 每秒字符数（拉丁语种参考值）
    "max_cps_cjk": 9.0,         # CJK 每秒字符数
    "frame_ms": 0,               # 时间码对齐的帧长；0 表示不检查（按需用 --frame-ms 打开）
    "trailing_punct": "。．.，,、；;：:！!？?",  # 行尾禁止出现的标点
}

_INVISIBLE = re.compile(r"[\u200b-\u200f\u202a-\u202e\ufeff\u00a0\u3000\u00ad]")
_MULTI_SPACE = re.compile(r"[ \t]{2,}")
_NUM = re.compile(r"\d+(?:[.,]\d+)*%?")
_PLACEHOLDER = re.compile(r"\{\{\s*\w+\s*\}\}|\{[A-Za-z_]\w*\}|%[sdif]|\$\{[^}]+\}|\[\[[A-Za-z_]+\]\]")
_CJK = re.compile(r"[\u3040-\u30ff\u3400-\u4dbf\u4e00-\u9fff\uac00-\ud7af\u0e00-\u0e7f]")


@dataclass
class Finding:
    cue: int                 # 第几条字幕（1 起）
    timecode: str
    rule: str
    severity: str            # error / warn / info
    message: str
    text: str = ""
    suggest: str = ""

    def as_dict(self) -> dict:
        return asdict(self)


# ---------------------------------------------------------------- 工具
def _is_cjk_heavy(s: str) -> bool:
    cjk = len(_CJK.findall(s))
    return cjk * 2 >= max(1, len(s.replace(" ", "")))


def display_width(s: str) -> int:
    """粗略显示宽度：CJK / 全角按 2，其余按 1。"""
    w = 0
    for ch in s:
        if unicodedata.east_asian_width(ch) in ("W", "F"):
            w += 2
        else:
            w += 1
    return w


def char_count(s: str) -> int:
    return len(re.sub(r"\s+", "", s))


def numbers(s: str) -> List[str]:
    return [x.replace(",", "") for x in _NUM.findall(s or "")]


def placeholders(s: str) -> List[str]:
    return _PLACEHOLDER.findall(s or "")


# ---------------------------------------------------------------- 规则实现
def _time_rules(cues: Sequence[Cue], lim: Dict) -> List[Finding]:
    out: List[Finding] = []
    frame = int(lim.get("frame_ms") or 0)
    for c in cues:
        if c.timecode_error:
            out.append(Finding(c.index, c.timecode_error, "time.malformed", "error",
                               "时间码无法解析，应为 HH:MM:SS,mmm --> HH:MM:SS,mmm",
                               c.timecode_error, "按规范重写时间码"))
            continue
        if not c.timed:
            continue
        if c.end_ms <= c.start_ms:
            out.append(Finding(c.index, c.timecode(), "time.reversed", "error",
                               "结束时间不晚于开始时间（时长 %d ms）" % c.duration_ms,
                               c.text, "把结束时间改到开始时间之后"))
            continue
        d = c.duration_ms
        if d < lim["min_duration_ms"]:
            out.append(Finding(c.index, c.timecode(), "time.too_short", "warn",
                               "停留过短：%d ms < %d ms" % (d, lim["min_duration_ms"]),
                               c.text, "延长停留或与相邻条合并"))
        if d > lim["max_duration_ms"]:
            out.append(Finding(c.index, c.timecode(), "time.too_long", "warn",
                               "停留过长：%d ms > %d ms" % (d, lim["max_duration_ms"]),
                               c.text, "按语义拆成多条"))
        if frame:
            for label, v in (("开始", c.start_ms), ("结束", c.end_ms)):
                if v % frame:
                    out.append(Finding(c.index, c.timecode(), "time.off_frame", "warn",
                                       "%s时间 %s 未对齐 %d ms 帧" % (label, fmt_ms(v), frame),
                                       c.text, "对齐到最近的帧边界"))
    timed = [c for c in cues if c.timed and not c.timecode_error]
    for a, b in zip(timed, timed[1:]):
        if b.start_ms < a.end_ms:
            out.append(Finding(b.index, b.timecode(), "time.overlap", "error",
                               "与上一条重叠 %d ms（上一条结束 %s）" % (a.end_ms - b.start_ms, fmt_ms(a.end_ms)),
                               b.text, "把本条开始时间推到上一条结束之后"))
        elif b.start_ms - a.end_ms < lim["min_gap_ms"]:
            out.append(Finding(b.index, b.timecode(), "time.gap_too_small", "warn",
                               "与上一条间隔仅 %d ms < %d ms" % (b.start_ms - a.end_ms, lim["min_gap_ms"]),
                               b.text, "留出最小间隔"))
    # 全局乱序：后出现的条开始时间早于前面某条
    for i in range(1, len(timed)):
        if timed[i].start_ms < timed[i - 1].start_ms:
            out.append(Finding(timed[i].index, timed[i].timecode(), "time.out_of_order", "error",
                               "开始时间早于上一条（上一条开始 %s）" % fmt_ms(timed[i - 1].start_ms),
                               timed[i].text, "按时间顺序重排"))
    return out


def _text_rules(cues: Sequence[Cue], lim: Dict) -> List[Finding]:
    out: List[Finding] = []
    banned_tail = lim["trailing_punct"]
    for c in cues:
        if not c.lines:
            out.append(Finding(c.index, c.timecode(), "consis.empty", "error",
                               "该条只有时间码没有文本", "", "补文本或删除该条"))
            continue
        if len(c.lines) > lim["max_lines"]:
            out.append(Finding(c.index, c.timecode(), "text.too_many_lines", "error",
                               "%d 行 > 上限 %d 行" % (len(c.lines), lim["max_lines"]),
                               c.text, "按语义断成多条或压到 %d 行内" % lim["max_lines"]))
        for ln in c.lines:
            w = display_width(ln)
            if w > lim["max_chars_per_line"]:
                out.append(Finding(c.index, c.timecode(), "text.line_too_long", "error",
                                   "行长 %d > 上限 %d（该行：%s）" % (w, lim["max_chars_per_line"], ln),
                                   c.text, "在语义边界处换行"))
            if ln != ln.strip():
                out.append(Finding(c.index, c.timecode(), "text.edge_space", "warn",
                                   "行首或行尾有多余空格", repr(ln), "去掉首尾空格"))
            if _MULTI_SPACE.search(ln):
                out.append(Finding(c.index, c.timecode(), "text.multi_space", "warn",
                                   "行内出现连续空格", repr(ln), "合并为一个空格"))
            inv = _INVISIBLE.findall(ln)
            if inv:
                out.append(Finding(c.index, c.timecode(), "text.invisible_char", "error",
                                   "含不可见/不换行空格字符：%s" % " ".join("U+%04X" % ord(x) for x in set(inv)),
                                   repr(ln), "删除这些字符"))
            if ln and ln[-1] in banned_tail:
                out.append(Finding(c.index, c.timecode(), "text.trailing_punct", "warn",
                                   "行尾有标点「%s」" % ln[-1], ln, "字幕行尾通常不带标点"))
        if c.timed and c.duration_ms > 0:
            cps = char_count(c.text) / (c.duration_ms / 1000.0)
            limit = lim["max_cps_cjk"] if _is_cjk_heavy(c.text) else lim["max_cps"]
            if cps > limit:
                out.append(Finding(c.index, c.timecode(), "text.cps_too_high", "warn",
                                   "阅读速度 %.1f 字/秒 > 上限 %.1f" % (cps, limit),
                                   c.text, "延长停留时间或精简文本"))
        if re.search(r"<\s*/?\s*(v|i|b|u|font)\b", c.text, re.I):
            out.append(Finding(c.index, c.timecode(), "text.residual_tag", "warn",
                               "残留 HTML/VTT 样式标签", c.text, "只保留纯文本，标签交给渲染层"))
    return out


def _consis_rules(cues: Sequence[Cue], lim: Dict, glossary: Optional[Dict] = None) -> List[Finding]:
    out: List[Finding] = []
    seen: Dict[str, int] = {}
    terms = (glossary or {}).get("terms") or {}
    forbidden = (glossary or {}).get("forbidden") or {}
    for c in cues:
        norm = re.sub(r"\s+", " ", c.text).strip().lower()
        if not norm:
            continue
        if norm in seen:
            out.append(Finding(c.index, c.timecode(), "consis.duplicate", "warn",
                               "与第 %d 条文本完全相同" % seen[norm], c.text,
                               "确认是复述还是复制粘贴"))
        else:
            seen[norm] = c.index
        if terms or forbidden:
            for term, approved in terms.items():
                if term and term in c.text and approved and approved not in c.text:
                    out.append(Finding(c.index, c.timecode(), "consis.term", "error",
                                       "术语「%s」应统一为「%s」" % (term, approved),
                                       c.text, "改成「%s」" % approved))
            for bad, why in forbidden.items():
                if bad and bad in c.text:
                    out.append(Finding(c.index, c.timecode(), "consis.forbidden", "error",
                                       "出现禁用写法「%s」：%s" % (bad, why), c.text, "按规范改写"))
    return out


def _align_rules(cues: Sequence[Cue], ref: Sequence[str]) -> List[Finding]:
    """参考译文/参考转写逐条对齐：数字与占位符必须不变量。"""
    out: List[Finding] = []
    if len(ref) != len(cues):
        out.append(Finding(0, "-", "align.count_mismatch", "error",
                           "条数不一致：待检 %d 条 / 参考 %d 条" % (len(cues), len(ref)),
                           "", "核对是否漏条或多条"))
    for c, r in zip(cues, ref):
        sn, rn = numbers(c.text), numbers(r)
        if sorted(sn) != sorted(rn):
            out.append(Finding(c.index, c.timecode(), "align.number", "error",
                               "数字与参考不一致：本条 %s / 参考 %s" % (sn or "无", rn or "无"),
                               c.text, "核对数字后修正"))
        sp, rp = placeholders(c.text), placeholders(r)
        if sorted(sp) != sorted(rp):
            out.append(Finding(c.index, c.timecode(), "align.placeholder", "error",
                               "占位符与参考不一致：本条 %s / 参考 %s" % (sp or "无", rp or "无"),
                               c.text, "占位符必须原样保留"))
        if r.strip() and not c.text.strip():
            out.append(Finding(c.index, c.timecode(), "align.omission", "error",
                               "参考有内容而本条为空（疑似漏译/漏标）", "", "补上内容"))
    return out


# ---------------------------------------------------------------- 入口
def check(cues: Sequence[Cue], limits: Optional[Dict] = None,
          enabled: Optional[Iterable[str]] = None,
          glossary: Optional[Dict] = None,
          reference: Optional[Sequence[str]] = None,
          lang: Optional[str] = None) -> List[Finding]:
    lim = dict(DEFAULT_LIMITS)
    if limits:
        lim.update(limits)
    en = set(enabled) if enabled is not None else None

    def on(prefix: str) -> bool:
        return en is None or any(p == prefix or p.startswith(prefix + ".") for p in en)

    findings: List[Finding] = []
    if on("time"):
        findings += _time_rules(cues, lim)
    if on("text"):
        findings += _text_rules(cues, lim)
    if on("consis"):
        findings += _consis_rules(cues, lim, glossary)
    if reference is not None and on("align"):
        findings += _align_rules(cues, reference)
    if (lang or "").lower() in ("de", "de-de", "de-at", "de-ch") and on("de"):
        from .de import _de_rules
        findings += _de_rules(cues)
    findings.sort(key=lambda f: (SEVERITY_ORDER.get(f.severity, 9), f.cue, f.rule))
    return findings


def summarize(findings: Sequence[Finding]) -> Dict:
    by_rule: Dict[str, int] = {}
    by_sev: Dict[str, int] = {}
    for f in findings:
        by_rule[f.rule] = by_rule.get(f.rule, 0) + 1
        by_sev[f.severity] = by_sev.get(f.severity, 0) + 1
    return {
        "total": len(findings),
        "error": by_sev.get("error", 0),
        "warn": by_sev.get("warn", 0),
        "info": by_sev.get("info", 0),
        "by_rule": dict(sorted(by_rule.items(), key=lambda kv: -kv[1])),
    }


def report_text(cues: Sequence[Cue], findings: Sequence[Finding]) -> str:
    s = summarize(findings)
    lines = ["共检查 %d 条字幕，发现 %d 个问题（错误 %d / 警告 %d）"
             % (len(cues), s["total"], s["error"], s["warn"])]
    if s["by_rule"]:
        lines.append("按规则：" + "，".join("%s×%d" % (k, v) for k, v in s["by_rule"].items()))
    lines.append("")
    for f in findings:
        head = "[%s] #%d %s %s" % (f.severity.upper(), f.cue, f.timecode, f.rule)
        lines.append(head)
        lines.append("    问题：" + f.message)
        if f.text:
            lines.append("    原文：" + f.text.replace("\n", " ⏎ "))
        if f.suggest:
            lines.append("    建议：" + f.suggest)
    return "\n".join(lines)
