import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from sublint import de
from sublint import parse as P
from sublint import rules as R


def cue(text):
    return [P.Cue(1, "1", 0, 2000, [text])]


def rules_of(text):
    return sorted({f.rule for f in de._de_rules(cue(text))})


class TestQuotes(unittest.TestCase):
    def test_german_quotes_ok(self):
        self.assertEqual(rules_of("Er sagte: \u201eHallo\u201c"), [])

    def test_german_angle_quotes_ok(self):
        self.assertEqual(rules_of("Er sagte: \u00bbHallo\u00ab"), [])

    def test_straight_double_quote(self):
        self.assertIn("de.quote_style", rules_of('Er sagte: "Hallo"'))

    def test_straight_single_quote(self):
        self.assertIn("de.quote_style", rules_of("Er sagte: 'Hallo'"))

    def test_english_curly_pair(self):
        self.assertIn("de.quote_style", rules_of("Er sagte: \u201cHallo\u201d"))

    def test_english_pair_does_not_also_report_unbalanced(self):
        self.assertNotIn("de.quote_unbalanced", rules_of("Er sagte: \u201cHallo\u201d"))

    def test_unbalanced_open(self):
        self.assertIn("de.quote_unbalanced", rules_of("Er sagte: \u201eHallo"))

    def test_unbalanced_close(self):
        self.assertIn("de.quote_unbalanced", rules_of("Er sagte: Hallo\u201c"))

    def test_unbalanced_angle(self):
        self.assertIn("de.quote_unbalanced", rules_of("Er sagte: \u00bbHallo"))

    def test_no_quotes_at_all(self):
        self.assertEqual(rules_of("Guten Morgen zusammen"), [])


class TestNumbers(unittest.TestCase):
    def test_german_decimal_comma_ok(self):
        self.assertEqual(rules_of("Der Wert ist 3,5 Meter"), [])

    def test_german_thousand_dot_ok(self):
        self.assertEqual(rules_of("Wir haben 1.000 Stück"), [])

    def test_english_decimal_point(self):
        self.assertIn("de.number_decimal", rules_of("Der Wert ist 3.5 Meter"))

    def test_decimal_with_trailing_period(self):
        self.assertIn("de.number_decimal", rules_of("Der Wert ist 3.5."))

    def test_version_number_not_flagged(self):
        self.assertEqual(rules_of("Version 2.0.1 ist da"), [])

    def test_english_thousand_comma(self):
        self.assertIn("de.number_thousand", rules_of("Wir haben 1,000 Stück"))

    def test_large_thousand_comma(self):
        self.assertIn("de.number_thousand", rules_of("Wir haben 1,234,567 Stück"))

    def test_two_digit_group_not_thousand(self):
        self.assertEqual(rules_of("Wir haben 1,23 Stück"), [])

    def test_suggest_replaces_dot_with_comma(self):
        f = [x for x in de._de_rules(cue("Der Wert ist 3.5 Meter"))
             if x.rule == "de.number_decimal"][0]
        self.assertIn("3,5", f.suggest)


class TestSpacing(unittest.TestCase):
    def test_unit_without_space(self):
        self.assertIn("de.unit_spacing", rules_of("Er lief 5km weit"))

    def test_unit_with_space_ok(self):
        self.assertEqual(rules_of("Er lief 5 km weit"), [])

    def test_eur_without_space(self):
        self.assertIn("de.unit_spacing", rules_of("Wir haben 12EUR bezahlt"))

    def test_percent_without_space(self):
        self.assertIn("de.percent_spacing", rules_of("Das sind 50% der Kosten"))

    def test_percent_with_space_ok(self):
        self.assertEqual(rules_of("Das sind 50 % der Kosten"), [])

    def test_word_continuing_after_unit_not_flagged(self):
        # 5mal / 5min 这类无法判定是否为单位的写法不报，宁可漏报也不误报
        self.assertNotIn("de.unit_spacing", rules_of("Wir haben 5mal gesprochen"))
        self.assertNotIn("de.unit_spacing", rules_of("Wir haben 5min gewartet"))

    def test_unit_at_end_of_line_flagged(self):
        self.assertIn("de.unit_spacing", rules_of("Das Paket wiegt 5kg"))

    def test_unit_suggest_has_space(self):
        f = [x for x in de._de_rules(cue("Er lief 5km weit"))
             if x.rule == "de.unit_spacing"][0]
        self.assertIn("5 km", f.suggest)

    def test_unit_captures_full_decimal_number(self):
        f = [x for x in de._de_rules(cue("Das Paket wiegt 2,5kg"))
             if x.rule == "de.unit_spacing"][0]
        self.assertIn("2,5kg", f.message)
        self.assertIn("2,5 kg", f.suggest)

    def test_percent_captures_full_number(self):
        f = [x for x in de._de_rules(cue("Wir haben 50% gesenkt"))
             if x.rule == "de.percent_spacing"][0]
        self.assertIn("50%", f.message)
        self.assertIn("50 %", f.suggest)

    def test_percent_suggest_is_closed(self):
        f = [x for x in de._de_rules(cue("Wir haben 50% gesenkt"))
             if x.rule == "de.percent_spacing"][0]
        self.assertTrue(f.suggest.endswith("」"))


class TestDash(unittest.TestCase):
    def test_hyphen_as_dash(self):
        self.assertIn("de.dash_style", rules_of("Das ist ein Test - und mehr"))

    def test_en_dash_ok(self):
        self.assertEqual(rules_of("Das ist ein Test \u2013 und mehr"), [])

    def test_hyphen_in_compound_ok(self):
        # 复合词里的连字符前后无空格，不该报
        self.assertEqual(rules_of("Das ist ein E-Mail-Programm"), [])


class TestUnicode(unittest.TestCase):
    def test_precomposed_umlaut_ok(self):
        self.assertEqual(rules_of("Äpfel und Öl und Übermut"), [])

    def test_combining_umlaut_flagged(self):
        self.assertIn("de.unicode_normalization", rules_of("a\u0308pfel"))

    def test_eszett_ok(self):
        self.assertEqual(rules_of("Straße und Maß"), [])

    def test_message_names_codepoint(self):
        f = de._de_rules(cue("a\u0308pfel"))[0]
        self.assertIn("U+0308", f.message)


class TestIntegration(unittest.TestCase):
    def test_not_enabled_without_lang(self):
        fs = R.check(cue("Er sagte: \"Hallo\""), enabled=["de"])
        self.assertEqual(fs, [])

    def test_enabled_with_lang_de(self):
        fs = R.check(cue("Er sagte: \"Hallo\""), enabled=["de"], lang="de")
        self.assertIn("de.quote_style", [f.rule for f in fs])

    def test_lang_de_at(self):
        fs = R.check(cue("Er sagte: \"Hallo\""), enabled=["de"], lang="de-AT")
        self.assertIn("de.quote_style", [f.rule for f in fs])

    def test_other_lang_not_enabled(self):
        fs = R.check(cue("Er sagte: \"Hallo\""), enabled=["de"], lang="fr")
        self.assertEqual(fs, [])

    def test_default_does_not_run_de_rules(self):
        fs = R.check(cue("Er sagte: \"Hallo\""))
        self.assertNotIn("de.quote_style", [f.rule for f in fs])

    def test_empty_cue_skipped(self):
        self.assertEqual(de._de_rules([P.Cue(1, "1", 0, 1000, [""])]), [])

    def test_findings_carry_cue_and_timecode(self):
        f = de._de_rules(cue('Er sagte: "Hallo"'))[0]
        self.assertEqual(f.cue, 1)
        self.assertIn("-->", f.timecode)


class TestCLI(unittest.TestCase):
    def setUp(self):
        import tempfile
        self.tmp = tempfile.mkdtemp()

    def _w(self, name, text):
        path = os.path.join(self.tmp, name)
        with open(path, "w", encoding="utf-8") as f:
            f.write(text)
        return path

    def test_cli_lang_de(self):
        from sublint.cli import main
        import json
        p = self._w("de.srt", "1\n00:00:01,000 --> 00:00:02,000\nEr sagte: \"Hallo\"\n")
        out = os.path.join(self.tmp, "r.json")
        main(["check", p, "--lang", "de", "--json", out])
        with open(out, encoding="utf-8") as f:
            data = json.load(f)
        self.assertIn("de.quote_style", [x["rule"] for x in data["findings"]])

    def test_cli_without_lang_has_no_de_rules(self):
        from sublint.cli import main
        import json
        p = self._w("de2.srt", "1\n00:00:01,000 --> 00:00:02,000\nEr sagte: \"Hallo\"\n")
        out = os.path.join(self.tmp, "r2.json")
        main(["check", p, "--json", out])
        with open(out, encoding="utf-8") as f:
            data = json.load(f)
        self.assertNotIn("de.quote_style", [x["rule"] for x in data["findings"]])


if __name__ == "__main__":
    unittest.main()
