#!/usr/bin/env bash
# feedback hook: scripts/feedback-log.sh (UserPromptSubmit) logs each owner prompt
# with its situation to the main checkout's .work/feedback/log.jsonl, guesses its
# kind by word lists, prints one context line, never rotates, and always exits 0.
set -uo pipefail
source "$(dirname "${BASH_SOURCE[0]}")/lib.sh" || { echo "$0: cannot load lib.sh; stopped before writing anything" >&2; exit 2; }

# Recorded: git -C <root> symbolic-ref --short HEAD -> b18/recorded, exit 0 (real, 2026-11-18); the subprocess.run replacements below keep only the timeout argument and a returncode/stdout pair
# winpath P: the native form of a path where git bash can give one (python is a
# native program on Windows and cannot open an msys /tmp path).
winpath() { (cd "$1" && { pwd -W 2>/dev/null || pwd; }); }

setup() {
  make_fixture
  cp_script feedback-log.sh find-python.sh dream/dream.py dream/feedback.py
  mkdir -p src
  git add scripts && git commit -q -m "chore: scripts"
  git checkout -q -b task/demo
  FIXW="$(winpath "$FIX")"
  LOG="$FIX/.work/feedback/log.jsonl"
  TP="$FIX/transcript.jsonl"
  TPW="$FIXW/transcript.jsonl"
  : > "$TP"
}

# hook TEXT: run the hook the way Claude Code does, with the prompt on stdin.
hook() {
  OUT="$(printf '{"prompt":"%s","session_id":"abcdef123456789","cwd":"%s","transcript_path":"%s"}' \
    "$1" "$FIXW" "${2:-$TPW}" | bash scripts/feedback-log.sh 2>&1)"
  RC=$?
}
lines() { if [[ -f "$LOG" ]]; then wc -l < "$LOG" | tr -d ' '; else echo 0; fi; }
last() { tail -n 1 "$LOG" 2>/dev/null; }
assert_last_has() { # name needle
  if last | grep -qF -- "$2"; then t_ok "$1"; else t_bad "$1 (last log line lacks: $2)"; last | sed 's/^/       | /'; fi
}
assert_last_lacks() { # name needle
  if ! last | grep -qF -- "$2"; then t_ok "$1"; else t_bad "$1 (last log line has: $2)"; last | sed 's/^/       | /'; fi
}
edit_line() { # tool path
  printf '{"type":"assistant","message":{"content":[{"type":"tool_use","name":"%s","input":{"%s":"%s"}}]}}\n' "$1" "${3:-file_path}" "$2"
}
say_line() {
  printf '{"type":"assistant","message":{"content":[{"type":"text","text":"%s"}]}}\n' "$1"
}

# --- A1: schema and filters ---
setup
printf '# Task: demo-task\nMode: autopilot\n' > .work_task_tmp && mkdir -p .work && mv .work_task_tmp .work/TASK.md
hook "no, that is wrong"
assert_rc "hook exits 0" 0
assert_file "log is written" "$LOG"
assert_eq "one line logged" 1 "$(lines)"
for key in '"v":1' '"ts":"' '"session":"abcdef12"' '"branch":"task/demo"' '"task":"demo-task"' \
           '"kind":"correction"' '"text":"no, that is wrong"' '"files":[' '"said":'; do
  assert_last_has "schema has $key" "$key"
done
hook "Task (from the session that started this one) do a thing"
assert_eq "machine-written prompt is not logged" 1 "$(lines)"
hook "Another Claude session sent a message"
assert_eq "peer-session prompt is not logged" 1 "$(lines)"
hook "/commit now"
assert_eq "slash command is not logged" 1 "$(lines)"
hook "<command-name>x</command-name>"
assert_eq "tag-leading prompt is not logged" 1 "$(lines)"
long="$(head -c 3000 /dev/zero | tr '\0' 'a')"
hook "$long"
assert_last_lacks "a 2000+ character prompt is clipped" "$(head -c 2001 /dev/zero | tr '\0' 'a')"
assert_last_has "a clipped prompt keeps its first 2000 characters" "$(head -c 2000 /dev/zero | tr '\0' 'a')"

# --- A2: transcript situation ---
setup
{
  edit_line Edit "$FIXW/src/e1.txt"
  edit_line Write "$FIXW/src/e2.txt"
  edit_line Read "$FIXW/src/read-only.txt"
  edit_line MultiEdit "$FIXW/src/e3.txt"
  edit_line NotebookEdit "$FIXW/src/e4.ipynb" notebook_path
  edit_line Edit "$FIXW/src/e5.txt"
  edit_line Edit "$FIXW/src/e6.txt"
  edit_line Edit "/somewhere/else/outside.txt"
  say_line "first words"
  say_line "I changed   the file"
} > "$TP"
hook "looks great"
assert_last_has "five files, newest first" '"files":["src/e6.txt","src/e5.txt","src/e4.ipynb","src/e3.txt","src/e2.txt"]'
assert_last_lacks "the sixth file is dropped" "e1.txt"
assert_last_lacks "a Read call is not an edit" "read-only"
assert_last_lacks "a path outside the repository is not reported" "outside.txt"
assert_last_has "the last assistant text is kept, whitespace collapsed" '"said":"I changed the file"'
assert_last_has "no TASK.md gives task -" '"task":"-"'
mkdir -p .work && printf '# Task: {{title}}\n' > .work/TASK.md
hook "looks great"
assert_last_has "template TASK.md gives task -" '"task":"-"'

setup
{
  edit_line Edit "$FIXW/src/head-only.txt"
  yes '{"type":"user","message":{"content":"padding padding padding padding padding padding"}}' | head -c 600000
  echo
  edit_line Edit "$FIXW/src/tail.txt"
} > "$TP"
hook "perfect"
assert_rc "large transcript: exits 0" 0
assert_last_has "large transcript: tail edit reported" '"files":["src/tail.txt"]'
assert_last_lacks "large transcript: head-only edit is not reported" "head-only"

setup
{ say_line "$(head -c 900 /dev/zero | tr '\0' 'z')"; } > "$TP"
hook "perfect"
assert_last_lacks "said is clipped to 300" "$(head -c 301 /dev/zero | tr '\0' 'z')"

# --- A3: printed lines and robustness ---
setup
hook "no, that is wrong"
assert_contains "correction prints the feedback line" "Owner feedback logged (correction"
assert_not_contains "template mode asks for no register row" "preferences.md"
hook "perfect"
assert_contains "approval prints the feedback line" "Owner feedback logged (approval"
hook "always use tabs"
assert_contains "preference prints the feedback line" "Owner feedback logged (preference"
hook "do that later"
assert_contains "deferral prints the deferral line" "Owner deferral logged"
assert_contains "deferral line says to record a note" "do not start the work"
assert_not_contains "deferral prints no feedback line" "Owner feedback logged"
hook "run the tests"
assert_eq "a plain message prints nothing" "" "$OUT"
touch .start-done
hook "always use tabs"
assert_contains "started project: row request" "docs/procedures/preferences.md"
rm -f .start-done

n="$(lines)"
hook "run the tests" "$FIXW/no-such-transcript.jsonl"
assert_rc "missing transcript: exits 0" 0
assert_eq "missing transcript: still logs" $((n + 1)) "$(lines)"
assert_last_has "missing transcript: empty files" '"files":[]'
printf 'not json at all\n{"type":"assistant"\n[1,2]\n' > "$TP"
hook "run the tests"
assert_rc "malformed transcript: exits 0" 0
assert_last_has "malformed transcript: line still logged" '"kind":"message"'

OUT="$(printf 'not json' | bash scripts/feedback-log.sh 2>&1)"; RC=$?
assert_rc "bad stdin: exits 0" 0
OUT="$(bash scripts/feedback-log.sh < /dev/null 2>&1)"; RC=$?
assert_rc "empty stdin: exits 0" 0
OUT="$(printf '{"prompt":"x"}' | bash scripts/feedback-log.sh 2>&1)"; RC=$?
assert_rc "no transcript_path: exits 0" 0

n="$(lines)"
OUT="$(printf '{"prompt":"no way","session_id":"s","transcript_path":""}' | FEEDBACK_LOG=0 bash scripts/feedback-log.sh 2>&1)"; RC=$?
assert_rc "FEEDBACK_LOG=0: exits 0" 0
assert_eq "FEEDBACK_LOG=0: nothing printed" "" "$OUT"
assert_eq "FEEDBACK_LOG=0: nothing logged" "$n" "$(lines)"
OUT="$(printf '{"prompt":"no way","session_id":"s"}' | env PATH=/nonexistent "$BASH" scripts/feedback-log.sh 2>&1)"; RC=$?
assert_rc "no python: exits 0" 0
assert_eq "no python: silent" "" "$OUT"
assert_eq "no python: nothing logged" "$n" "$(lines)"

rm -rf .work
echo "in the way" > .work
hook "no, that is wrong"
assert_rc "unwritable log folder: exits 0" 0
rm -f .work

# --- A4: location and no rotation ---
setup
git add -A >/dev/null 2>&1; git commit -q -m "chore: base" --allow-empty
git worktree add -q "$FIX/wt" -b task/other >/dev/null 2>&1
WT="$FIX/wt"
OUT="$(cd "$WT" && printf '{"prompt":"no, wrong","session_id":"s1","cwd":"%s","transcript_path":""}' "$(winpath "$WT")" | bash scripts/feedback-log.sh 2>&1)"; RC=$?
assert_rc "linked worktree: exits 0" 0
assert_file "linked worktree logs into the main checkout" "$LOG"
assert_no_file "linked worktree has no log of its own" "$WT/.work/feedback/log.jsonl"
assert_last_has "linked worktree: its own branch is logged" '"branch":"task/other"'
assert_eq "feedback folder ignores itself" "*" "$(cat "$FIX/.work/feedback/.gitignore" 2>/dev/null)"
git worktree remove --force "$WT" >/dev/null 2>&1

yes '{"v":1,"ts":"2026-01-01T00:00:00Z","kind":"message","text":"filler filler filler filler filler filler"}' | head -c 6000000 > "$LOG"
before="$(wc -c < "$LOG" | tr -d ' ')"
nl="$(lines)"
hook "no, wrong again"
assert_rc "over 5 MB: exits 0" 0
assert_no_file "the hook never rotates" "$FIX/.work/feedback/log.1.jsonl"
assert_eq "over 5 MB: one line appended" $((nl + 1)) "$(lines)"
if (( $(wc -c < "$LOG" | tr -d ' ') > before )); then t_ok "over 5 MB: log grew"; else t_bad "over 5 MB: log did not grow"; fi

# --- A5: classifier ---
setup
check_kind() { # kind text...
  local want="$1"; shift
  hook "$*"
  if last | grep -qF "\"kind\":\"$want\""; then t_ok "$want <- $*"; else t_bad "$want <- $* (got: $(last | sed 's/.*"kind":"\([a-z]*\)".*/\1/'))"; fi
}
check_kind deferral "do that later"
check_kind deferral "not now"
check_kind deferral "just record it"
check_kind deferral "don't build it yet"
check_kind deferral "don$(printf '\342\200\231')t build it yet"
check_kind deferral "do not change it now"
check_kind deferral "no, later"
check_kind message "do that"
check_kind correction "no, that is not it"
check_kind correction "stop doing that"
check_kind correction "this is wrong"
check_kind correction "revert the last change"
check_kind correction "why did you add that"
check_kind correction "that is not what i asked"
check_kind correction "it is still broken"
check_kind correction "the bug is back again"
check_kind message "keep going"
check_kind preference "always use tabs"
check_kind preference "from now on be brief"
check_kind preference "i want shorter answers"
check_kind preference "i don't like the font"
check_kind preference "make sure it runs on windows"
check_kind preference "every time you finish, say so"
check_kind approval "perfect"
check_kind approval "this looks great"
check_kind approval "that's exactly what i wanted"
check_kind approval "love it"
check_kind approval "approved"
check_kind message "run the tests again"
check_kind message "what exactly does this do"
check_kind message "please add a readme"

check_kind correction "never do that, it is wrong"
check_kind preference "always make sure it looks great"
check_kind preference "i want it perfect"
check_kind deferral "that is wrong, do it later"
check_kind deferral "always do that later"

# --- A5b: remarks on the quality of a text are tagged for the writing skill (ADR 0021) ---
hook "this email sounds like AI"
assert_last_has "writing: a remark is tagged" '"writing":true'
assert_last_has "writing: and its kind is unchanged" '"kind":"message"'
hook "write a test"
assert_last_lacks "writing: an ordinary request has no field" '"writing"'
cat > "$FIX/wr.py" <<'PYEOF'
import sys, time
sys.path.insert(0, sys.argv[1])
import feedback
YES = """sounds like AI|it still souds liek chatgpt|this does not sound like me|make it sound more human
too long|its to long|still too wordy|way too long, cut it in half|confusing|this is confusing|cofusing
reword this|rephrase the second part|make it shorter|much clearer now|i don\u2019t understand
the email is too long|the summary is confusng|that sentance is hard to follow|too much jargon
your explanation of the code is confusing|the commit message is unclear|the tone is off|less verbose answers please
love the wording|this reads well|the intro is perfect|i want shorter answers|use plain english
please phrase my caption better|could you word it better|the second line is too ai|people can tell ai wrote this
it must be easy to read for everyone|fix the tests. also your answer was too long"""
NO = """write a test|the file is too long to load|this function is confusing|run the tests again|sounds good|perfect
the build takes too long|we waited too long for the email|the document is too long to load|write a short email to the supplier
the function works, but it is confusing|the report function is confusing|looks like the email is broken|clear the cache
convert the id to long|run it with verbose output|plot the confusion matrix|sounds like the machine is jammed
i would like the report by friday|the message handler is unclear|write this parser better|make the button easier to read|train the ai again|use a shorter timeout|please add a readme|"""
for want, block in ((True, YES), (False, NO)):
    for text in block.replace("\n", "|").split("|"):
        if feedback.is_writing_remark(text) is not want:
            print("want %s: %s" % (want, text))
start = time.perf_counter()
for pad in ("too ", "it is ", "the email ", "a", "sounds so ", "i really ", "make "):
    feedback.is_writing_remark(pad * 5000)
if time.perf_counter() - start > 1:
    print("slow on a long prompt")
print("done")
PYEOF
. "$T_ROOT/scripts/find-python.sh"
assert_eq "writing: remarks are told from ordinary requests, quickly" "done" "$("$PY" "$FIX/wr.py" "$FIXW/scripts/dream" 2>&1)"

# --- A6: the hook's own git call stays far inside the 5 s hook budget ---
. "$T_ROOT/scripts/find-python.sh"; PYX="$PY"
tmo="$("$PYX" -I - "$FIXW/scripts/dream" "$FIXW" <<'PYEOF' 2>&1
import subprocess, sys
sys.path.insert(0, sys.argv[1])
import feedback
seen = []
class R:
    returncode, stdout = 0, "main"
def fake(cmd, **kw):
    seen.append(kw.get("timeout"))
    return R()
subprocess.run = fake
feedback.branch_of(sys.argv[2])
print(seen[0] if seen else "none")
PYEOF
)"
if [[ "$tmo" =~ ^[0-9.]+$ ]] && awk -v t="$tmo" 'BEGIN{exit !(t<=1)}'; then t_ok "branch lookup git timeout is 1 s or less ($tmo)"; else t_bad "branch lookup git timeout is 1 s or less (got: $tmo)"; fi

# Every git call of one hook run (branch, main worktree, feedback folder) has a
# timeout, and together they stay at 3 s or less: a 10 s main-worktree timeout
# called twice made 21 s worst case against the 5 s budget.
tot="$("$PYX" -I - "$FIXW/scripts/dream" "$FIXW" <<'PYEOF' 2>&1
import contextlib, io, json, subprocess, sys
sys.path.insert(0, sys.argv[1])
import feedback
seen = []
class R:
    returncode, stdout = 1, ""
def fake(cmd, **kw):
    seen.append(kw.get("timeout"))
    return R()
subprocess.run = fake
payload = {"prompt": "no, that is wrong", "session_id": "s"}
sys.stdin = io.TextIOWrapper(io.BytesIO(json.dumps(payload).encode("utf-8")))
with contextlib.redirect_stdout(io.StringIO()):
    feedback.run()
if not seen or None in seen:
    print("untimed:%s" % seen)
else:
    print(sum(seen))
PYEOF
)"
if [[ "$tot" =~ ^[0-9.]+$ ]] && awk -v t="$tot" 'BEGIN{exit !(t<=3)}'; then t_ok "all hook git timeouts sum to 3 s or less ($tot)"; else t_bad "all hook git timeouts sum to 3 s or less (got: $tot)"; fi

# --- Codex UserPromptSubmit payloads (A6) and machine-written prompts (A8) ---
# codex_hook PROMPT TRANSCRIPT-PATH: the payload Codex sends (session_id, turn_id, transcript_path,
# cwd, hook_event_name, model, permission_mode, prompt).
codex_hook() {
  OUT="$(printf '{"session_id":"019c0000-0000-7000-8000-000000000001","turn_id":"019c0000-0000-7000-8000-0000000000aa","transcript_path":"%s","cwd":"%s","hook_event_name":"UserPromptSubmit","model":"gpt-5","permission_mode":"default","prompt":"%s"}'     "$2" "$FIXW" "$1" | bash scripts/feedback-log.sh 2>&1)"
  RC=$?
}
setup
RO="$FIX/rollout-2026-11-07T08-00-00-019c0000-0000-7000-8000-000000000001.jsonl"
ROW="$FIXW/rollout-2026-11-07T08-00-00-019c0000-0000-7000-8000-000000000001.jsonl"
{
  printf '%s
' '{"timestamp":"2026-11-07T08:00:00.000Z","ordinal":0,"type":"session_meta","payload":{"cwd":"/work/demo","originator":"Codex Desktop","source":"vscode","thread_source":"user"}}'
  printf '%s
' '{"timestamp":"2026-11-07T08:01:00.000Z","ordinal":1,"type":"response_item","payload":{"type":"message","role":"assistant","content":[{"type":"output_text","text":"I changed the file."}]}}'
} > "$RO"
codex_hook "always lead with the result" "$ROW"
assert_rc "A6: a Codex payload exits 0" 0
assert_eq "A6: a Codex payload writes one line" 1 "$(lines)"
assert_last_has "A6: the Codex session id is cut to 8 characters" '"session":"019c0000"'
assert_last_has "A6: the Codex prompt is the text" '"text":"always lead with the result"'
assert_last_has "A6: a Codex prompt with a preference word is guessed as a preference" '"kind":"preference"'
assert_last_has "A6: a Codex .jsonl rollout as transcript_path gives no files" '"files":[]'
assert_last_has "A6: a Codex .jsonl rollout as transcript_path gives no said" '"said":""'
codex_hook "please add a readme" "$FIXW/does-not-exist/rollout-x.jsonl"
assert_rc "A6: a missing transcript_path exits 0" 0
assert_eq "A6: a missing transcript_path still writes the line" 2 "$(lines)"
assert_last_has "A6: a missing transcript_path gives no files" '"files":[]'
assert_last_has "A6: a missing transcript_path gives no said" '"said":""'
for p in "stop-gate: finish the open items first" "# AGENTS.md instructions for the repo"          "# Files mentioned by the user: a.txt" "# Files pasted by the user: b.txt"; do
  codex_hook "$p" "$ROW"
  assert_eq "A8: '${p:0:22}' is not logged" 2 "$(lines)"
done

t_finish
