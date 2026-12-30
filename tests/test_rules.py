import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from sublint import parse as P
from sublint import rules as R


def mk(text, start=0, end=2000, label="1", lines=None):
    return P.Cue(index=1, label=label, start_ms=start, end_ms=end,
                 lines=lines if lines is not None else [text])


def rules_of(findings):
    return [f.rule for f in findings]


class TestTimeRules(unittest.TestCase):
    def test_clean_cue_no_findings(self):
        self.assertEqual(R.check([mk("Hello", 0, 2000)], enabled=["time"]), [])

    def test_reversed_time(self):
        fs = R.check([mk("Hi", 2000, 1000)], enabled=["time"])
        self.assertIn("time.reversed", rules_of(fs))

    def test_zero_duration_is_reversed(self):
        fs = R.check([mk("Hi", 1000, 1000)], enabled=["time"])
        self.assertIn("time.reversed", rules_of(fs))

    def test_too_short(self):
        fs = R.check([mk("Hi", 0, 300)], enabled=["time"])
        self.assertIn("time.too_short", rules_of(fs))

    def test_too_long(self):
        fs = R.check([mk("Hi", 0, 9000)], enabled=["time"])
        self.assertIn("time.too_long", rules_of(fs))

    def test_overlap(self):
        a = P.Cue(1, "1", 0, 2000, ["a"])
        b = P.Cue(2, "2", 1500, 3000, ["b"])
        fs = R.check([a, b], enabled=["time"])
        self.assertIn("time.overlap", rules_of(fs))

    def test_gap_too_small(self):
        a = P.Cue(1, "1", 0, 2000, ["a"])
        b = P.Cue(2, "2", 2010, 3000, ["b"])
        fs = R.check([a, b], enabled=["time"])
        self.assertIn("time.gap_too_small", rules_of(fs))

    def test_out_of_order(self):
        a = P.Cue(1, "1", 5000, 6000, ["a"])
        b = P.Cue(2, "2", 1000, 2000, ["b"])
        fs = R.check([a, b], enabled=["time"])
        self.assertIn("time.out_of_order", rules_of(fs))

    def test_off_frame(self):
        fs = R.check([mk("Hi", 1010, 2010)], limits={"frame_ms": 40}, enabled=["time"])
        self.assertIn("time.off_frame", rules_of(fs))

    def test_on_frame_ok(self):
        fs = R.check([mk("Hi", 1000, 2000)], limits={"frame_ms": 40}, enabled=["time"])
        self.assertEqual(fs, [])

    def test_malformed_reported(self):
        c = P.Cue(1, "1", None, None, ["Hi"], timecode_error="00:00:01,000 -> 00:00:02,000")
        fs = R.check([c], enabled=["time"])
        self.assertIn("time.malformed", rules_of(fs))

    def test_untimed_cue_skipped_by_time_rules(self):
        fs = R.check([P.Cue(1, "", None, None, ["plain"])], enabled=["time"])
        self.assertEqual(fs, [])


class TestTextRules(unittest.TestCase):
    def test_line_too_long_latin(self):
        fs = R.check([mk("x" * 50)], enabled=["text"])
        self.assertIn("text.line_too_long", rules_of(fs))

    def test_line_width_counts_cjk_as_two(self):
        # 25 个汉字 = 宽度 50 > 42
        fs = R.check([mk("字" * 25)], enabled=["text"])
        self.assertIn("text.line_too_long", rules_of(fs))

    def test_cjk_within_limit_ok(self):
        fs = R.check([mk("字" * 20)], enabled=["text"])
        self.assertNotIn("text.line_too_long", rules_of(fs))

    def test_too_many_lines(self):
        fs = R.check([mk("", lines=["a", "b", "c"])], enabled=["text"])
        self.assertIn("text.too_many_lines", rules_of(fs))

    def test_edge_space(self):
        fs = R.check([mk("", lines=[" hi "])], enabled=["text"])
        self.assertIn("text.edge_space", rules_of(fs))

    def test_multi_space(self):
        fs = R.check([mk("", lines=["a  b"])], enabled=["text"])
        self.assertIn("text.multi_space", rules_of(fs))

    def test_invisible_char(self):
        fs = R.check([mk("", lines=["a\u200bb"])], enabled=["text"])
        self.assertIn("text.invisible_char", rules_of(fs))
        self.assertTrue(any("U+200B" in f.message for f in fs))

    def test_nbsp_detected(self):
        fs = R.check([mk("", lines=["a\u00a0b"])], enabled=["text"])
        self.assertIn("text.invisible_char", rules_of(fs))

    def test_trailing_punct(self):
        fs = R.check([mk("", lines=["hello."])], enabled=["text"])
        self.assertIn("text.trailing_punct", rules_of(fs))

    def test_cps_too_high(self):
        # 40 个字符 / 1 秒 = 40 cps > 17
        fs = R.check([mk("a" * 40, 0, 1000)], enabled=["text"])
        self.assertIn("text.cps_too_high", rules_of(fs))

    def test_cps_cjk_limit_used_for_cjk(self):
        # 12 个汉字 / 1 秒 = 12 cps，汉字上限 9 → 触发
        fs = R.check([mk("字" * 12, 0, 1000)], enabled=["text"])
        self.assertIn("text.cps_too_high", rules_of(fs))

    def test_cps_ok_when_long_enough(self):
        fs = R.check([mk("a" * 20, 0, 3000)], enabled=["text"])
        self.assertNotIn("text.cps_too_high", rules_of(fs))

    def test_residual_tag(self):
        fs = R.check([mk("", lines=["<v Speaker>hi"])], enabled=["text"])
        self.assertIn("text.residual_tag", rules_of(fs))

    def test_empty_cue(self):
        fs = R.check([P.Cue(1, "1", 0, 1000, [])], enabled=["text", "consis"])
        self.assertIn("consis.empty", rules_of(fs))


class TestConsisRules(unittest.TestCase):
    def test_duplicate(self):
        a = P.Cue(1, "1", 0, 1000, ["same line"])
        b = P.Cue(2, "2", 2000, 3000, ["same line"])
        fs = R.check([a, b], enabled=["consis"])
        self.assertIn("consis.duplicate", rules_of(fs))

    def test_duplicate_ignores_case_and_space(self):
        a = P.Cue(1, "1", 0, 1000, ["Same Line"])
        b = P.Cue(2, "2", 2000, 3000, ["same  line"])
        fs = R.check([a, b], enabled=["consis"])
        self.assertIn("consis.duplicate", rules_of(fs))

    def test_term_consistency(self):
        gl = {"terms": {"AI": "人工智能"}, "forbidden": {}}
        fs = R.check([mk("This AI is fast")], enabled=["consis"], glossary=gl)
        self.assertIn("consis.term", rules_of(fs))

    def test_term_ok_when_approved_present(self):
        gl = {"terms": {"AI": "人工智能"}, "forbidden": {}}
        fs = R.check([mk("This 人工智能 is fast")], enabled=["consis"], glossary=gl)
        self.assertNotIn("consis.term", rules_of(fs))

    def test_forbidden_term(self):
        gl = {"terms": {}, "forbidden": {"APP": "应写全称「应用」"}}
        fs = R.check([mk("下载 APP")], enabled=["consis"], glossary=gl)
        self.assertIn("consis.forbidden", rules_of(fs))


class TestAlignRules(unittest.TestCase):
    def test_number_mismatch(self):
        fs = R.check([mk("一共 3 个")], enabled=["align"], reference=["一共 5 个"])
        self.assertIn("align.number", rules_of(fs))

    def test_number_match(self):
        fs = R.check([mk("一共 3 个")], enabled=["align"], reference=["一共 3 个"])
        self.assertEqual(fs, [])

    def test_number_order_does_not_matter(self):
        fs = R.check([mk("3 和 5")], enabled=["align"], reference=["5 和 3"])
        self.assertEqual(fs, [])

    def test_placeholder_mismatch(self):
        fs = R.check([mk("你好 {name}")], enabled=["align"], reference=["你好 {user}"])
        self.assertIn("align.placeholder", rules_of(fs))

    def test_placeholder_kept(self):
        fs = R.check([mk("你好 {name}")], enabled=["align"], reference=["您好 {name}"])
        self.assertEqual(fs, [])

    def test_omission(self):
        c = P.Cue(1, "1", 0, 1000, [""])
        fs = R.check([c], enabled=["align"], reference=["有内容"])
        self.assertIn("align.omission", rules_of(fs))

    def test_count_mismatch(self):
        fs = R.check([mk("a")], enabled=["align"], reference=["a", "b"])
        self.assertIn("align.count_mismatch", rules_of(fs))

    def test_no_reference_means_no_align_rules(self):
        fs = R.check([mk("一共 3 个")], enabled=["align"], reference=None)
        self.assertEqual(fs, [])


class TestEngine(unittest.TestCase):
    def test_enabled_filter(self):
        c = mk("", lines=["x" * 50], start=0, end=300)
        fs = R.check(c and [c], enabled=["time"])
        self.assertTrue(all(f.rule.startswith("time.") for f in fs))

    def test_only_one_group(self):
        cues = [mk("", lines=["x" * 50], start=0, end=300)]
        fs = R.check(cues, enabled=["text"])
        self.assertTrue(all(f.rule.startswith("text.") or f.rule.startswith("consis.") for f in fs))

    def test_severity_sort(self):
        a = P.Cue(1, "1", 0, 2000, ["x" * 50])
        b = P.Cue(2, "2", 1000, 3000, ["ok"])
        fs = R.check([a, b])
        sev = [f.severity for f in fs]
        self.assertEqual(sev, sorted(sev, key=lambda s: R.SEVERITY_ORDER[s]))

    def test_summarize(self):
        a = P.Cue(1, "1", 0, 2000, ["x" * 50])
        b = P.Cue(2, "2", 1000, 3000, ["ok"])
        s = R.summarize(R.check([a, b]))
        self.assertEqual(s["total"], s["error"] + s["warn"] + s["info"])
        self.assertIn("time.overlap", s["by_rule"])

    def test_report_text_contains_cue_and_rule(self):
        fs = R.check([mk("x" * 50)])
        txt = R.report_text([mk("x" * 50)], fs)
        self.assertIn("#1", txt)
        self.assertIn("text.line_too_long", txt)

    def test_custom_limit_overrides(self):
        fs = R.check([mk("x" * 50)], limits={"max_chars_per_line": 60}, enabled=["text"])
        self.assertNotIn("text.line_too_long", rules_of(fs))

    def test_finding_as_dict(self):
        f = R.Finding(1, "00:00:00,000 --> 00:00:01,000", "x.y", "error", "m", "t", "s")
        d = f.as_dict()
        self.assertEqual(d["rule"], "x.y")
        self.assertEqual(d["severity"], "error")

    def test_helpers(self):
        self.assertEqual(R.display_width("ab"), 2)
        self.assertEqual(R.display_width("汉字"), 4)
        self.assertEqual(R.char_count("a b\nc"), 3)
        self.assertEqual(R.numbers("3.5% 和 1,000"), ["3.5%", "1000"])
        self.assertEqual(R.placeholders("hi {name}"), ["{name}"])


if __name__ == "__main__":
    unittest.main()
