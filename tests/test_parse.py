import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from sublint import parse as P


class TestSRT(unittest.TestCase):
    def test_basic(self):
        cues = P.parse_srt("1\n00:00:01,000 --> 00:00:02,500\nHello\n\n2\n00:00:03,000 --> 00:00:04,000\nWorld\n")
        self.assertEqual(len(cues), 2)
        self.assertEqual(cues[0].start_ms, 1000)
        self.assertEqual(cues[0].end_ms, 2500)
        self.assertEqual(cues[0].text, "Hello")
        self.assertEqual(cues[1].label, "2")

    def test_multiline_text(self):
        cues = P.parse_srt("1\n00:00:01,000 --> 00:00:02,000\nline one\nline two\n")
        self.assertEqual(cues[0].lines, ["line one", "line two"])

    def test_bom_and_crlf(self):
        cues = P.parse_srt("\ufeff1\r\n00:00:01,000 --> 00:00:02,000\r\nHi\r\n")
        self.assertEqual(len(cues), 1)
        self.assertEqual(cues[0].text, "Hi")

    def test_malformed_timecode_kept_not_fixed(self):
        cues = P.parse_srt("1\n00:00:01,000 -> 00:00:02,000\nHi\n")
        self.assertEqual(len(cues), 1)
        self.assertTrue(cues[0].timecode_error)
        self.assertIsNone(cues[0].start_ms)

    def test_short_timecode_form(self):
        cues = P.parse_srt("1\n01:02,500 --> 01:04,000\nHi\n")
        self.assertEqual(cues[0].start_ms, 62500)
        self.assertEqual(cues[0].end_ms, 64000)

    def test_dot_separator(self):
        cues = P.parse_srt("1\n00:00:01.250 --> 00:00:02.000\nHi\n")
        self.assertEqual(cues[0].start_ms, 1250)

    def test_missing_label(self):
        cues = P.parse_srt("00:00:01,000 --> 00:00:02,000\nHi\n")
        self.assertEqual(cues[0].label, "")
        self.assertEqual(cues[0].text, "Hi")

    def test_block_without_timecode_becomes_text(self):
        cues = P.parse_srt("just a plain line\n")
        self.assertEqual(len(cues), 1)
        self.assertFalse(cues[0].timed)

    def test_fmt_ms(self):
        self.assertEqual(P.fmt_ms(3723004), "01:02:03,004")
        self.assertEqual(P.fmt_ms(0), "00:00:00,000")
        self.assertEqual(P.fmt_ms(None), "-")

    def test_duration(self):
        cues = P.parse_srt("1\n00:00:01,000 --> 00:00:03,000\nHi\n")
        self.assertEqual(cues[0].duration_ms, 2000)


class TestVTT(unittest.TestCase):
    def test_basic(self):
        cues = P.parse_vtt("WEBVTT\n\n1\n00:00:01.000 --> 00:00:02.000\nHello\n")
        self.assertEqual(len(cues), 1)
        self.assertEqual(cues[0].start_ms, 1000)
        self.assertEqual(cues[0].text, "Hello")

    def test_note_and_style_skipped(self):
        cues = P.parse_vtt("WEBVTT\n\nNOTE this is a note\n\nSTYLE\n::cue {}\n\n00:00:01.000 --> 00:00:02.000\nHi\n")
        self.assertEqual(len(cues), 1)
        self.assertEqual(cues[0].text, "Hi")

    def test_cue_identifier(self):
        cues = P.parse_vtt("WEBVTT\n\nintro\n00:00:01.000 --> 00:00:02.000\nHi\n")
        self.assertEqual(cues[0].label, "intro")


class TestTranscript(unittest.TestCase):
    def test_one_line_one_cue(self):
        cues = P.parse_transcript("first line\n\nsecond line\n")
        self.assertEqual(len(cues), 2)
        self.assertEqual(cues[1].text, "second line")
        self.assertFalse(cues[0].timed)

    def test_lineno_recorded(self):
        cues = P.parse_transcript("a\n\nb\n")
        self.assertEqual(cues[1].lineno, 3)


class TestAuto(unittest.TestCase):
    def test_detects_srt(self):
        self.assertEqual(len(P.parse("1\n00:00:01,000 --> 00:00:02,000\nHi\n")), 1)

    def test_detects_vtt(self):
        cues = P.parse("WEBVTT\n\n00:00:01.000 --> 00:00:02.000\nHi\n")
        self.assertEqual(len(cues), 1)
        self.assertTrue(cues[0].timed)

    def test_falls_back_to_transcript(self):
        cues = P.parse("hello\nworld\n")
        self.assertEqual(len(cues), 2)
        self.assertFalse(cues[0].timed)

    def test_empty_input(self):
        self.assertEqual(P.parse(""), [])


if __name__ == "__main__":
    unittest.main()
