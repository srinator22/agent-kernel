#!/usr/bin/env python3
"""Flags wording worth a second look in a text that another person will read.

Purpose: a tripwire for step 7 of the writing-for-people skill. A hit means look at the line. A clean run proves
nothing: the checker cannot see an empty, wrong or cryptic text.

Usage: python -I check.py --kind KIND [--words FILE] FILE

Inputs: FILE, a UTF-8 text or Markdown file. KIND, the recipe in kinds.md the text follows; some rules and the
sentence limit depend on it. --words FILE, optional: a project's own shorthand, one word or phrase per line (blank
lines and lines starting with # are ignored), matched whole and in any case for the kinds chat, own, slide and sheet.
Outputs: one line per hit on stdout (severity, line number, rule, matched text), HIGH first, then a count. Line 0
means the whole text.
Exit codes: 0 no HIGH hit, 1 at least one HIGH hit, 2 could not run (unreadable file, bad kind, bad arguments).
Dependencies: Python 3 standard library only.
Assumptions: English text. A sentence is judged within one line, so a sentence wrapped over several lines is not
measured as a whole. Fenced code, inline code, link targets and URLs are not text and are skipped. Table rows are
skipped too, except for the long dash and emoji rules.
Validation source: the rules come from the research note named in sources.md and from owner preference; the cases
are in docs/library/tools/tests/test_writing_check.py of the template repository.
"""

from __future__ import annotations

import argparse
import re
import sys
from typing import NamedTuple

KINDS = ("own", "chat", "sheet", "supplier", "client", "report", "slide", "copy", "doc")
SEVERITIES = ("HIGH", "MED", "LOW")
DEFAULT_SENTENCE_LIMIT = 30
SENTENCE_LIMIT = {"sheet": 18, "slide": 20, "supplier": 25}
SLIDE_WORD_LIMIT = 75
SHORT_REPLY_WORDS = 250
BULLET_LIMIT = 5
SHORTHAND = "private shorthand"
SHORTHAND_KINDS = ("chat", "own", "slide", "sheet")


class Rule(NamedTuple):
    severity: str
    name: str
    pattern: re.Pattern[str]
    kinds: tuple[str, ...] = KINDS
    in_tables: bool = False


class Hit(NamedTuple):
    severity: str
    line: int
    name: str
    found: str


def any_case(pattern: str) -> re.Pattern[str]:
    return re.compile(pattern, re.IGNORECASE)


# Patterns are written with straight apostrophes; plain_text() turns curly ones into straight ones first.
RULES = (
    Rule("HIGH", "long dash", re.compile("[\\u2013\\u2014]"), in_tables=True),
    Rule("HIGH", "emoji", re.compile("[\\U0001F300-\\U0001FAFF\\u2600-\\u27BF]"), in_tables=True),
    Rule(
        "HIGH",
        "chat leftover",
        any_case(
            r"\b(I hope this helps|hope this finds you|let me know if you('d| would) like|certainly!|great question"
            r"|you('| a)re absolutely right|as an AI|feel free to|do not hesitate|don't hesitate)"
        ),
    ),
    Rule(
        "HIGH",
        "placeholder",
        any_case(r"\[(insert|your|company|name|date|product)[^\]]*\]|\bXX+\b|\bTBD\b"),
    ),
    Rule(
        "HIGH",
        "not X but Y",
        any_case(
            r"\bnot (just|only|merely|simply)\b[^.?!]{0,80}\bbut\b"
            r"|\b(it|this|that)('s| is)( not|n't) [^.?!]{1,60}[,;:.] ?(it|this|that)('s| is)\b"
            r"|\bmore than just\b"
        ),
    ),
    Rule(
        "MED",
        "model word",
        any_case(
            r"\b(delv\w+|underscor\w+|showcas\w+|tapestry|testament|pivotal|crucial\w*|intricate\w*|meticulous\w*"
            r"|vibrant|foster\w*|leverag\w+|boasts?|realm|elevat\w+|unlock\w*|harness\w*|load-bearing|smoking gun"
            r"|deep dive)\b"
        ),
    ),
    Rule(
        "MED",
        "praise word",
        any_case(
            r"\b(seamless\w*|effortless\w*|sleek|premium|robust|innovative|cutting-edge|game.chang\w+|elegant\w*"
            r"|versatile|reimagined|revolutionary|comprehensive)\b"
        ),
    ),
    Rule(
        "MED",
        "warm-up",
        any_case(
            r"\b(it('s| is) (important|worth) (to note|noting)|in today's|here('s| is) the (thing|catch|kicker)"
            r"|the truth is|let's (dive|explore)|to be clear|put simply)\b"
        ),
    ),
    Rule("MED", "empty closer", any_case(r"\b(in conclusion|in summary|overall,|ultimately,|in short,)")),
    Rule(
        "MED",
        "-ing tail",
        any_case(
            r", (ensuring|highlighting|underscoring|emphasi[sz]ing|reflecting|showcasing|allowing|enabling|making it"
            r"|providing|offering|fostering|contributing)\b"
        ),
    ),
    Rule("MED", "stand-in verb", any_case(r"\b(serves|stands|acts|functions) as\b")),
    Rule(
        "MED",
        "vague amount",
        any_case(r"\b(various|numerous|a number of|significant(ly)?|a wide range of)\b"),
    ),
    # Case matters here: the second half finds record and file names such as A12_frame.
    Rule(
        "MED",
        SHORTHAND,
        re.compile(
            r"\b(verdict|gated?|landed|surfaced|wired|artifact|baseline)\b"
            r"|\b[A-Z]_?[A-Z]?\d{2,}\w*_\w+"
        ),
        SHORTHAND_KINDS,
    ),
    Rule(
        "MED",
        "defensive line",
        any_case(
            r"\b(as (previously|already) (stated|mentioned)|your responsibility|chosen by you|we take no"
            r"|for the record)\b"
        ),
        ("own", "supplier", "client"),
    ),
    Rule(
        "MED",
        "invites a reply",
        any_case(r"\b(if I('ve| have) missed|let me know if|happy to (discuss|help)|look forward to)\b"),
        ("own",),
    ),
    Rule(
        "MED",
        "history",
        any_case(r"\b(now features|new and improved|no longer|has been updated|instead of the (old|previous))\b"),
        ("client", "copy", "doc", "slide"),
    ),
    # Only used after the first numbered step of a section; see check().
    Rule(
        "MED",
        "late warning",
        re.compile(r"^\s*(\d+\.|-)?\s*(Do not|Never|Don't|Warning)\b"),
        ("sheet",),
    ),
    Rule(
        "MED",
        "size hidden",
        any_case(
            r"\b(a (little|bit) (more|over|less|under|above|below)|slightly (more|over|above|less)"
            r"|well (within|above|below)|good margin|plenty of)\b"
        ),
        ("chat", "slide", "report", "supplier"),
    ),
    Rule("LOW", "transition", any_case(r"^(Additionally|Moreover|Furthermore|Notably|Consequently),")),
)

CURLY_APOSTROPHES = re.compile("[\\u2018\\u2019]")
INLINE_CODE = re.compile(r"`[^`]*`")
# [text](target) and ![text](target); the target may hold one level of brackets.
MARKDOWN_LINK = re.compile(r"!?\[([^\]]*)\]\((?:[^()]|\([^()]*\))*\)")
URL = re.compile(r"https?://\S+")
STEP = re.compile(r"\s*\d+\.")
LINE_MARKER = re.compile(r"^\s*([-*#>]+|\d+\.)\s*")
SENTENCE_END = re.compile(r"(?<=[.?!])\**\s+")
HEADING = re.compile(r"^#{1,6} |^\*\*[^*]+\*\*$", re.MULTILINE)
BOLD = re.compile(r"\*\*[^*]+\*\*")
BULLET = re.compile(r"^\s*[-*] ", re.MULTILINE)


def plain_text(line: str) -> str:
    """The words a reader sees: no inline code, link targets or URLs, and straight apostrophes."""
    line = INLINE_CODE.sub(" ", line)
    line = MARKDOWN_LINK.sub(r"\1", line)
    line = URL.sub(" ", line)
    return CURLY_APOSTROPHES.sub("'", line)


def lines_outside_code(text: str) -> list[tuple[int, str]]:
    """(line number, line) for every line that is not in a fenced code block."""
    kept, in_code = [], False
    for number, line in enumerate(text.splitlines(), 1):
        if line.strip().startswith("```"):
            in_code = not in_code
        elif not in_code:
            kept.append((number, line))
    return kept


def shorthand_rule(words: list[str]) -> Rule:
    """A rule for a project's own words, whole-word and literal."""
    joined = "|".join(re.escape(word) for word in words)
    return Rule("MED", SHORTHAND, any_case(rf"(?<!\w)({joined})(?!\w)"), SHORTHAND_KINDS)


def long_sentences(plain: str, number: int, limit: int) -> list[Hit]:
    hits = []
    for sentence in SENTENCE_END.split(LINE_MARKER.sub("", plain)):
        count = len(sentence.split())
        if count > limit:
            hits.append(Hit("LOW", number, "long sentence", f"{count} words: {sentence[:50]}..."))
    return hits


def whole_text_hits(text: str, kind: str) -> list[Hit]:
    """Formatting and length, which belong to the text and not to one line."""
    words = len(text.split())
    headings = len(HEADING.findall(text))
    bold = len(BOLD.findall(text))
    bullets = len(BULLET.findall(text))
    hits = []
    if kind == "own" and (headings or bold):
        hits.append(Hit("HIGH", 0, "formatting", f"{headings} headings, {bold} bold in a text the owner sends"))
    if kind == "chat" and (headings or bold > 1) and words < SHORT_REPLY_WORDS:
        hits.append(Hit("MED", 0, "formatting", f"{headings} headings, {bold} bold in a short reply"))
    if kind in ("chat", "copy") and bullets > BULLET_LIMIT:
        hits.append(Hit("MED", 0, "formatting", f"{bullets} bullets"))
    if kind == "slide" and words > SLIDE_WORD_LIMIT:
        hits.append(Hit("MED", 0, "length", f"{words} words on one slide"))
    return hits


def check(text: str, kind: str, words: list[str] | tuple[str, ...] = ()) -> list[Hit]:
    """Every hit in reading order, whole-text hits last."""
    rules = [rule for rule in RULES if kind in rule.kinds]
    if words and kind in SHORTHAND_KINDS:
        rules.append(shorthand_rule(list(words)))
    limit = SENTENCE_LIMIT.get(kind, DEFAULT_SENTENCE_LIMIT)
    lines = lines_outside_code(text)
    hits: list[Hit] = []
    steps_started = False
    for number, line in lines:
        plain = plain_text(line)
        in_table = line.lstrip().startswith("|")
        for rule in rules:
            if in_table and not rule.in_tables:
                continue
            if rule.name == "late warning" and not steps_started:
                continue
            hits += [Hit(rule.severity, number, rule.name, m.group(0).strip()) for m in rule.pattern.finditer(plain)]
        if not in_table:
            hits += long_sentences(plain, number, limit)
        if line.startswith("#"):
            steps_started = False
        elif STEP.match(line):
            steps_started = True
    return hits + whole_text_hits("\n".join(line for _, line in lines), kind)


def read_words(path: str) -> list[str]:
    with open(path, encoding="utf-8-sig") as f:
        lines = [line.strip() for line in f]
    return [line for line in lines if line and not line.startswith("#")]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Flag wording worth a second look. A hit means look at the line; no hits proves nothing.",
        epilog="Exit 0: no HIGH hit. 1: a HIGH hit. 2: could not run.",
    )
    parser.add_argument("--kind", required=True, choices=KINDS, help="the recipe in kinds.md the text follows")
    parser.add_argument(
        "--words",
        metavar="FILE",
        help="your project's own shorthand, one word or phrase per line; flagged in the kinds "
        + ", ".join(SHORTHAND_KINDS),
    )
    parser.add_argument("file", help="UTF-8 text or Markdown file to check")
    args = parser.parse_args(argv)
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8")

    try:
        words = read_words(args.words) if args.words else []
        with open(args.file, encoding="utf-8-sig") as f:
            text = f.read()
    except (OSError, UnicodeDecodeError) as error:
        print(f"check.py: cannot read a file as UTF-8 text: {error}", file=sys.stderr)
        return 2
    if not text.strip():
        print(f"check.py: {args.file} is empty", file=sys.stderr)

    hits = sorted(check(text, args.kind, words), key=lambda hit: (SEVERITIES.index(hit.severity), hit.line))
    for hit in hits:
        print(f"{hit.severity:4} line {hit.line}: {hit.name}: {hit.found}")
    print(f"{len(hits)} places to look at")
    return 1 if any(hit.severity == "HIGH" for hit in hits) else 0


if __name__ == "__main__":
    sys.exit(main())
