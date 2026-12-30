import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from sublint import build as B
from sublint import parse as P
from sublint import rules as R
from sublint.glossary import load_glossary, load_reference


class TestSnap(unittest.TestCase):
    def test_nearest(self):
        self.assertEqual(B.snap(1010, 40), 1000)
        self.assertEqual(B.snap(1030, 40), 1040)

    def test_floor(self):
        self.assertEqual(B.snap(1039, 40, "floor"), 1000)

    def test_ceil(self):
        self.assertEqual(B.snap(1001, 40, "ceil"), 1040)

    def test_zero_frame_is_noop(self):
        self.assertEqual(B.snap(1234, 0), 1234)


class TestWrap(unittest.TestCase):
    def test_short_text_single_line(self):
        self.assertEqual(B.wrap("hello world"), ["hello world"])

    def test_latin_wraps_on_word(self):
        lines = B.wrap("aaa bbb ccc ddd eee fff ggg hhh iii jjj kkk lll", max_width=20)
        self.assertTrue(all(R.display_width(x) <= 20 for x in lines))

    def test_cjk_wraps_by_char(self):
        lines = B.wrap("字" * 30, max_width=20)
        self.assertTrue(all(R.display_width(x) <= 20 for x in lines))
        self.assertEqual("".join(lines), "字" * 30)

    def test_empty(self):
        self.assertEqual(B.wrap("   "), [])

    def test_normalizes_whitespace(self):
        self.assertEqual(B.wrap("a   b"), ["a b"])


class TestBuildCues(unittest.TestCase):
    def test_basic(self):
        cues = B.build_cues([("hello", 1000, 2000)])
        self.assertEqual(len(cues), 1)
        self.assertEqual(cues[0].start_ms, 1000)
        self.assertEqual(cues[0].text, "hello")

    def test_snaps_to_frame(self):
        cues = B.build_cues([("hello", 1010, 2010)], frame_ms=40)
        self.assertEqual(cues[0].start_ms % 40, 0)
        self.assertEqual(cues[0].end_ms % 40, 0)

    def test_pushes_start_after_previous_end(self):
        cues = B.build_cues([("a", 0, 2000), ("b", 1500, 3000)], frame_ms=0, min_gap_ms=40)
        self.assertGreaterEqual(cues[1].start_ms, cues[0].end_ms + 40)

    def test_fixes_zero_length(self):
        cues = B.build_cues([("a", 1000, 1000)], frame_ms=40)
        self.assertGreater(cues[0].end_ms, cues[0].start_ms)

    def test_output_passes_own_lint(self):
        segs = [("This is a fairly long sentence that needs wrapping somewhere", 0, 3000),
                ("短句", 3100, 4200)]
        cues = B.build_cues(segs, max_width=42, frame_ms=40, min_gap_ms=40)
        fs = R.check(cues, limits={"max_chars_per_line": 42, "frame_ms": 40, "min_gap_ms": 40},
                     enabled=["time", "text"])
        self.assertEqual([f for f in fs if f.severity == "error"], [])


class TestSerialize(unittest.TestCase):
    def test_srt_roundtrip(self):
        cues = B.build_cues([("hello", 1000, 2000), ("world", 2100, 3000)])
        srt = B.to_srt(cues)
        again = P.parse_srt(srt)
        self.assertEqual(len(again), 2)
        self.assertEqual(again[0].text, "hello")
        self.assertEqual(again[1].start_ms, cues[1].start_ms)

    def test_vtt_roundtrip(self):
        cues = B.build_cues([("hello", 1000, 2000)])
        vtt = B.to_vtt(cues)
        self.assertTrue(vtt.startswith("WEBVTT"))
        again = P.parse_vtt(vtt)
        self.assertEqual(again[0].text, "hello")
        self.assertEqual(again[0].start_ms, 1000)


class TestParseSegments(unittest.TestCase):
    def test_arrow_form(self):
        segs = B.parse_segments("00:00:01,000 --> 00:00:02,500  Hello there\n")
        self.assertEqual(segs, [("Hello there", 1000, 2500)])

    def test_seconds_form(self):
        segs = B.parse_segments("1.2-3.4  Hello\n")
        self.assertEqual(segs, [("Hello", 1200, 3400)])

    def test_skips_comments_and_blank(self):
        segs = B.parse_segments("# comment\n\n1.0-2.0  Hi\n")
        self.assertEqual(len(segs), 1)

    def test_ignores_line_without_text(self):
        self.assertEqual(B.parse_segments("00:00:01,000 --> 00:00:02,000\n"), [])


class TestGlossary(unittest.TestCase):
    def test_load(self):
        g = load_glossary("term,approved,note,forbidden\nAI,人工智能,统一译名,ai|AI技术\n")
        self.assertEqual(g["terms"]["AI"], "人工智能")
        self.assertIn("ai", g["forbidden"])

    def test_empty(self):
        g = load_glossary("")
        self.assertEqual(g["terms"], {})
        self.assertEqual(g["forbidden"], {})

    def test_reference(self):
        self.assertEqual(load_reference("a\n\nb\n"), ["a", "b"])


class TestCLI(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()

    def _w(self, name, text):
        path = os.path.join(self.tmp, name)
        with open(path, "w", encoding="utf-8") as f:
            f.write(text)
        return path

    def test_check_runs(self):
        from sublint.cli import main
        p = self._w("a.srt", "1\n00:00:01,000 --> 00:00:02,000\n" + "x" * 50 + "\n")
        self.assertEqual(main(["check", p]), 0)

    def test_check_strict_flags_error(self):
        from sublint.cli import main
        p = self._w("a.srt", "1\n00:00:02,000 --> 00:00:01,000\nhi\n")
        self.assertEqual(main(["check", p, "--strict"]), 1)

    def test_check_writes_json(self):
        from sublint.cli import main
        import json
        p = self._w("a.srt", "1\n00:00:01,000 --> 00:00:02,000\n" + "x" * 50 + "\n")
        out = os.path.join(self.tmp, "r.json")
        main(["check", p, "--json", out])
        with open(out, encoding="utf-8") as f:
            data = json.load(f)
        self.assertEqual(data["cues"], 1)
        self.assertGreater(data["summary"]["total"], 0)

    def test_check_only_group(self):
        from sublint.cli import main
        p = self._w("a.srt", "1\n00:00:01,000 --> 00:00:02,000\n" + "x" * 50 + "\n")
        out = os.path.join(self.tmp, "r2.json")
        main(["check", p, "--only", "time", "--json", out])
        import json
        with open(out, encoding="utf-8") as f:
            data = json.load(f)
        self.assertTrue(all(x["rule"].startswith("time.") for x in data["findings"]))

    def test_check_with_reference(self):
        from sublint.cli import main
        p = self._w("a.srt", "1\n00:00:01,000 --> 00:00:02,000\n一共 3 个\n")
        r = self._w("ref.txt", "一共 5 个\n")
        out = os.path.join(self.tmp, "r3.json")
        main(["check", p, "--reference", r, "--json", out])
        import json
        with open(out, encoding="utf-8") as f:
            data = json.load(f)
        self.assertIn("align.number", [x["rule"] for x in data["findings"]])

    def test_build_writes_srt(self):
        from sublint.cli import main
        p = self._w("seg.txt", "1.0-2.0  Hello world\n2.1-3.0  Second line\n")
        out = os.path.join(self.tmp, "o.srt")
        self.assertEqual(main(["build", p, "-o", out]), 0)
        with open(out, encoding="utf-8") as f:
            srt = f.read()
        self.assertIn("-->", srt)
        self.assertEqual(len(P.parse_srt(srt)), 2)

    def test_build_rejects_empty_input(self):
        from sublint.cli import main
        p = self._w("empty.txt", "nothing here\n")
        self.assertEqual(main(["build", p]), 2)

    def test_build_to_stdout(self):
        from sublint.cli import main
        import io
        import contextlib
        p = self._w("seg2.txt", "1.0-2.0  Hello world\n")
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            self.assertEqual(main(["build", p]), 0)
        self.assertIn("-->", buf.getvalue())

    def test_build_vtt_output(self):
        from sublint.cli import main
        p = self._w("seg3.txt", "1.0-2.0  Hello\n")
        out = os.path.join(self.tmp, "o.vtt")
        self.assertEqual(main(["build", p, "-o", out]), 0)
        with open(out, encoding="utf-8") as f:
            self.assertTrue(f.read().startswith("WEBVTT"))


if __name__ == "__main__":
    unittest.main()
