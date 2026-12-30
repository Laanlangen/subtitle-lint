"""命令行入口。

  # 质检一份字幕 / 转写稿
  python -m sublint check demo.srt
  python -m sublint check demo.srt --glossary terms.csv --reference ref.txt --json out.json

  # 从「转写文本 + 时间点」清单生成合规 SRT / VTT
  python -m sublint build segments.txt -o out.srt --frame 40 --max-width 42

  # 只看某几组规则
  python -m sublint check demo.srt --only time --only text

  # 德语字幕：额外检查引号、小数/千位分隔符、单位空格、破折号、变音符归一化
  python -m sublint check demo_de.srt --lang de
"""
from __future__ import annotations

import argparse
import json
import os
import sys

from . import __version__
from . import build as build_mod
from . import parse as parse_mod
from . import rules as rules_mod
from .glossary import load_glossary, load_reference


def _read(path: str) -> str:
    with open(path, "r", encoding="utf-8-sig") as f:
        return f.read()


def _cmd_check(a) -> int:
    text = _read(a.file)
    cues = parse_mod.parse(text, a.format)
    limits = {}
    for key in ("max_lines", "max_chars_per_line", "min_duration_ms", "max_duration_ms",
                "min_gap_ms", "frame_ms"):
        v = getattr(a, key, None)
        if v is not None:
            limits[key] = v
    if a.max_cps is not None:
        limits["max_cps"] = a.max_cps
    if a.max_cps_cjk is not None:
        limits["max_cps_cjk"] = a.max_cps_cjk

    glossary = load_glossary(_read(a.glossary)) if a.glossary else None
    reference = load_reference(_read(a.reference)) if a.reference else None
    enabled = a.only if a.only else None

    findings = rules_mod.check(cues, limits=limits or None, enabled=enabled,
                               glossary=glossary, reference=reference, lang=a.lang)
    if a.json:
        with open(a.json, "w", encoding="utf-8") as f:
            json.dump({"cues": len(cues),
                       "summary": rules_mod.summarize(findings),
                       "findings": [x.as_dict() for x in findings]},
                      f, ensure_ascii=False, indent=2)
    print(rules_mod.report_text(cues, findings))
    if a.strict:
        return 1 if any(x.severity == "error" for x in findings) else 0
    return 0


def _cmd_build(a) -> int:
    segs = build_mod.parse_segments(_read(a.file))
    if not segs:
        print("没有解析到任何「时间点 + 文本」行，请检查格式。", file=sys.stderr)
        return 2
    cues = build_mod.build_cues(segs, max_width=a.max_width, max_lines=a.max_lines,
                               frame_ms=a.frame, min_gap_ms=a.min_gap)
    out = build_mod.to_vtt(cues) if (a.output or "").lower().endswith(".vtt") else build_mod.to_srt(cues)
    if a.output:
        with open(a.output, "w", encoding="utf-8") as f:
            f.write(out)
        print("已写出 %s（%d 条）" % (a.output, len(cues)))
    else:
        sys.stdout.write(out)
    # 生成后立刻自检一遍，避免把不合规的文件交出去
    if not a.no_verify:
        findings = rules_mod.check(cues, limits={"max_chars_per_line": a.max_width,
                                                 "max_lines": a.max_lines,
                                                 "frame_ms": a.frame,
                                                 "min_gap_ms": a.min_gap},
                                   enabled=["time", "text"])
        errs = [f for f in findings if f.severity == "error"]
        if errs:
            print("自检发现 %d 个错误：" % len(errs), file=sys.stderr)
            for f in errs[:10]:
                print("  #%d %s %s：%s" % (f.cue, f.timecode, f.rule, f.message), file=sys.stderr)
            return 1
    return 0


def main(argv=None) -> int:
    p = argparse.ArgumentParser(prog="sublint", description="字幕精标 / 转写稿规范质检")
    p.add_argument("--version", action="version", version="sublint " + __version__)
    sub = p.add_subparsers(dest="cmd", required=True)

    c = sub.add_parser("check", help="质检字幕或转写稿")
    c.add_argument("file")
    c.add_argument("--format", default="auto", choices=["auto", "srt", "vtt", "txt"])
    c.add_argument("--glossary")
    c.add_argument("--lang", help="启用语种专属规则，如 de（德语排版惯例）")
    c.add_argument("--reference", help="参考译文/参考转写，一行一条")
    c.add_argument("--only", action="append", help="只启用某组规则：time/text/consis/align")
    c.add_argument("--max-lines", type=int)
    c.add_argument("--max-chars-per-line", type=int)
    c.add_argument("--min-duration-ms", type=int)
    c.add_argument("--max-duration-ms", type=int)
    c.add_argument("--min-gap-ms", type=int)
    c.add_argument("--frame-ms", type=int)
    c.add_argument("--max-cps", type=float)
    c.add_argument("--max-cps-cjk", type=float)
    c.add_argument("--json")
    c.add_argument("--strict", action="store_true", help="有 error 时返回非零退出码")
    c.set_defaults(func=_cmd_check)

    b = sub.add_parser("build", help="从转写清单生成合规 SRT/VTT")
    b.add_argument("file")
    b.add_argument("-o", "--output")
    b.add_argument("--max-width", type=int, default=42)
    b.add_argument("--max-lines", type=int, default=2)
    b.add_argument("--frame", type=int, default=40)
    b.add_argument("--min-gap", type=int, default=40)
    b.add_argument("--no-verify", action="store_true")
    b.set_defaults(func=_cmd_build)

    a = p.parse_args(argv)
    return a.func(a)


if __name__ == "__main__":
    raise SystemExit(main())
