"""德语字幕专属规则（de.*）。

德语字幕标注最容易出错的地方不是词汇，而是**排版惯例**——同一句话，
输入法和地区设置不同，写出来的引号、小数点、破折号、空格就完全不同，
而这些恰恰是评分表上「格式规范」那一栏会扣分的地方。

这里的每条规则都对应一条有据可查的德语排版惯例（DIN 5008 及通行字幕实践），
不做词汇或语法判断——那需要词典和语料库，不该由规则引擎假装能做。
"""
from __future__ import annotations

import re
import unicodedata
from typing import List, Sequence

from .parse import Cue
from .rules import Finding

# 德语引号：„ … “（U+201E … U+201C）或 » … «
_DE_OPEN = "\u201e"      # „
_DE_CLOSE = "\u201c"     # “  （德语里是收尾引号）
_DE_OPEN2 = "\u00bb"     # »
_DE_CLOSE2 = "\u00ab"    # «
_EN_CLOSE = "\u201d"     # ”  （英语收尾引号，德语不用）

# 德语小数用逗号：3,5；千位用点：1.000
# 末尾允许跟句号（3.5.），但不允许是版本号这类多段点号（2.0.1）
_EN_DECIMAL = re.compile(r"(?<![\d.])\d+\.\d{1,2}(?!\.\d)(?!\d)")
_EN_THOUSAND = re.compile(r"(?<![\d.])\d{1,3}(?:,\d{3})+(?![\d,])")

# 德语里数字与单位之间要有空格：5 km、50 %
# 数字部分要完整捕获（含千位点与小数逗号），否则报错信息只显示末位
_NUM_PREFIX = r"\d[\d.,]*"
_UNIT = re.compile(r"(" + _NUM_PREFIX + r")(km|kg|mm|cm|m|g|l|ml|€|EUR)(?![A-Za-zÄÖÜäöüß])")
_PERCENT = re.compile(r"(" + _NUM_PREFIX + r")%")

# 德语 Gedankenstrich 用 –（U+2013），不用连字符
_HYPHEN_DASH = re.compile(r"\s-\s")


def _de_rules(cues: Sequence[Cue]) -> List[Finding]:
    out: List[Finding] = []
    for c in cues:
        t = c.text
        if not t.strip():
            continue

        # 1) 组合字符未归一化：ä 写成 a + U+0308，肉眼完全看不出，但比对和检索会出问题
        if unicodedata.normalize("NFC", t) != t:
            bad = sorted({ch for ch in t if unicodedata.combining(ch)})
            out.append(Finding(
                c.index, c.timecode(), "de.unicode_normalization", "error",
                "变音符是组合字符而非预组合字符：%s" % " ".join("U+%04X" % ord(x) for x in bad),
                t, "统一为 NFC 预组合形式（ä ö ü ß）"))

        # 2) 直引号：德语应使用 „…“ 或 »…«
        if '"' in t or "'" in t:
            out.append(Finding(
                c.index, c.timecode(), "de.quote_style", "error",
                "出现直引号 \" 或 '，德语字幕应使用 „…“ 或 »…«",
                t, "改成 „…“（U+201E … U+201C）"))

        # 3) 英语式引号对：“ … ”
        #    注意 U+201C 在德语里是收尾引号，所以只有和 U+201D 同时出现才算英语对
        english_pair = _DE_CLOSE in t and _EN_CLOSE in t
        if english_pair:
            out.append(Finding(
                c.index, c.timecode(), "de.quote_style", "error",
                "出现英语引号对 “…”，德语应使用 „…“ 或 »…«",
                t, "改成 „…“（U+201E … U+201C）"))

        # 4) 德语引号必须成对（已判为英语对时跳过，否则会误报）
        if not english_pair:
            for op, cl, name in ((_DE_OPEN, _DE_CLOSE, "„…“"), (_DE_OPEN2, _DE_CLOSE2, "»…«")):
                if t.count(op) != t.count(cl):
                    out.append(Finding(
                        c.index, c.timecode(), "de.quote_unbalanced", "error",
                        "德语引号 %s 不成对（开 %d / 闭 %d）" % (name, t.count(op), t.count(cl)),
                        t, "补齐或删除多余的引号"))

        # 5) 小数点：德语用逗号
        m = _EN_DECIMAL.search(t)
        if m:
            out.append(Finding(
                c.index, c.timecode(), "de.number_decimal", "warn",
                "「%s」用的是小数点，德语小数分隔符是逗号" % m.group(0),
                t, "改成「%s」" % m.group(0).replace(".", ",")))

        # 6) 千位分隔符：德语用点
        m = _EN_THOUSAND.search(t)
        if m:
            out.append(Finding(
                c.index, c.timecode(), "de.number_thousand", "warn",
                "「%s」用的是逗号做千位分隔符，德语应使用点" % m.group(0),
                t, "改成「%s」" % m.group(0).replace(",", ".")))

        # 7) 数字与单位之间缺空格
        m = _UNIT.search(t)
        if m:
            out.append(Finding(
                c.index, c.timecode(), "de.unit_spacing", "warn",
                "「%s」数字与单位之间缺空格" % m.group(0),
                t, "改成「%s %s」" % (m.group(1), m.group(2))))

        # 8) 百分号前缺空格
        m = _PERCENT.search(t)
        if m:
            out.append(Finding(
                c.index, c.timecode(), "de.percent_spacing", "warn",
                "「%s」百分号前缺空格，德语排版要求数字与百分号之间留空格" % m.group(0),
                t, "改成「%s %%」" % m.group(1)))

        # 9) 破折号：德语用 – 不用连字符
        if _HYPHEN_DASH.search(t):
            out.append(Finding(
                c.index, c.timecode(), "de.dash_style", "warn",
                "用连字符「 - 」当破折号，德语 Gedankenstrich 应使用 –（U+2013）",
                t, "改成「 – 」"))
    return out
