"""feedback.py - the UserPromptSubmit hook that logs the owner's own messages
with the situation they were sent in, so a dream can learn from them.

Purpose: scripts/feedback-log.sh runs this on every prompt. It appends one JSON
line per owner prompt to <main checkout>/.work/feedback/log.jsonl and prints at
most one context line (stdout becomes model context in Claude Code).
Inputs: the hook JSON on stdin (prompt, session_id, cwd, transcript_path); the
last 512 KB of the transcript; .work/TASK.md and the branch of this checkout.
Outputs: one log line with keys v, ts, session, branch, task, kind, text
(<= 2000), files (<= 5, newest first, repository-relative) and said (<= 300),
plus writing: true only when the message remarks on the quality of a text
(is_writing_remark, a guess beside the kind; the dream lists such lines);
the folder holds a .gitignore of "*". The hook never rotates the log (only
`dream.sh done` does, after committing its offset), so no line is lost.
kind is a guess by word lists (classify), labelled as a guess in the context line.
Dependencies: Python 3 standard library, git (branch), dream.py beside this file
(is_human, is_correction, main_worktree, ensure_dir); dream.py never imports this.
Assumptions: every failure is swallowed, because a hook must never block or
delay a prompt; FEEDBACK_LOG=0 turns capture off.
"""
import datetime as dt
import json
import os
import re
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.realpath(__file__)))
import dream as D  # noqa: E402  (shared helpers; the folder is not on sys.path under -I)

TAIL_BYTES = 512 * 1024
TEXT_LIMIT = 2000
SAID_LIMIT = 300
FILES_MAX = 5
# Seconds per git call. The hook has a 5 s budget and makes three git calls
# (branch, main worktree, feedback folder); a slow git past the budget would
# drop the line, so each answers "-" or the worktree itself when it runs late.
GIT_TIMEOUT = 1
EDIT_TOOLS = {"Edit": "file_path", "Write": "file_path", "MultiEdit": "file_path",
              "NotebookEdit": "notebook_path"}

DEFERRAL = re.compile(
    r"\b(later|not now)\b|\bjust record\b|"
    r"\b(don't|do not)\s+(do|build|change|code)\b.*\b(yet|now|later)\b", re.I)
CORRECTION = re.compile(
    r"\b(wrong|hate|revert|undo|broke)\b|\bwhy did\b|\bnot what i\b|\bback to\b|"
    r"\bstill (not|wrong|broken)\b|\b(happened|doing it|is back) again\b", re.I)
PREFERENCE = re.compile(
    r"\b(always|never|from now on|i want|i prefer|i like|i don't like|make sure|every time)\b", re.I)
APPROVAL = re.compile(
    r"\b(perfect|exactly (right|what)|love (it|this|that)|looks (good|great)|"
    r"that's (it|great|perfect)|approved)\b", re.I)


# Remarks on the quality of a text (ADR 0021). Quality words such as "too long"
# or "confusing" are as common about code, so they count only when the first
# noun of their clause is a text (TEXT, not OTHER), or when the clause holds
# nothing else ("still too long"). Phrases in STRONG need no noun.
TEXT = (r"(?:e-?mails?|mess?ages?|texts?|word(?:i|)ngs?|phrasing|tone|writing|write-?ups?|sent[ea]nces?|"
        r"para?gra(?:ph|h)s?|intro(?:duction)?|summ?[ae]r(?:y|ies)|repl(?:y|ies)|answers?|responses?|"
        r"explanations?|drafts?|letters?|captions?|headlines?|titles?|descriptions?|reports?|docs?|"
        r"documents?|sections?|slides?|posts?|comments?|articles?|readme|bio|abstract|instructions?)")
OTHER = (r"(?:functions?|files?|paths?|code|tests?|builds?|scripts?|quer(?:y|ies)|loops?|variables?|api|"
         r"class(?:es)?|modules?|methods?|hooks?|names?|fields?|columns?|tables?|rows?|strings?|urls?|"
         r"branch(?:es)?|logs?|lists?|timeouts?|cables?|wires?|traces?|boards?|parts?|buttons?|pages?|ui|"
         r"layouts?|menus?|handlers?|parsers?|queues?|generators?|servers?|ids?|limits?|tokens?|config|"
         r"diffs?|commits?|ideas?|features?|designs?|plans?)")
# In a compound the last noun decides: "commit message" is a text, "report function" is not.
HEAD = re.compile(r"\b(?:(?P<text>%s)\b(?! %s\b)|%s\b(?! %s\b))" % (TEXT, OTHER, OTHER, TEXT), re.I)
TOO = r"(?:too+|(?:is|its|it's|are|was|way|still) to)"
QUALITY = (TOO + r" (?:loo?ng|short|wordy|verbose|formal|vague|dense|technical)|(?:less|so|very) verbose|"
           r"eas(?:y|ier) to (?:read|follow|understand)(?: and (?:read|follow|understand))?|"
           r"con?fu[sz]\w*(?! matrix)|un-?clear|not (?:very |really |that |so )?clear|clearer|"
           r"(?:very|so|really) clear|(?:hard|difficult|tough) to (?:read|follow|understand)|"
           r"(?:don'?t|do not|can'?t|cannot) (?:understand|follow)|sho(?:r|)ter|shorten|concise|"
           r"reads? (?:\w+ ){0,2}(?:well|better|badly|nicely|great|smoothly|awkwardly|weird)")
# These say too little without a text beside them ("it's perfect" is a plain approval).
QUALITY_NOUN = re.compile(
    r"\b(?:%s|too+ (?:complex|complicated|generic|stiff|much|many)|simpler|simplify|"
    r"makes? no sense|repetitive|boring|clunky|awkward|bland|(?:well|badly|poorly) written|"
    r"(?:love|hate|dislike|don'?t like|i (?:really )?like) (?:the|this|that|your|how)|"
    r"(?:wording|phrasing|tone) (?:is|sounds|feels) (?:\w+ )?wrong|"
    r"(?:is|was|are|looks?|sounds?|feels?) (?:\w+ ){0,2}(?:great|perfect|good(?! to)|excellent|better|weird|"
    r"terrible|awful|bad|off))\b" % QUALITY, re.I)
FILLER = (r"(?:(?:no|ok|okay|but|and|so|still|way|far|much|this|that|that's|thats|these|it|its|it's|is|"
          r"are|was|be|just|really|very|a|bit|little|kind|of|now|i|i'm|im|sorry|please|pls|make|makes?|"
          r"your|you|more|also|again|here|to|me|at|all|than|before|them|either|should|must|for|people|"
          r"anyone|everyone)\b ?)*")
QUALITY_ALONE = re.compile(r"^%s(?:%s)\b ?%s$" % (FILLER, QUALITY, FILLER), re.I)
AS_WHO = (r"(?:an? |the )?(?:ai|chat ?gpt|gpt|claude|llm|robot|bot|machine|press release|brochure|"
          r"sales pitch|me|a human|a person)(?=$| (?:wrote|made|again|still|to me|and|but|at all|now|text)\b)")
STRONG = re.compile(
    r"\b(?:(?:sou?n?ds?|reads?|feels?) (?:\w+ ){0,3}?(?:like|liek|lik) %s|(?:looks?|written) (?:like|by) (?:an )?ai$|"
    r"(?:sounds?|reads?|feels?) (?:\w+ ){0,3}?(?:human|natural|robotic|salesy|formal|cheesy|corporate)|"
    r"ai (?:slop|sounding|speak)|(?:in|not) my (?:own )?(?:voice|tone)|"
    r"re-?(?:word|wrod)(?:ed|ing)?|re-?phrase[ds]?|rephrasing|wordy|long-?winded|jargon|buzz ?words?|"
    r"plain(?:er)? (?:english|language|words)|(?:em|long) dash(?:es)?|"
    r"(?:love|like|hate) (?:the|this|that|your) (?:wording|phrasing|tone))\b" % AS_WHO, re.I)
# Requests and complaints that name the act of writing or the machine.
STRONG_ACT = re.compile(
    r"\b(?:write|say|word|phrase) (?:this|that|it|the|my)(?: %s)? better\b|"
    r"\b(?:very|too|so|overtly) ai(?=$| (?:etc|and|again)\b)|"
    r"\bai (?:has |had )?(?:wrote|written)\b|\bwritten by (?:an )?ai\b" % TEXT, re.I)
# "Too long" as a time or as a size limit is not about a text.
NOT_QUALITY = re.compile(
    r"\b(?:tak(?:es?|ing|en)|took|wait(?:s|ed|ing)?|runs?|ran|running) (?:\w+ ){0,2}?too+ long\b|"
    r"\btoo+ (?:long|short) to (?!read|follow|understand|send)", re.I)
CLAUSE = re.compile(r"[.!?;,:]+(?:\s|$)|\s-+\s|\n")


def is_writing_remark(text):
    """True when the message praises or criticizes the quality of a text; a
    word-list guess on the part of the message that is logged."""
    about_text = True  # what a bare "it is confusing" points back to
    for clause in CLAUSE.split(text[:TEXT_LIMIT].replace("\u2019", "'")):
        clause = NOT_QUALITY.sub(" ", " ".join(clause.split())).strip()
        if STRONG.search(clause) or STRONG_ACT.search(clause):
            return True
        head = HEAD.search(clause)
        if head:
            about_text = bool(head.group("text"))
            if about_text and QUALITY_NOUN.search(clause):
                return True
        elif about_text and QUALITY_ALONE.match(clause):
            return True
    return False


def classify(text):
    """Guess the kind of an owner message; the first match wins."""
    t = " ".join(text.replace("\u2019", "'").split())
    if DEFERRAL.search(t):
        return "deferral"
    if re.match(r"^no,?\s+later\b", t, re.I):
        return "deferral"
    if D.is_correction(t) or CORRECTION.search(t):
        return "correction"
    if PREFERENCE.search(t):
        return "preference"
    if APPROVAL.search(t):
        return "approval"
    return "message"


def read_tail(path):
    """Complete lines from the last TAIL_BYTES of the transcript; [] on any problem."""
    try:
        with open(path, "rb") as f:
            size = f.seek(0, os.SEEK_END)
            start = max(0, size - TAIL_BYTES)
            f.seek(start)
            data = f.read()
    except (OSError, TypeError, ValueError):
        return []
    lines = data.split(b"\n")
    if start > 0:
        lines = lines[1:]  # the first line is cut mid-way
    return [ln for ln in lines if ln.strip()]


def rel_path(p, roots):
    if not isinstance(p, str) or not p:
        return None
    cands = {p.replace("\\", "/")}
    try:
        cands.add(os.path.realpath(p).replace("\\", "/"))
    except (OSError, ValueError):
        pass
    for c in cands:
        for r in roots:
            r = r.replace("\\", "/").rstrip("/")
            if c.lower().startswith(r.lower() + "/"):
                return c[len(r) + 1:]
    return None


def situation(lines, roots):
    """(files, said) from transcript lines: edited files newest first, and the
    last assistant text."""
    files, said = [], None
    for raw in reversed(lines):
        if len(files) >= FILES_MAX and said is not None:
            break
        try:
            obj = json.loads(raw)
        except ValueError:
            continue
        if not isinstance(obj, dict) or obj.get("type") != "assistant":
            continue
        msg = obj.get("message")
        content = msg.get("content") if isinstance(msg, dict) else None
        if not isinstance(content, list):
            continue
        for item in reversed(content):
            if not isinstance(item, dict):
                continue
            if item.get("type") == "text" and said is None and isinstance(item.get("text"), str):
                s = " ".join(item["text"].split())
                if s:
                    said = s[:SAID_LIMIT]
            elif item.get("type") == "tool_use" and item.get("name") in EDIT_TOOLS:
                inp = item.get("input")
                key = EDIT_TOOLS[item["name"]]
                p = rel_path(inp.get(key) if isinstance(inp, dict) else None, roots)
                if p and p not in files and len(files) < FILES_MAX:
                    files.append(p)
    return files, said or ""


def task_title(root):
    try:
        with open(os.path.join(root, ".work", "TASK.md"), encoding="utf-8") as f:
            first = f.readline().strip()
    except OSError:
        return "-"
    m = re.match(r"^#\s*Task:\s*(.*)$", first)
    title = m.group(1).strip() if m else ""
    if not title or "{{" in title:
        return "-"
    return title


def branch_of(root):
    # "-" is the logged answer for a branch not known in time (GIT_TIMEOUT).
    try:
        r = subprocess.run(["git", "-C", root, "symbolic-ref", "--short", "HEAD"],
                           capture_output=True, text=True, timeout=GIT_TIMEOUT)
    except (OSError, subprocess.SubprocessError):
        return "-"
    return r.stdout.strip() if r.returncode == 0 and r.stdout.strip() else "-"


def append_line(folder, obj):
    D.ensure_dir(folder)
    data = (json.dumps(obj, ensure_ascii=False, separators=(",", ":")) + "\n").encode("utf-8")
    fd = os.open(os.path.join(folder, "log.jsonl"), os.O_WRONLY | os.O_APPEND | os.O_CREAT, 0o644)
    try:
        os.write(fd, data)
    finally:
        os.close(fd)


def run():
    if os.environ.get("FEEDBACK_LOG") == "0":
        return
    try:
        # Bytes, decoded as UTF-8: the hook JSON is UTF-8, and text-mode stdin uses
        # the locale code page on Windows, which garbles non-ASCII prompts.
        payload = json.loads(sys.stdin.buffer.read().decode("utf-8", "replace") or "null")
    except ValueError:
        return
    if not isinstance(payload, dict):
        return
    text = payload.get("prompt")
    if not isinstance(text, str):
        return
    text = text.strip()
    if not text or text.startswith(("/", "<")) or not D.is_human({}, text):
        return
    root = os.path.dirname(os.path.dirname(os.path.dirname(os.path.realpath(__file__))))
    main = D.main_worktree(root, GIT_TIMEOUT)
    tp = payload.get("transcript_path")
    files, said = situation(read_tail(tp) if isinstance(tp, str) and tp else [],
                            [root] if main == root else [root, main])
    kind = classify(text)
    sid = payload.get("session_id")
    entry = {
        "v": 1,
        "ts": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "session": sid[:8] if isinstance(sid, str) else "-",
        "branch": branch_of(root),
        "task": task_title(root),
        "kind": kind,
        "text": text[:TEXT_LIMIT],
        "files": files,
        "said": said,
    }
    if is_writing_remark(text):
        entry["writing"] = True
    append_line(D.feedback_dir(root, GIT_TIMEOUT), entry)
    if kind == "deferral":
        print("Owner deferral logged (script guess): if the owner put work off, record it as a note "
              "(BACKLOG.md or the plan) and do not start the work.")
    elif kind != "message":
        line = "Owner feedback logged (%s, script guess)." % kind
        if os.path.exists(os.path.join(root, ".start-done")):
            line += " If it states a lasting preference, follow docs/procedures/preferences.md."
        print(line)


def main():
    try:
        run()
    except Exception:  # noqa: BLE001  (a hook must never fail a prompt)
        pass
    return 0


if __name__ == "__main__":
    sys.exit(main())
