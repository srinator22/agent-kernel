#!/usr/bin/env bash
# session-context.sh: the mode line, the rule-7 reminder, the git priming
# block (branch, capped status, last 10 commits), the in-progress task, and
# graceful output outside a git repository.
# Recorded: none - the gh, winget, brew, curl and python3 shims are tripwires that log the call and exit 1 (python3: exit 0); no real response is replayed
set -uo pipefail
source "$(dirname "${BASH_SOURCE[0]}")/lib.sh" || { echo "$0: cannot load lib.sh; stopped before writing anything" >&2; exit 2; }

make_fixture
cp_script session-context.sh
git add scripts && git commit -q -m "chore: scripts"
git checkout -q -b task/demo
for i in $(seq 1 12); do echo "$i" > "f$i.txt"; git add "f$i.txt"; git commit -q -m "feat: commit number $i"; done

run bash scripts/session-context.sh
assert_rc "exits 0" 0
assert_contains "template mode line" "TEMPLATE MODE"
assert_contains "rule 7 reminder" "Kernel rule 7"
assert_contains "branch line" "[session-context] Branch: task/demo"
assert_contains "clean tree is said so" "Working tree: clean"
assert_contains "last commits header" "Last commits"
assert_contains "the newest commit is listed" "feat: commit number 12"
assert_contains "the tenth newest commit is listed" "feat: commit number 3"
assert_not_contains "only ten commits are listed" "feat: commit number 2"

echo changed > f1.txt
for i in $(seq 1 25); do echo x > "new$i.txt"; done
run bash scripts/session-context.sh
assert_contains "changed-file count" "Working tree (26 changed or untracked):"
assert_contains "a modified file is listed" " M f1.txt"
assert_contains "the status list is capped" "... 6 more (git status --short)"

mkdir -p .work
echo "# Task: {{title}}" > .work/TASK.md
run bash scripts/session-context.sh
assert_not_contains "a pristine TASK.md is not printed" "In-progress task state"
# The unfilled record on a branch with commits of its own: warned about, measured
# against origin/HEAD when it is set and against main when it is not.
UNFILLED="WARNING: .work/TASK.md is still the unfilled template"
git branch -f main task/demo~12
run bash scripts/session-context.sh
assert_rc "an unfilled record on a branch with commits exits 0" 0
assert_contains "an unfilled record on a branch with commits is warned about" "$UNFILLED, but branch task/demo has 12 commit(s)"
git update-ref refs/remotes/origin/trunk HEAD
git symbolic-ref refs/remotes/origin/HEAD refs/remotes/origin/trunk
run bash scripts/session-context.sh
assert_not_contains "no commits against origin/HEAD: no warning" "$UNFILLED"
git update-ref refs/remotes/origin/task/demo main
git symbolic-ref refs/remotes/origin/HEAD refs/remotes/origin/task/demo
run bash scripts/session-context.sh
assert_not_contains "the default branch itself is not warned about" "$UNFILLED"
git symbolic-ref -d refs/remotes/origin/HEAD
printf '# Task: demo\nMode: standard\n' > .work/TASK.md
run bash scripts/session-context.sh
assert_contains "a live TASK.md is printed" "In-progress task state"
assert_contains "its content follows" "# Task: demo"
assert_not_contains "a filled record is not warned about" "$UNFILLED"
# A record over 12000 bytes is cut to what a session needs to go on.
long="$(printf '%0600d' 0)"
{
  printf '# Task: big\nUnattended: yes - run tests; report: r.md\n<!-- NOISE\nNOISE -->\n\n## Goal\nThe goal line.\n\n## Non-goals\n- NOISE\n'
  printf '\n## Assumptions\n- [confirmed] NOISE\n- [open] open question\n\n## Acceptance criteria\n- [x] NOISE\n- [ ] first criterion\n  wrapped tail\n- [ ] %s\n- [ ] last criterion\n' "$long"
  printf '\n## Plan\n| node | depends on | owner files | worker tier | status |\n|---|---|---|---|---|\n| N1 | - | NOISE | cheap | done |\n| N2 | - | %s | cheap | blocked |\n' "$long"
  printf '\n## Plan verdict\nNOISE\n\n## Progress log\n'
  for i in $(seq -w 1 40); do printf -- '- entry %s %s\r\n' "$i" "$long"; done
  printf '\n## Review verdict\n<!-- NOISE -->\nPASS round 1\nNOISE\n\n## Retro\nNOISE\n'
} > .work/TASK.md
run bash scripts/session-context.sh
assert_rc "a large record exits 0" 0
for want in "# Task: big" "The goal line." "- [open] open question" "- [ ] first criterion wrapped tail" "- [ ] last criterion" "| blocked |" "PASS round 1" "- entry 31" "- entry 40" "UNATTENDED RUN: yes - run tests; report: r.md"; do
  assert_contains "a large record keeps: $want" "$want"
done
assert_not_contains "a large record drops settled and unlisted parts" "NOISE"
assert_not_contains "a large record drops all but the last 10 progress lines" "- entry 30"
assert_eq "a large record: one line names the file and the bytes left out" 1 "$(grep -cE '\.work/TASK\.md: [0-9]+ of [0-9]+ bytes left out' <<< "$OUT")"
assert_eq "a large record: no line is over 400 bytes" 0 "$(LC_ALL=C awk 'length($0) > 400' <<< "$OUT" | wc -l | tr -d ' ')"
# Many open criteria: the total stays bounded, the cut is said, progress stays.
{ printf '# Task: huge\n\n## Acceptance criteria\n'; for i in $(seq 1 90); do echo "- [ ] c$i $long"; done; printf '\n## Progress log\n- newest entry\n'; } > .work/TASK.md
run bash scripts/session-context.sh
assert_contains "a huge record still prints the latest progress" "- newest entry"
assert_contains "a huge record says how many lines a section lost" "more in this section"
size="$(sed -n '/In-progress task state/,/bytes left out/p' <<< "$OUT" | LC_ALL=C wc -c | tr -d ' ')"
if (( size > 8000 && size <= 12000 )); then t_ok "a huge record prints at most 12000 bytes ($size)"; else t_bad "a huge record prints at most 12000 bytes ($size)"; fi
assert_not_contains "no Unattended line without the field" "UNATTENDED RUN"
printf '# Task: demo\nMode: standard\nUnattended: yes - run tests, edit owned files; report: .work/done/night.md\n' > .work/TASK.md
run bash scripts/session-context.sh
assert_contains "the Unattended field prints one line with scope and report" "UNATTENDED RUN: yes - run tests, edit owned files; report: .work/done/night.md"
printf '# Task: demo\nMode: standard\nUnattended: no\n' > .work/TASK.md
run bash scripts/session-context.sh
assert_not_contains "Unattended: no prints no line" "UNATTENDED RUN"
printf '# Task: demo\nMode: standard\n<!-- Unattended: yes - x; report: y -->\n' > .work/TASK.md
run bash scripts/session-context.sh
assert_not_contains "a commented Unattended line prints no line" "UNATTENDED RUN"
# MSYS_NO_PATHCONV: warn when it is defined (any value, empty included, since
# Git Bash checks only that it exists); say nothing when it is not.
run env -u MSYS_NO_PATHCONV bash scripts/session-context.sh
assert_not_contains "MSYS_NO_PATHCONV unset: no warning" "MSYS_NO_PATHCONV"
run env MSYS_NO_PATHCONV=1 bash scripts/session-context.sh
assert_rc "MSYS_NO_PATHCONV=1: still exits 0" 0
assert_contains "MSYS_NO_PATHCONV=1: warns" "WARNING: MSYS_NO_PATHCONV is exported"
assert_contains "the warning names the lesson" "lesson L019"
run env MSYS_NO_PATHCONV= bash scripts/session-context.sh
assert_contains "MSYS_NO_PATHCONV empty: warns" "WARNING: MSYS_NO_PATHCONV is exported"
run env MSYS_NO_PATHCONV=0 bash scripts/session-context.sh
assert_contains "MSYS_NO_PATHCONV=0: warns" "WARNING: MSYS_NO_PATHCONV is exported"
touch .start-done
run bash scripts/session-context.sh
assert_contains "project mode line after start" "Project mode (start has run)"
t_cleanup

# Outside a git repository: no git block, still exit 0.
FIX="$(mktemp -d "${TMPDIR:-/tmp}/template-selftest.XXXXXX")"
mkdir -p "$FIX/scripts" && cp "$T_ROOT/scripts/session-context.sh" "$FIX/scripts/"
run env GIT_CEILING_DIRECTORIES="$FIX" bash "$FIX/scripts/session-context.sh"
assert_rc "outside git it still exits 0" 0
assert_contains "outside git the reminder still prints" "Kernel rule 7"
assert_not_contains "outside git there is no branch line" "Branch:"
t_cleanup

# Preference registers: one summary line, a warning while the feedback hook is
# unwired, and exit 0 whatever the registers hold or whether Python exists.
make_fixture
cp_script session-context.sh doctor.sh find-python.sh preferences.sh
git add scripts && git commit -q -m "chore: scripts"
run bash scripts/session-context.sh
assert_rc "no registers: exits 0" 0
assert_not_contains "no registers: no preferences line" "Preferences:"
assert_not_contains "no registers: no hook warning" "feedback-log.sh"
mkdir -p docs/preferences
echo "# Preference registers" > docs/preferences/README.md
run bash scripts/session-context.sh
assert_not_contains "README alone is not a register" "Preferences:"
cat > docs/preferences/film.md <<'REG'
# Film

| ID | Rule | Source | Check |
|---|---|---|---|
| FILM-001 | Titles stay on screen two seconds. | 2026-11-08: "hold titles longer" | Review |
| FILM-002 | Cuts land on the beat. | 2026-11: "cut on the beat" | `tests/test_cuts.sh` |
| FILM-003 | Grade stays warm. | 2026-11-08: "warm" | Review (by eye) |
REG
cat > docs/preferences/ui.md <<'REG'
# UI

```
| ID | Rule | Source | Check |
|---|---|---|---|
| X-001 | Fenced example row. | 2026-01 | Review |
```

| ID | Rule | Source | Check | Repeats |
|---|---|---|---|---|
| UI-001 | Labels stay short. | 2026-11-08: "short labels" | Review | 2 |
REG
run bash scripts/session-context.sh
assert_rc "registers: exits 0" 0
assert_contains "the summary lists areas, rules and Review rows" "[session-context] Preferences: film, ui (4 rules, 3 Review)"
printf '| ID | Rule | Source | Check |\n|---|---|---|---\n| broken row\n| | | |\n\000garbage' > docs/preferences/bad.md
run bash scripts/session-context.sh
assert_rc "a malformed register: exits 0" 0
assert_contains "a malformed register still prints the Preferences line" "[session-context] Preferences: "
assert_contains "a malformed register keeps the other lines" "Kernel rule 7"
rm -f docs/preferences/bad.md
# No Python: the same PATH with every python taken out. A directory that holds
# a python is dropped, unless it also holds bash (Linux keeps both in /usr/bin):
# then a mirror of it without the pythons takes its place.
NOPY_PATH=""
NOPY_ROOT="$(mktemp -d "${TMPDIR:-/tmp}/template-selftest.nopy.XXXXXX")"
IFS=: read -r -a path_dirs <<< "$PATH"
n=0
for d in "${path_dirs[@]}"; do
  if [[ -x "$d/python" || -x "$d/python3" || -x "$d/python.exe" || -x "$d/python3.exe" ]]; then
    [[ -x "$d/bash" ]] || continue
    n=$((n + 1)); mkdir -p "$NOPY_ROOT/$n"
    for f in "$d"/*; do
      case "${f##*/}" in python*|py|py.exe) continue ;; esac
      [[ -f "$f" ]] && ln -s "$f" "$NOPY_ROOT/$n/${f##*/}" 2>/dev/null
    done
    d="$NOPY_ROOT/$n"
  fi
  NOPY_PATH="${NOPY_PATH:+$NOPY_PATH:}$d"
done
if PATH="$NOPY_PATH" command -v python3 >/dev/null 2>&1 || PATH="$NOPY_PATH" command -v python >/dev/null 2>&1; then
  t_bad "no python: the test PATH still finds a python" "$NOPY_PATH"
fi
run env PATH="$NOPY_PATH" "$BASH" scripts/session-context.sh
assert_rc "registers with no python on PATH: exits 0" 0
assert_contains "no python: the summary still prints" "[session-context] Preferences: film, ui (4 rules, 3 Review)"
assert_contains "no python: the Setup line names python and doctor" "[session-context] Setup: python (required): not found; run bash scripts/doctor.sh"
assert_eq "no python: exactly one Setup line" "1" "$(printf '%s\n' "$OUT" | grep -c '^\[session-context\] Setup:')"
case "$NOPY_ROOT" in */template-selftest.nopy.*) rm -rf "$NOPY_ROOT" ;; esac
# The unwired hook warning.
echo '#!/usr/bin/env bash' > scripts/feedback-log.sh; chmod +x scripts/feedback-log.sh
mkdir -p .claude
echo '{}' > .claude/settings.json
run bash scripts/session-context.sh
assert_rc "an unwired hook: exits 0" 0
assert_contains "an unwired hook is warned about" "[session-context] WARNING: scripts/feedback-log.sh is not wired in .claude/settings.json"
assert_contains "the warning names the hand merge" "UserPromptSubmit"
assert_contains "the warning names the Codex hooks file too" ".codex/hooks.json"
echo '{"hooks":{"UserPromptSubmit":[{"hooks":[{"command":"bash scripts/feedback-log.sh","timeout":5}]}]}}' > .claude/settings.json
run bash scripts/session-context.sh
assert_not_contains "a wired hook is not warned about" "is not wired"
rm -rf .claude
run bash scripts/session-context.sh
assert_contains "a missing settings.json counts as unwired" "is not wired in .claude/settings.json"
mkdir -p .codex
echo '{"hooks":{"UserPromptSubmit":[{"hooks":[{"command":"bash scripts/feedback-log.sh"}]}]}}' > .codex/hooks.json
run bash scripts/session-context.sh
assert_not_contains "a hook wired only in .codex/hooks.json is not warned about" "is not wired"
echo '{}' > .codex/hooks.json
run bash scripts/session-context.sh
assert_contains "a .codex/hooks.json without the hook is still unwired" "is not wired in .claude/settings.json"
rm -rf .codex
mv scripts/preferences.sh scripts/preferences.sh.off
run bash scripts/session-context.sh
assert_not_contains "without scripts/preferences.sh the warning is skipped" "is not wired"
mv scripts/preferences.sh.off scripts/preferences.sh
rm -rf docs/preferences
run bash scripts/session-context.sh
assert_not_contains "no registers: the summary disappears again" "Preferences:"
t_cleanup

# Preference rules at session start: ID and Rule per area, read by awk.
make_fixture
cp_script session-context.sh
git add scripts && git commit -q -m "chore: scripts"
mkdir -p docs/preferences
echo "# Preference registers" > docs/preferences/README.md
run bash scripts/session-context.sh
assert_not_contains "no registers: no rule lines" "Preferences ("
cat > docs/preferences/film.md <<'REG'
# Film

| ID | Rule | Source | Check |
|---|---|---|---|
| FILM-001 | Titles stay on screen two seconds. | 2026-11-08: "hold titles longer" | Review |
| FILM-002 | Use a\|b alike. | 2026-11: "pipes" | Review |

```
| ID | Rule | Source | Check |
|---|---|---|---|
| FENCED-001 | Fenced example row. | 2026-01 | Review |
```

## Baselines

| Kind | Reference | Owns | Check |
|---|---|---|---|
| BASEKIND | `scripts/session-context.sh` 2026-11-08 | BASEOWNS | Review |
REG
printf '# UI\r\n\r\n| ID | Rule | Source | Check | Repeats |\r\n|---|---|---|---|---|\r\n| UI-001 | Labels stay short. | 2026-11-08: "short" | Review | 2 |\r\n| UI-002 | Buttons use the brand colour. | 2026-11 | Review | |\r\n' > docs/preferences/ui.md
run bash scripts/session-context.sh
assert_rc "rules: exits 0" 0
assert_contains "rules: the summary line stays" "[session-context] Preferences: film, ui (4 rules, 4 Review)"
assert_contains "rules: grouped by area with ID and Rule" "[session-context] Preferences (film): FILM-001 Titles stay on screen two seconds. FILM-002 Use a|b alike."
assert_contains "rules: a CRLF register is read without CR" "[session-context] Preferences (ui): UI-001 Labels stay short. UI-002 Buttons use the brand colour."
assert_eq "rules: no carriage return reaches the output" "0" "$(printf '%s' "$OUT" | tr -cd '\r' | wc -c | tr -d ' ')"
assert_not_contains "rules: a fenced example row is not printed" "FENCED-001"
assert_not_contains "rules: baselines rows are not printed" "BASEKIND"
assert_not_contains "rules: a baselines Owns cell is not printed" "BASEOWNS"
assert_not_contains "rules: Source text is not printed" "hold titles longer"
# Over the cap: one line names the files that hold the rest.
{
  printf '# Big\n\n| ID | Rule | Source | Check |\n|---|---|---|---|\n'
  for i in $(seq 1 120); do printf '| BIG-%03d | Rule number %03d keeps its words short and plain. | 2026-11-08: "x" | Review |\n' "$i" "$i"; done
} > docs/preferences/big.md
printf '# Zed\n\n| ID | Rule | Source | Check |\n|---|---|---|---|\n| ZED-001 | Last one. | 2026-11 | Review |\n' > docs/preferences/zed.md
run bash scripts/session-context.sh
assert_rc "cap: exits 0" 0
assert_contains "cap: the first rules still print" "BIG-001 Rule number 001 keeps its words short and plain."
assert_contains "cap: the overflow line names the file that was cut" "docs/preferences/big.md"
assert_contains "cap: the overflow line names the later file" "docs/preferences/zed.md"
assert_not_contains "cap: a rule past the cap is not printed" "BIG-120"
assert_not_contains "cap: a later file's rule is not printed" "ZED-001"
printed="$(printf '%s\n' "$OUT" | grep '^\[session-context\] Preferences (' | LC_ALL=C wc -c | tr -d ' ')"
if (( printed <= 4000 && printed > 3000 )); then t_ok "cap: the printed rule lines stay within 4000 bytes ($printed)"; else t_bad "cap: the printed rule lines stay within 4000 bytes ($printed)"; fi
t_cleanup

# Template update awareness. The template URL is a local repo so no network
# is touched; TEMPLATE_UPDATE_SYNC=1 runs the cache refresh in the foreground.
make_fixture
cp_script session-context.sh template-sync.sh
TMPL="$FIX/tmpl"
mkdir -p "$TMPL/scripts" && git -C "$TMPL" init -q . && git -C "$TMPL" config user.email t@example.invalid && git -C "$TMPL" config user.name t
echo a > "$TMPL/scripts/a.sh"; echo "# t" > "$TMPL/AGENTS.md"
git -C "$TMPL" add . && git -C "$TMPL" commit -q -m "feat: a" && git -C "$TMPL" tag template-v0.9.0
echo b >> "$TMPL/scripts/a.sh"
git -C "$TMPL" commit -q -am "feat: b" && git -C "$TMPL" tag template-v0.10.0
SHA="$(git -C "$TMPL" rev-parse HEAD)"
mkdir -p docs/lessons
touch .start-done
set_synced() { # url ref [line-suffix]
  printf '# x
- Template: %s %s%s
' "$1" "$2" "${3:-}" > AGENTS.md
  printf 'template-sync: %s 2026-01-01
' "$2" > docs/lessons/MAINTENANCE.log
}
UPD="Template update available: template-v0.10.0"

set_synced "$TMPL" template-v0.9.0
rm -rf .work/template-sync
run env TEMPLATE_UPDATE_SYNC=1 bash scripts/session-context.sh
assert_rc "update check exits 0" 0
assert_contains "older synced tag gets the update line" "[session-context] $UPD (synced template-v0.9.0). Run /template-update."
assert_eq "the cache holds the newest tag" "template-v0.10.0" "$(cat .work/template-sync/latest-tag 2>/dev/null)"

set_synced "$TMPL" template-v0.10.0
run env TEMPLATE_UPDATE_SYNC=1 bash scripts/session-context.sh
assert_not_contains "synced to the newest tag prints no update line" "Template update available"

set_synced "$TMPL" "$SHA"
run env TEMPLATE_UPDATE_SYNC=1 bash scripts/session-context.sh
assert_contains "a sha sync gets the update line" "$UPD (synced $SHA)"

set_synced "$TMPL" template-v0.9.0 " (see notes)"
run env TEMPLATE_UPDATE_SYNC=1 bash scripts/session-context.sh
assert_not_contains "a Template line with prose prints nothing" "Template update available"

set_synced "$TMPL" template-v0.9.0
run env TEMPLATE_UPDATE_CHECK=0 TEMPLATE_UPDATE_SYNC=1 bash scripts/session-context.sh
assert_not_contains "TEMPLATE_UPDATE_CHECK=0 silences the block" "Template update available"
assert_contains "other lines still print with the check off" "Kernel rule 7"

echo template-v9.9.9 > .work/template-sync/latest-tag
run env TEMPLATE_UPDATE_SYNC=1 bash scripts/session-context.sh
assert_contains "a fresh cache is used without refresh" "Template update available: template-v9.9.9 (synced template-v0.9.0)"

set_synced "$TMPL/missing" template-v0.9.0
rm -rf .work/template-sync
run env TEMPLATE_UPDATE_SYNC=1 bash scripts/session-context.sh
assert_rc "unreachable template with no cache exits 0" 0
assert_not_contains "unreachable template prints no update line" "Template update available"
assert_contains "unreachable template keeps the other lines" "Kernel rule 7"
mkdir -p .work/template-sync && echo template-v0.10.0 > .work/template-sync/latest-tag
touch -d '3 days ago' .work/template-sync/latest-tag
run env TEMPLATE_UPDATE_SYNC=1 bash scripts/session-context.sh
assert_rc "unreachable template with a stale cache exits 0" 0
assert_contains "a failed refresh keeps the old cache" "$UPD (synced template-v0.9.0)"

# The real background refresh path (no TEMPLATE_UPDATE_SYNC) in project mode
# with no cache: the hook returns without waiting, prints its normal lines and
# no update line. The unreachable URL makes the detached job fail fast; its
# result is deliberately not awaited or asserted.
set_synced "$TMPL/missing" template-v0.9.0
rm -rf .work/template-sync
run bash scripts/session-context.sh
assert_rc "background refresh path exits 0" 0
assert_contains "background refresh path keeps the other lines" "Kernel rule 7"
assert_contains "background refresh path prints the project mode line" "Project mode (start has run)"
assert_not_contains "background refresh path prints no update line" "Template update available"

# Template mode: release pending count over the synced set only.
rm -f .start-done
rm -rf .work/template-sync
git add -A >/dev/null 2>&1; git commit -q -m "chore: fixture" 2>/dev/null
run bash scripts/session-context.sh
assert_not_contains "no template tag means no release line" "Template release pending"
git tag template-v0.1.0
echo n > notes.txt; git add notes.txt; git commit -q -m "docs: notes"
run bash scripts/session-context.sh
assert_not_contains "a non-synced file does not raise the count" "Template release pending"
echo "# c" >> scripts/session-context.sh; git commit -q -am "feat: touch a synced script"
run bash scripts/session-context.sh
assert_rc "a touched hook still exits 0" 0
assert_contains "a synced-set commit raises the count" "[session-context] Template release pending: 1 synced-set commits since template-v0.1.0. Cut one with scripts/template-release.sh."
assert_not_contains "a count-only line has no kernel sentence" "The kernel or rules index changed."

# Fresh tag with an AGENTS.md carrying a kernel block, rules index and Project
# decisions, plus a lessons file longer than its 12 synced header lines.
cat > AGENTS.md <<'EOF'
<!-- KERNEL:BEGIN -->
1. rule one
<!-- KERNEL:END -->
## Standards
- s
## Rules index (triggered)
- index one
## Project decisions
- Purpose: p
EOF
mkdir -p docs/lessons
seq 1 20 > docs/lessons/PENDING.md
git add -A; git commit -q -m "chore: agents and lessons"
git tag template-v0.2.0
run bash scripts/session-context.sh
assert_not_contains "a fresh tag clears the release line" "Template release pending"

sed -i '15s/.*/changed/' docs/lessons/PENDING.md
git commit -q -am "docs: lesson data below the header"
run bash scripts/session-context.sh
assert_not_contains "a lessons edit below line 12 does not raise the count" "Template release pending"

sed -i 's/^- Purpose: p/- Purpose: q/' AGENTS.md
git commit -q -am "docs: project decisions"
run bash scripts/session-context.sh
assert_not_contains "a Project decisions edit does not raise the count" "Template release pending"

sed -i 's/^- index one/- index two/' AGENTS.md
git commit -q -am "docs: rules index"
run bash scripts/session-context.sh
assert_rc "a rules index change exits 0" 0
# One definition of synced-set (template-sync.sh --synced-commits): an AGENTS.md
# commit that changes the rules index counts itself, so the count is 1 here, not
# the 0 the old path-only count printed.
assert_contains "a rules index change prints the line at count 1" "Template release pending: 1 synced-set commits since template-v0.2.0. Cut one with scripts/template-release.sh. The kernel or rules index changed."

# A change to the first 12 lines of a lessons header file after the newest tag
# is a synced-set commit of kind header (a fresh tag first, so the count is 1).
git tag template-v0.3.0
run bash scripts/session-context.sh
assert_not_contains "a new tag clears the pending line again" "Template release pending"
sed -i '3s/.*/header changed/' docs/lessons/PENDING.md
git commit -q -am "docs: lessons header line"
run bash scripts/session-context.sh
assert_contains "a lessons header edit prints the line at count 1" "Template release pending: 1 synced-set commits since template-v0.3.0. Cut one with scripts/template-release.sh."
assert_not_contains "a header-only change has no kernel sentence" "The kernel or rules index changed."

# One commit that adds a core-path file AND edits the rules index must still
# print the kernel sentence: the kind order puts agents first, so the core path
# does not hide the AGENTS.md change.
git tag template-v0.4.0
echo "# x" > scripts/extra_core.sh; chmod +x scripts/extra_core.sh
sed -i 's/^- index two/- index three/' AGENTS.md
git add -A; git commit -q -m "feat: core file and rules index together"
run bash scripts/session-context.sh
assert_contains "a core file plus rules index edit prints the kernel sentence at count 1" "Template release pending: 1 synced-set commits since template-v0.4.0. Cut one with scripts/template-release.sh. The kernel or rules index changed."

t_cleanup

# Setup line (doctor's required checks only): PATH shims in front of the real
# PATH. No gh, winget, brew or curl call may happen at session start.
make_fixture
cp_script session-context.sh doctor.sh find-python.sh
git add scripts && git commit -q -m "chore: scripts"
SHIMS="$(mktemp -d "${TMPDIR:-/tmp}/template-selftest.shim.XXXXXX")"
for t in gh winget brew curl; do
  printf '#!%s\nprintf "%%s\\n" "%s $*" >> "%s/log"\nexit 1\n' "$BASH" "$t" "$SHIMS" > "$SHIMS/$t"
  chmod +x "$SHIMS/$t"
done
printf '#!%s\nexit 0\n' "$BASH" > "$SHIMS/python3"; chmod +x "$SHIMS/python3"
: > "$SHIMS/log"
run env PATH="$SHIMS:$PATH" bash scripts/session-context.sh
assert_rc "all required tools work: exits 0" 0
assert_not_contains "all required tools work: no Setup line" "Setup:"
assert_eq "session start calls no gh, winget, brew or curl" "" "$(cat "$SHIMS/log")"
case "$SHIMS" in */template-selftest.shim.*) rm -rf "$SHIMS" ;; esac
t_cleanup

# Maintenance cadence: one line when MAINTENANCE.log holds no "YYYY-MM-DD
# maintain:" entry within 35 days (or no log); silent otherwise. A pure file
# read; LESSONS_TODAY fixes the date.
make_fixture
cp_script session-context.sh
mkdir -p docs/lessons
export LESSONS_TODAY=2026-11-17
LOG=docs/lessons/MAINTENANCE.log
rm -f "$LOG"
run bash scripts/session-context.sh
assert_rc "no log: exits 0" 0
assert_contains "no log: the cadence line is printed" "[session-context] Maintenance: no maintain pass recorded in docs/lessons/MAINTENANCE.log"
: > "$LOG"
run bash scripts/session-context.sh
assert_contains "empty log: the cadence line is printed" "Maintenance: no maintain pass recorded"
printf '%s
' '2026-11-16 expire: L001 archived to .archive/lessons/L001.md - x' 'template-sync: template-v0.1.0 2026-11-16' > "$LOG"
run bash scripts/session-context.sh
assert_contains "expire and template-sync lines are not maintain entries" "Maintenance: no maintain pass recorded"
printf '%s
' '2026-10-13 maintain: pass' > "$LOG"
run bash scripts/session-context.sh
assert_not_contains "a maintain entry 35 days old is fresh" "Maintenance:"
printf '%s
' '2026-10-12 maintain: pass' > "$LOG"
run bash scripts/session-context.sh
assert_rc "a stale log still exits 0" 0
assert_contains "a maintain entry 36 days old is stale and its date is named" "Maintenance: last maintain pass 2026-10-12, over 35 days ago"
printf '%s
' '2026-01-05 maintain: old' '2026-11-10 maintain: new' '2026-02-01 maintain: older' > "$LOG"
run bash scripts/session-context.sh
assert_not_contains "the newest maintain entry counts, wherever it sits" "Maintenance:"
printf '%s
' '2026-11-10 maintain: crlf' > "$LOG"
run bash scripts/session-context.sh
assert_not_contains "a CRLF log is read" "Maintenance:"
unset LESSONS_TODAY

# Papercuts: one line naming the command, only while scripts/papercut.sh exists.
make_fixture
cp_script session-context.sh
run bash scripts/session-context.sh
assert_not_contains "no papercut script: no line" "papercut"
cp_script papercut.sh
run bash scripts/session-context.sh
assert_rc "with the papercut script: exits 0" 0
assert_contains "with the papercut script: the command is named" "[session-context] Papercuts: a tool, doc or guard got in your way? File it at once: bash scripts/papercut.sh add"
assert_eq "and it is one line" 1 "$(printf '%s\n' "$OUT" | grep -c 'Papercuts:')"
t_cleanup

t_finish
