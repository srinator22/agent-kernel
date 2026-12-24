"""Tests for check.py of the writing-for-people skill (docs/library/skills/writing-for-people/).

The checker lives in the skill folder, so it is imported by path. Characters the repository's style scan forbids
(long dashes, curly apostrophes) are built with chr().
Run: python -I -B -m unittest discover -s docs/library/tools/tests -t docs/library/tools/tests -p test_writing_check.py
"""

import importlib.util
import os
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
CHECK = os.path.normpath(os.path.join(HERE, "..", "..", "skills", "writing-for-people", "check.py"))
spec = importlib.util.spec_from_file_location("writing_check", CHECK)
wc = importlib.util.module_from_spec(spec)
spec.loader.exec_module(wc)

CURLY = chr(0x2019)
EN_DASH = chr(0x2013)
EM_DASH = chr(0x2014)
EMOJI = chr(0x1F600)


def names(text, kind, words=()):
    return [hit.name for hit in wc.check(text, kind, words)]


# (text, kind, rule that must fire). Every rule in the checker has at least one row.
FLAGGED = [
    ("Sales rose, highlighting our strength.", "report", "-ing tail"),
    ("It's not a lamp, it's a lifestyle.", "copy", "not X but Y"),
    ("It is more than just a lamp.", "copy", "not X but Y"),
    (f"A long {EM_DASH} dash", "doc", "long dash"),
    (f"Pages 3{EN_DASH}5", "doc", "long dash"),
    (f"Well done {EMOJI}", "own", "emoji"),
    ("I hope this helps.", "own", "chat leftover"),
    ("Dear [your name],", "own", "placeholder"),
    ("We delve into it.", "doc", "model word"),
    ("A sleek lamp.", "copy", "praise word"),
    ("It's worth noting that rain is due.", "doc", "warm-up"),
    ("In conclusion, it rained.", "doc", "empty closer"),
    ("The box serves as a seat.", "doc", "stand-in verb"),
    ("There were various delays.", "doc", "vague amount"),
    ("The verdict is open.", "chat", "private shorthand"),
    ("See A12_frame for it.", "chat", "private shorthand"),
    ("As this is your responsibility, reply.", "own", "defensive line"),
    ("If I have missed anything, reply.", "own", "invites a reply"),
    ("The lamp no longer hums.", "copy", "history"),
    ("1. Soak it.\nDo not use a brush.", "sheet", "late warning"),
    ("It bends a little more than we allow.", "chat", "size hidden"),
    ("Moreover, it rained.", "doc", "transition"),
    ("## Parts\nSam to send it.", "own", "formatting"),
    ("One **bold** word.", "own", "formatting"),
    ("**One** and **two**.", "chat", "formatting"),
    ("- a\n" * 6, "chat", "formatting"),
    ("word " * 76, "slide", "length"),
]


class Rules(unittest.TestCase):
    def test_flagged(self):
        for text, kind, name in FLAGGED:
            with self.subTest(text=ascii(text), kind=kind):
                self.assertIn(name, names(text, kind))

    def test_every_rule_has_a_flagged_case(self):
        self.assertEqual({rule.name for rule in wc.RULES} - {name for _, _, name in FLAGGED}, set())

    def test_not_flagged(self):
        cases = [
            ("The parcel took more than a week.", "own", "not X but Y"),
            ("Hey Sam, the screws are 30 mm but the boards are 35 mm.\n\nThanks", "own", "formatting"),
            ("Do not use a brush.\n1. Soak it.", "sheet", "late warning"),
            ("1. Soak it.\n## Drying\nDo not use a brush.", "sheet", "late warning"),
            ("The verdict is open.", "report", "private shorthand"),
            ("`leverage` is a flag", "doc", "model word"),
            ("The shed floor is 2.4 m by 1.8 m.", "copy", "praise word"),
        ]
        for text, kind, name in cases:
            with self.subTest(text=text, kind=kind):
                self.assertNotIn(name, names(text, kind))

    def test_clean_line_has_no_hits(self):
        self.assertEqual(names("The pool reopens on 3 May.", "chat"), [])

    def test_empty_text_has_no_hits_in_any_kind(self):
        for kind in wc.KINDS:
            self.assertEqual(names("", kind), [], kind)

    def test_long_sentence_limit_depends_on_the_kind(self):
        text = "word " * 24 + "end."
        self.assertIn("long sentence", names(text, "sheet"))
        self.assertNotIn("long sentence", names(text, "supplier"))
        self.assertIn("long sentence", names("word " * 31, "doc"))

    def test_line_numbers_are_reported(self):
        self.assertEqual([h.line for h in wc.check("Fine.\n\nMoreover, it rained.", "doc")], [3])


class Fixes(unittest.TestCase):
    def test_curly_apostrophes_count_as_straight_ones(self):
        cases = [
            ("It's worth noting that rain is due.", "doc", "warm-up"),
            ("You're absolutely right.", "chat", "chat leftover"),
            ("It's not a lamp, it's a lifestyle.", "copy", "not X but Y"),
            ("It isn't a lamp. It's a lifestyle.", "copy", "not X but Y"),
            ("1. Soak it.\nDon't use a brush.", "sheet", "late warning"),
            ("If I've missed anything, reply.", "own", "invites a reply"),
        ]
        for text, kind, name in cases:
            with self.subTest(text=text):
                self.assertIn(name, names(text, kind))
                self.assertIn(name, names(text.replace("'", CURLY), kind))

    def test_markdown_links_are_not_placeholders(self):
        for text in (
            "See [name](https://example.org/a).",
            "See [company page](pages/about.md) first.",
            "See ![product photo](a.png).",
            "See [date](https://example.org/a_(b)).",
        ):
            with self.subTest(text=text):
                self.assertEqual(names(text, "doc"), [])

    def test_real_placeholders_are_still_found(self):
        for text in ("Dear [name],", "Dear [your name] (see [date](a.md))", "Price: TBD"):
            with self.subTest(text=text):
                self.assertEqual(names(text, "doc"), ["placeholder"])

    def test_link_text_is_still_checked(self):
        self.assertIn("praise word", names("See [a sleek lamp](a.md).", "doc"))

    def test_link_target_is_not_checked(self):
        self.assertEqual(names("See [the lamp](robust/premium.md).", "doc"), [])


class Skipped(unittest.TestCase):
    def test_code_blocks_are_skipped(self):
        self.assertEqual(names("```\n# leverage\nI hope this helps **x**\n```\nDone.", "own"), [])

    def test_text_after_a_code_block_is_checked(self):
        self.assertEqual(names("```\nleverage\n```\nMoreover, it rained.", "doc"), ["transition"])

    def test_table_rows_are_skipped(self):
        long_cell = "word " * 40
        text = f"| Robust | Use |\n|---|---|\n| It serves as a lid | {long_cell}|"
        self.assertEqual(names(text, "doc"), [])

    def test_long_dash_and_emoji_are_found_in_a_table(self):
        self.assertEqual(names(f"| a {EM_DASH} b | {EMOJI} |", "doc"), ["long dash", "emoji"])


class ExtraWords(unittest.TestCase):
    def test_words_are_flagged_only_when_given(self):
        text = "The Flux Plate is ready."
        self.assertEqual(names(text, "chat"), [])
        self.assertEqual(names(text, "chat", ["flux plate"]), ["private shorthand"])

    def test_words_match_whole_and_literally(self):
        self.assertEqual(names("The fluxes are fine.", "chat", ["flux"]), [])
        self.assertEqual(names("The axb is fine.", "chat", ["a.b"]), [])
        self.assertEqual(names("The c++ part is fine.", "chat", ["c++"]), ["private shorthand"])

    def test_words_apply_to_the_same_kinds_as_the_rule(self):
        self.assertEqual(names("The flux is fine.", "report", ["flux"]), [])


class CommandLine(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)

    def put(self, name, data):
        path = os.path.join(self.tmp.name, name)
        with open(path, "wb") as f:
            f.write(data if isinstance(data, bytes) else data.encode("utf-8"))
        return path

    def run_check(self, *args):
        return subprocess.run(
            [sys.executable, "-I", "-B", CHECK, *args], capture_output=True, encoding="utf-8", timeout=60
        )

    def test_no_high_hit_exits_0_and_lists_the_rest(self):
        r = self.run_check("--kind", "doc", self.put("a.md", "Moreover, it rained."))
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("LOW  line 1: transition: Moreover,", r.stdout)
        self.assertIn("1 places to look at", r.stdout)

    def test_high_hit_exits_1_and_comes_first(self):
        r = self.run_check("--kind", "doc", self.put("a.md", f"Moreover, it rained.\nA {EM_DASH} b"))
        self.assertEqual(r.returncode, 1, r.stderr)
        self.assertTrue(r.stdout.startswith("HIGH line 2: long dash"), r.stdout)

    def test_empty_file_exits_0_and_says_so(self):
        r = self.run_check("--kind", "doc", self.put("a.md", ""))
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("0 places to look at", r.stdout)
        self.assertIn("empty", r.stderr)

    def test_byte_order_mark_does_not_hide_a_first_line_rule(self):
        r = self.run_check("--kind", "doc", self.put("a.md", b"\xef\xbb\xbfMoreover, it rained."))
        self.assertIn("transition", r.stdout)

    def test_could_not_run_exits_2(self):
        good = self.put("a.md", "Fine.")
        cases = {
            "missing file": ("--kind", "doc", os.path.join(self.tmp.name, "none.md")),
            "a folder": ("--kind", "doc", self.tmp.name),
            "not UTF-8": ("--kind", "doc", self.put("b.md", b"caf\xe9")),
            "bad kind": ("--kind", "poem", good),
            "no kind": (good,),
            "no file": ("--kind", "doc"),
            "missing words file": ("--kind", "chat", "--words", os.path.join(self.tmp.name, "none.txt"), good),
        }
        for label, args in cases.items():
            with self.subTest(label):
                r = self.run_check(*args)
                self.assertEqual(r.returncode, 2, r.stdout + r.stderr)
                self.assertTrue(r.stderr.strip())
                self.assertNotIn("Traceback", r.stderr)

    def test_words_file(self):
        words = self.put("words.txt", "# our own names\n\nflux plate\n")
        text = self.put("a.md", "The flux plate and our own names.")
        r = self.run_check("--kind", "chat", "--words", words, text)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("private shorthand: flux plate", r.stdout)
        self.assertIn("1 places to look at", r.stdout)

    def test_help(self):
        r = self.run_check("--help")
        self.assertEqual(r.returncode, 0)
        self.assertIn("--words", r.stdout)


if __name__ == "__main__":
    unittest.main()
