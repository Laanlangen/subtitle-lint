# subtitle-lint

## English Summary

**subtitle-lint** is a zero-dependency QA engine for subtitle annotation and speech-transcription work (SRT / WebVTT / plain transcripts). It checks what a human annotator is actually graded on — timecodes, reading speed, line width, punctuation, terminology, and number/placeholder invariants against a reference — and reports every finding as *"which cue, which timecode, which rule, what the text is, how to fix it"*, never a vague "QA failed".

It also turns a raw "transcript + timestamps" list into a spec-compliant SRT/VTT: frame snapping, minimum gap enforcement, semantic line wrapping, and a self-check before the file is written.

**Real local run** (9-cue sample with deliberate defects, all sample data fictional):

```
$ python -m sublint check examples/demo.srt --glossary examples/glossary.csv --reference examples/reference.txt
共检查 9 条字幕，发现 22 个问题（错误 8 / 警告 14）
按规则：text.cps_too_high×5，text.trailing_punct×4，time.too_short×3，consis.term×2，align.count_mismatch×1，
        time.overlap×1，text.line_too_long×1，align.number×1，time.malformed×1，consis.empty×1，
        time.gap_too_small×1，consis.duplicate×1

[ERROR] #2 00:00:02,200 --> 00:00:04,000 time.overlap
    问题：与上一条重叠 300 ms（上一条结束 00:00:02,500）
    原文：今天我们发布 3 款新品
    建议：把本条开始时间推到上一条结束之后
[ERROR] #7 00:00:07,010 --> 00:00:08,000 align.number
    问题：数字与参考不一致：本条 ['5'] / 参考 ['3']
    原文：一共 5 个名额，先到先得。
    建议：核对数字后修正
```

**What it checks**

| Group | Rules |
|---|---|
| `time.*` | malformed timecode, reversed / zero-length cue, overlap, out-of-order, duration too short / too long, gap too small, off-frame (opt-in) |
| `text.*` | line too long (CJK counted as width 2), too many lines, reading speed (CPS, separate CJK limit), edge spaces, consecutive spaces, invisible / non-breaking characters, trailing punctuation, residual style tags |
| `consis.*` | empty cue, duplicated cue, terminology consistency, forbidden renderings |
| `align.*` | number invariant, placeholder invariant, omission, cue-count mismatch against a reference |
| `de.*` | German typesetting, opt-in via `--lang de`: quote style („…“ / »…«), unbalanced quotes, decimal comma vs. point, thousand separator, number–unit spacing, percent spacing, Gedankenstrich, umlaut NFC normalization |

**German mode** exists because German subtitle work fails on typesetting conventions rather than vocabulary: the same sentence comes out with different quotes, decimal separators, dashes and spacing depending on the input method and locale — exactly what the "format compliance" column of an annotation rubric deducts for. The `de.*` rules cover verifiable conventions (DIN 5008 and common subtitling practice); they deliberately make no vocabulary or grammar judgements, which would need a dictionary and corpus rather than a rule engine pretending it can.

**Quick start**

```bash
git clone https://github.com/Laanlangen/subtitle-lint.git
cd subtitle-lint
python -m unittest discover -s tests -v          # 144 tests, no third-party packages
python -m sublint check examples/demo.srt --glossary examples/glossary.csv --reference examples/reference.txt
python -m sublint build examples/segments.txt -o out.srt --frame 40 --max-width 42
python -m sublint check examples/demo_de.srt --lang de      # German typesetting rules
```

Requirements: Python 3.9+, standard library only. License: Apache-2.0.

---

## 这是什么

做字幕精标 / 语音转写标注时，真正被扣分的地方不是"听没听懂"，而是这些：

- 时间码写错格式、两条重叠、停留太短看不清
- 一行太长、超过两行、阅读速度太快
- 行尾多了标点、行首行尾有空格、混进零宽字符和全角空格
- 术语前后不统一、该用的规范写法没用
- 数字、占位符和参考对不上
- 整条漏标、空条、复制粘贴造成的重复条

这些靠人眼复查非常费时间。**subtitle-lint 把标注规范写成可执行的规则，逐条定位到"第几条、哪个时间码、哪条规则、原文是什么、怎么改"。**

设计上有两条硬规矩：

1. **解析阶段不做任何猜测性修复。** 时间码写错就原样标成非法，交给规则层报错——质检工具自己改数据是最危险的事。
2. **每条 finding 必须可回查。** 报不出第几条、原文是什么的问题，等于没报。

## 规则一览

共 **32 条规则、5 组**（通用 24 条 + 德语 8 条）。阈值全部可配，规则组可用 `--only` 只开一部分；德语组需用 `--lang de` 显式开启。

| 规则组 | 规则 | 级别 |
|---|---|---|
| time | `time.malformed` 时间码无法解析 | error |
| time | `time.reversed` 结束不晚于开始 | error |
| time | `time.overlap` 与上一条重叠 | error |
| time | `time.out_of_order` 时间乱序 | error |
| time | `time.too_short` / `time.too_long` 停留过短 / 过长 | warn |
| time | `time.gap_too_small` 相邻间隔过小 | warn |
| time | `time.off_frame` 未对齐帧（需 `--frame-ms` 打开） | warn |
| text | `text.line_too_long` 行宽超限（CJK 按 2 计） | error |
| text | `text.too_many_lines` 超过行数上限 | error |
| text | `text.invisible_char` 零宽 / 不换行空格 / 全角空格 | error |
| text | `text.cps_too_high` 阅读速度超限（拉丁 / CJK 分别设限） | warn |
| text | `text.edge_space` / `text.multi_space` / `text.trailing_punct` / `text.residual_tag` | warn |
| consis | `consis.empty` 空条 | error |
| consis | `consis.term` 术语未统一 | error |
| consis | `consis.forbidden` 出现禁用写法 | error |
| consis | `consis.duplicate` 与前文完全重复 | warn |
| align | `align.number` 数字与参考不一致 | error |
| align | `align.placeholder` 占位符与参考不一致 | error |
| align | `align.omission` 参考有内容而本条为空 | error |
| align | `align.count_mismatch` 条数不一致 | error |
| de | `de.quote_style` 直引号 / 英语引号对 | error |
| de | `de.quote_unbalanced` 德语引号不成对 | error |
| de | `de.unicode_normalization` 变音符为组合字符 | error |
| de | `de.number_decimal` 小数用了点而非逗号 | warn |
| de | `de.number_thousand` 千位用了逗号而非点 | warn |
| de | `de.unit_spacing` 数字与单位缺空格 | warn |
| de | `de.percent_spacing` 百分号前缺空格 | warn |
| de | `de.dash_style` 用连字符当破折号 | warn |

阈值全部可配（`--max-chars-per-line`、`--max-lines`、`--min-duration-ms`、`--max-duration-ms`、`--min-gap-ms`、`--max-cps`、`--max-cps-cjk`、`--frame-ms`），规则组可用 `--only time --only text` 只开一部分。

## 用法

```bash
# 质检
python -m sublint check demo.srt
python -m sublint check demo.srt --glossary terms.csv --reference ref.txt --json report.json
python -m sublint check demo.srt --only time --only text          # 只看时间轴和文本规范
python -m sublint check demo.srt --strict                        # 有 error 时返回非零退出码，可进 CI

# 从「转写文本 + 时间点」生成合规字幕
python -m sublint build segments.txt -o out.srt --frame 40 --max-width 42
python -m sublint build segments.txt -o out.vtt
```

`build` 做的事：按显示宽度在语义边界折行 → 开始时间向下取帧、结束时间向上取帧 → 自动留出最小间隔 → 写出文件后**立刻自检一遍**，有 error 就不算成功。

`segments.txt` 支持两种写法：

```
00:00:01,000 --> 00:00:03,200  Welcome to the product launch
3.3-6.0  今天我们发布 3 款新品
```

术语表 CSV：

```csv
term,approved,note,forbidden
AI,人工智能,技术术语统一,AI技术|A.I.
APP,应用,不使用缩写,App|app
```

参考译文 / 参考转写：一行一条，顺序与待检文件一致。

## 测试

```bash
python -m unittest discover -s tests -v
```

144 项测试，零第三方依赖，覆盖解析（SRT / VTT / 纯文本 / BOM / CRLF / 畸形时间码）、五组规则、对齐不变量、折行与帧对齐、德语排版、CLI 退出码与 JSON 输出。

德语规则的边界写成了测试：版本号 `2.0.1` 不误报为小数点错误，复合词 `E-Mail-Programm` 不误报为破折号错误，`5mal` / `5min` 这类无法判定是否为单位的写法不报——宁可漏报也不误报。

## 目录

```
sublint/
  parse.py     SRT / WebVTT / 纯文本转写 → Cue 列表（不做猜测性修复）
  rules.py     规则层：time / text / consis / align + 报告
  build.py     折行、帧对齐、最小间隔、SRT/VTT 序列化
  glossary.py  术语表与参考译文加载
  de.py        德语排版规则（引号 / 数字格式 / 空格 / 破折号 / Unicode 归一化）
  cli.py       命令行入口
tests/         144 项 unittest
examples/      演示用字幕、术语表、参考译文、转写清单、德语样例（数据均为虚构）
```

## 许可

Apache-2.0，见 [LICENSE](LICENSE)。
