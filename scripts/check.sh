#!/usr/bin/env bash
# check.sh - the single gauntlet. CI runs this exact script, so local and CI
# cannot diverge. Usage: ./scripts/check.sh [--full-mutation] [--quick] [--fast]
# --quick is the working lane: the wired stack block skips mutation and the
# production build when QUICK=1; the always section (step 4) never skips,
# except the ship-readiness half of the task lint (4e), which is full-gate only.
# --fast is --quick with one more cut: the template self-tests (4g) run only
# for the files changed since the merge base with main (fast_select below).
# It is not the full gate: the full gate runs once at task finish and in CI.
# CHECK_FAST_BASE names the diff base for --fast instead of the merge base.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

CHECK_START=$SECONDS
FULL_MUTATION=0
QUICK=0
FAST=0
for arg in "$@"; do
  case "$arg" in
    --full-mutation) FULL_MUTATION=1 ;;
    --quick) QUICK=1 ;;
    --fast) FAST=1; QUICK=1 ;;
    *) echo "unknown flag: $arg (supported: --full-mutation, --quick, --fast)" >&2; exit 2 ;;
  esac
done
export QUICK

fail() { echo "CHECK FAILED: $*" >&2; exit 1; }

# The --fast notice is printed first and again on exit, pass or fail, so a
# green --fast run can never be read as the full gate.
FAST_NOTICE="check --fast: NOT the full gate - self-tests ran only for the changed files; run ./scripts/check.sh once at task finish (CI runs the full gate)"
if (( FAST )); then
  echo "$FAST_NOTICE"
fi
# One EXIT trap for both exit lines: a second trap would replace the first.
# TREE_LINE is set before the mode gates; the tree line is printed on a clean
# full run only (ADR 0017), since a --quick or --fast run is not the verify
# output a reviewer may cite.
TREE_LINE=0
on_exit() {
  local rc=$? tid
  if (( TREE_LINE && rc == 0 && ! QUICK )); then
    tid="$(bash scripts/tree-id.sh)" || tid="N/A - scripts/tree-id.sh failed or is missing"
    echo "check.sh: verified tree $tid"
  fi
  if (( FAST )); then echo "$FAST_NOTICE (exit $rc)"; fi
}
trap on_exit EXIT

# BEGIN fast-selection
# fast_changed: print every path changed since the diff base (CHECK_FAST_BASE,
# else the merge base of HEAD with origin/main or main), committed, staged,
# unstaged or untracked, one per line. Old and new names of a rename are both
# printed. Returns 1 when no base resolves, so the caller runs everything.
fast_changed() {
  local base="${CHECK_FAST_BASE:-}" ref
  if [[ -z "$base" ]]; then
    for ref in origin/main main; do
      if git rev-parse -q --verify "$ref^{commit}" >/dev/null 2>&1; then
        base="$(git merge-base HEAD "$ref" 2>/dev/null)" || base=""
        [[ -n "$base" ]] && break
      fi
    done
  fi
  [[ -n "$base" ]] || return 1
  git -c core.quotepath=off diff --name-only --no-renames "$base" -- || return 1
  git -c core.quotepath=off ls-files --others --exclude-standard || return 1
}
# fast_select: read changed paths on stdin and print the self-test files to
# run, sorted, one per line, or the single word ALL. When unsure it runs more,
# never fewer: a changed test file runs itself; any other path runs every test
# file whose text names its basename (a script, fixture, doc or lib.sh); a
# changed path under scripts/, tests/template/, .claude/ or .codex/ widens to
# every test when no test names it (untested tooling may still break one),
# when it no longer exists (a deleted or renamed script: tests that reach it
# indirectly cannot be traced), or when every test names it (lib.sh). One
# reason line per selection goes to stderr ("changed-test", "owner:<path>",
# "widen:<path>") so a surprising selection can be traced.
# Exception: a path under .work/ selects nothing. It is task state no test
# reads, and tests use the same basenames for their own fixture files.
# Exception: a path tests/template/selftest-inputs.list declares "exists:" is
# only required to be present, no test reads its content (tests name .work/
# TASK.md for their own fixture copy), so its basename selects nothing; the
# reuse key already ignores it, and selecting by name would run heavy tests
# on every task-state edit. A missing list file changes nothing (select by name).
fast_select() {
  local f b t hit nhit all=0 sel=() ntests=0 line
  local inputs=tests/template/selftest-inputs.list
  local tests=(tests/template/test_*.sh)
  for t in "${tests[@]}"; do [[ -f "$t" ]] && ntests=$((ntests + 1)); done
  while IFS= read -r f || [[ -n "$f" ]]; do
    [[ -n "$f" ]] || continue
    case "$f" in
      tests/template/test_*.sh)
        if [[ -f "$f" ]]; then
          sel+=("$f")
          echo "check --fast: select $f (changed-test)" >&2
        fi
        continue ;;
      .work/*) echo "check --fast: skip $f (task state under .work/)" >&2; continue ;;
    esac
    case "$f" in
      scripts/*|tests/template/*|.claude/*|.codex/*)
        if [[ ! -e "$f" ]]; then
          all=1
          echo "check --fast: widen to every test (widen:$f, deleted or renamed)" >&2
          continue
        fi ;;
    esac
    if [[ -f "$inputs" ]]; then
      line=""
      while IFS= read -r line || [[ -n "$line" ]]; do
        line="${line%$'\r'}"
        [[ "$line" == "exists: $f" || "$line" == "exists:$f" ]] && break
        line=""
      done < "$inputs"
      if [[ -n "$line" ]]; then
        echo "check --fast: skip $f (exists-only: no test reads its content)" >&2
        continue
      fi
    fi
    b="${f##*/}"
    hit=0
    nhit=0
    for t in "${tests[@]}"; do
      [[ -f "$t" ]] || continue
      if grep -qF -- "$b" "$t"; then hit=1; nhit=$((nhit + 1)); sel+=("$t"); fi
    done
    if (( hit && nhit == ntests )); then
      all=1
      echo "check --fast: widen to every test (widen:$f, every test names it)" >&2
    elif (( hit )); then
      echo "check --fast: select $nhit test(s) that name $b (owner:$f)" >&2
    else
      case "$f" in
        scripts/*|tests/template/*|.claude/*|.codex/*)
          all=1
          echo "check --fast: widen to every test (widen:$f, no test names it)" >&2 ;;
      esac
    fi
  done
  if (( all )); then echo ALL; return 0; fi
  (( ${#sel[@]} )) || return 0
  printf '%s\n' "${sel[@]}" | sort -u
}
# END fast-selection

# fast_selftest: step 4g under --fast. The selection and its reason are
# printed so a reader can see which tests did not run.
fast_selftest() {
  local changed sel f
  local -a files=()
  if ! changed="$(fast_changed)"; then
    echo "check --fast: no diff base (set CHECK_FAST_BASE or fetch main); running every self-test"
    ./scripts/selftest.sh || gerr "scripts/selftest.sh failed"
    return 0
  fi
  sel="$(fast_select <<< "$changed")"
  if [[ "$sel" == ALL ]]; then
    echo "check --fast: a changed script or test helper maps to no single test; running every self-test"
    ./scripts/selftest.sh || gerr "scripts/selftest.sh failed"
  elif [[ -z "$sel" ]]; then
    echo "check --fast: no self-test maps to the changed files; none run"
  else
    while IFS= read -r f; do files+=("$f"); done <<< "$sel"
    echo "check --fast: self-tests for the changed files: ${files[*]}"
    ./scripts/selftest.sh "${files[@]}" || gerr "scripts/selftest.sh failed"
  fi
}

# BEGIN blueprint-parity
# blueprint_parity BLUEPRINT FILE...: print one problem per line. The tree in
# section 2 of the blueprint lists files indented under their directories; the
# full path of each entry is built by walking the indentation (two spaces per
# level). Forward: every FILE must appear in the tree by its full path, or sit
# under a directory the tree lists as a summary entry (a directory with no
# children listed, such as .codex/agents/). Reverse: every file the tree lists
# must exist in the repository.
blueprint_tree() {
  awk '
    function flush(   i, k, ind, isdir, nxt) {
      for (i = 1; i <= n; i++) {
        ind = lvl[i]
        nxt = (i < n) ? lvl[i + 1] : -1
        if (isd[i]) print ((nxt > ind) ? "D " : "L ") pth[i]
        else print "F " pth[i]
      }
    }
    /^## 2\./ { sec = 1; next }
    /^## / { sec = 0; fence = 0; next }
    !sec { next }
    /^```/ { fence = !fence; next }
    !fence { next }
    {
      sub(/\r$/, "")
      line = $0
      sub(/[ \t]+#.*$/, "", line)
      if (line ~ /^[ \t]*$/) next
      match(line, /^ */); ind = RLENGTH
      name = line; sub(/^ +/, "", name); sub(/[ \t].*$/, "", name)
      lv = int(ind / 2)
      pre = (lv > 0) ? stack[lv - 1] : ""
      full = pre name
      n++; lvl[n] = lv; pth[n] = full; isd[n] = (name ~ /\/$/)
      if (isd[n]) stack[lv] = full
    }
    END { flush() }' "$1"
}

blueprint_parity() {
  local bp="$1" f entry kind path anc ok tree
  shift
  tree="$(blueprint_tree "$bp")"
  # Whole-line matches on the newline-framed tree, not printf | grep -q: an
  # early-exit reader can end the writer with SIGPIPE under pipefail once the
  # tree outgrows the pipe buffer ("printf: write error: Broken pipe").
  local nl=$'\n'
  for f in "$@"; do
    ok=0
    case "$nl$tree$nl" in *"${nl}F $f${nl}"*) ok=1 ;; esac
    if (( ! ok )); then
      anc="$f"
      while [[ "$anc" == */* ]]; do
        anc="${anc%/*}"
        case "$nl$tree$nl" in *"${nl}L $anc/${nl}"*) ok=1; break ;; esac
      done
    fi
    (( ok )) || echo "$bp section 2 does not list $f by its full path"
  done
  while IFS= read -r entry; do
    kind="${entry%% *}"; path="${entry#* }"
    [[ "$kind" == F ]] || continue
    [[ -e "$path" ]] || echo "$bp section 2 lists $path but it does not exist in the repository"
  done <<< "$tree"
}

# blueprint_core_unlisted BLUEPRINT FILE...: print one problem per line for
# each FILE under a core folder that section 2 does not list. Rule: a FILE is
# listed when its full path is a tree entry, or when an ancestor directory is a
# summary entry (a directory with no children listed, e.g. .codex/agents/).
# Prefer explicit listing; a summary entry is the documented exception. Files
# outside the core folders are not checked. There are no other exclusions.
blueprint_core_unlisted() {
  local bp="$1" f anc skip tree c
  shift
  tree="$(blueprint_tree "$bp")"
  local nl=$'\n'
  for f in "$@"; do
    skip=1
    for c in scripts/ tests/template/ docs/procedures/ docs/rules/ docs/decisions/ docs/profiles/ .claude/ .codex/ .agents/ .github/; do
      if [[ "$f" == "$c"* ]]; then skip=0; break; fi
    done
    (( skip )) && continue
    case "$nl$tree$nl" in *"${nl}F $f${nl}"*) continue ;; esac
    anc="$f"
    while [[ "$anc" == */* ]]; do
      anc="${anc%/*}"
      case "$nl$tree$nl" in *"${nl}L $anc/${nl}"*) skip=1; break ;; esac
    done
    (( skip )) && continue
    echo "$bp section 2 does not list tracked core file $f (add it to docs/BLUEPRINT.md section 2)"
  done
}
# END blueprint-parity

# Step 1 (always): kernel integrity.
./scripts/kernel-hash.sh --verify

# Step 2 (always): AGENTS.md hard line budget.
lines="$(wc -l < AGENTS.md)"
if (( lines > 180 )); then
  fail "AGENTS.md is $lines lines; the hard budget is 180. Move detail to docs/rules/ or archive lessons."
fi
echo "line-budget: OK (AGENTS.md = $lines/180)"

# Step 3 (always, non-fatal): untracked-files report. New modules that pass
# locally while never being staged are a known CI-breaker.
untracked="$(git status --porcelain | grep '^??' || true)"
if [[ -n "$untracked" ]]; then
  echo "------------------------------------------------------------------"
  echo "WARNING: untracked files exist. Resolve each one deliberately:"
  echo "stage it or ignore it, never leave it ambiguous."
  echo "$untracked" | sed 's/^?? /  /'
  echo "------------------------------------------------------------------"
fi

# Step 4 (always, both modes): the checks that are valid before and after
# start. Nothing here is skipped by --quick: they are fast and they are the
# ones that protect the memory caps and the style rule in every project.
gfail=0
gerr() { echo "CHECK FAILED: $*" >&2; gfail=1; }

# 4a. Style: plain hyphens only (kernel rule 20), and no typographic or
# mis-encoded characters. Scans tracked files and untracked files that are not
# ignored, so a new file cannot carry a dash past a local run.
#
# Exemptions: tests/style-exempt.list (one git pathspec per line, "#" comments,
# blank lines ignored) names vendored or captured third-party files that skip
# THESE style scans only. A wildcard is refused: name a file, or a folder with
# a trailing "/". An entry that matches no tracked file is stale and fails,
# except one under docs/library/ in a project that carries no library: it
# comes with the template and can hide nothing there. The
# secret scan never reads this list, and a file must never be hidden from the
# style scans with a .gitattributes -diff, which also hides it from every
# diff-based secret scan.
#
# Engine: git grep -P where git has PCRE; otherwise a portable fallback (grep
# on the literal UTF-8 byte sequences of the same characters) so the scan never
# silently skips. CHECK_FORCE_NO_PCRE=1 forces the fallback and
# CHECK_FORCE_NO_FALLBACK=1 also disables it; both are test-only inputs. With
# neither engine the step fails, except in CI (CI=true), which has PCRE and
# defers with a warning.
# The first 20 matches are printed with sed, which reads all its input: a
# pipe into head ends the writer with SIGPIPE under pipefail (exit 141) once
# the list outgrows the pipe buffer.
style_ex=(.)
style_exempt_list="tests/style-exempt.list"
if [[ -f "$style_exempt_list" ]]; then
  while IFS= read -r ent || [[ -n "$ent" ]]; do
    [[ -z "$ent" || "$ent" == \#* ]] && continue
    norm="${ent#./}"; norm="${norm%/}"
    if [[ -z "$norm" || "$norm" == . || "$ent" == /* ]]; then
      gerr "$style_exempt_list: '$ent' names the whole tree (or an absolute path), which would switch the scans off; name a tracked file, or a folder with a trailing /"
      continue
    fi
    if [[ "$ent" == *[\*\?\[]* || "$ent" == :* ]]; then
      gerr "$style_exempt_list: '$ent' is a wildcard or pathspec magic; name a tracked file, or a folder with a trailing /"
      continue
    fi
    if [[ -z "$(git ls-files -- ":(literal)$ent")" ]]; then
      [[ "$norm" == docs/library/* && -z "$(git ls-files -- docs/library)" ]] && continue
      gerr "$style_exempt_list: stale exemption '$ent' matches no tracked file; remove it"
      continue
    fi
    style_ex+=(":(exclude,literal)$ent")
  done < <(sed -e 's/\r$//' -e 's/^[[:space:]]*//' -e 's/[[:space:]]*$//' "$style_exempt_list")
fi

# The fallback patterns are literal UTF-8 bytes (grep -E under LC_ALL=C), the
# same characters the PCRE patterns name by code point.
printf -v S_EN '\xe2\x80\x93'
printf -v S_EM '\xe2\x80\x94'
S_DASH_ERE="$S_EN|$S_EM"
printf -v S_CHARS_ERE '\xe2\x80\x98|\xe2\x80\x99|\xe2\x80\x9c|\xe2\x80\x9d|\xe2\x80\xa6|\xc2\xa0|\xef\xbf\xbd|\xc3\x83\xc2[\x80-\xbf]|\xc3\xa2\xe2\x82\xac'

style_engine="none"
if [[ "${CHECK_FORCE_NO_PCRE:-}" != 1 ]]; then
  prc=0
  git grep -P -q -e x -- . >/dev/null 2>&1 || prc=$?
  (( prc <= 1 )) && style_engine="pcre"
fi
if [[ "$style_engine" == none && "${CHECK_FORCE_NO_FALLBACK:-}" != 1 ]]; then
  if LC_ALL=C grep -E -q -e "$S_DASH_ERE" <<< "a${S_EN}b" 2>/dev/null; then
    style_engine="grep"
  fi
fi

# style_scan LABEL PCRE_PATTERN ERE_PATTERN MESSAGE
style_scan() {
  local label="$1" pcre="$2" ere="$3" msg="$4" found="" rc=0
  case "$style_engine" in
    pcre)
      found="$(git grep --untracked --exclude-standard -IPn -e "$pcre" -- "${style_ex[@]}" 2>/dev/null)" || rc=$?
      (( rc > 1 )) && { gerr "git grep -P failed while scanning for $label"; return; }
      ;;
    grep)
      # /dev/null keeps grep from reading stdin when the file list is empty.
      found="$(git ls-files -z -co --exclude-standard -- "${style_ex[@]}" | LC_ALL=C xargs -0 grep -InHE -e "$ere" /dev/null 2>/dev/null)" || true
      ;;
    *)
      if [[ "${CI:-}" == true ]]; then
        echo "WARNING: no PCRE and no fallback scanner; $label check deferred."
      else
        gerr "cannot scan for $label: git grep -P is unavailable and the grep fallback cannot run; install git with PCRE or GNU grep (CI=true only defers this)"
      fi
      return
      ;;
  esac
  if [[ -n "$found" ]]; then
    printf '%s\n' "$found" | sed -n '1,20p'
    gerr "$msg"
  fi
}
style_scan "dashes" '[\x{2013}\x{2014}]' "$S_DASH_ERE" "em or en dash found; plain hyphens only"
# Typographic and mis-encoded characters: curly quotes, the ellipsis
# character, non-breaking space, the replacement character, and UTF-8 that
# was decoded as Latin-1 or Windows-1252 (an A-tilde or a-circumflex-euro
# pair). They break greps and diffs and usually mean pasted or mangled text.
style_scan "typographic characters" '[\x{2018}\x{2019}\x{201C}\x{201D}\x{2026}\x{00A0}\x{FFFD}]|\x{00C3}[\x{0080}-\x{00BF}]|\x{00E2}\x{20AC}' "$S_CHARS_ERE" "typographic or mis-encoded character found (curly quote, ellipsis, non-breaking space, replacement character or mojibake); use plain ASCII punctuation"

# 4b. Memory caps and mirror parity are mechanized (kernel rules 8 to 10):
# lesson count, entry fields, quarantine age, quarantine list, skills cap,
# .claude and .agents skill trees identical, rules files at most 40 lines.
./scripts/lessons.sh check || gerr "scripts/lessons.sh check failed"

# 4c. The task plan is a valid graph (docs/rules/orchestration.md).
./scripts/taskgraph.sh check || gerr "scripts/taskgraph.sh check failed"

# 4d. Decision records are numbered and formatted (docs/procedures/adr.md).
./scripts/adr.sh check || gerr "scripts/adr.sh check failed"

# 4e. Task state: ticked criteria name evidence, assumptions carry a status,
# an autopilot task that started has a plan verdict. The full gate (not
# --quick) also requires every assumption settled: an open one means the task
# is not ready to ship.
./scripts/tasklint.sh check || gerr "scripts/tasklint.sh check failed"
if (( ! QUICK )); then
  ./scripts/tasklint.sh ship || gerr "scripts/tasklint.sh ship failed (settle open assumptions; autopilot needs a PASS plan verdict)"
fi

# 4f. The documentation question set is well formed and its sources exist
# (docs/procedures/doc-eval.md).
./scripts/doc-eval.sh check || gerr "scripts/doc-eval.sh check failed"

# 4f2. Shell scripts keep their executable bit in the git index, in both
# modes, and before the self-tests so a slow local run still reaches it: Git
# Bash on Windows runs a script without the bit and commits it as 100644, and
# only Linux then refuses it. Covers scripts/ and tests/template/, except
# tests/template/fixtures/check.sh (a data copy of this file, 100644 on
# purpose) and scripts/stack-check.sh (project-owned, run through bash).
nonexec="$(git ls-files -s -- scripts tests/template | awk '$1 != "100755" && $4 ~ /\.sh$/ && $4 != "tests/template/fixtures/check.sh" && $4 != "scripts/stack-check.sh" {print $4}')"
[[ -z "$nonexec" ]] || gerr "scripts lost the executable bit in the git index (git update-index --chmod=+x <file>): $(echo $nonexec)"

# 4g. The template's own scripts are tested (docs/procedures/tests.md), in
# every mode, whenever the tests exist. --fast runs only the tests the
# changed files map to (fast_selftest above).
#
# The full run reuses a green result (scripts/selftest-reuse.sh): when no path
# named in tests/template/selftest-inputs.list changed since the last passing
# run on this checkout, and neither CI=true nor CHECK_SELFTEST=full is set, the
# self-tests are skipped and the line says so. Any doubt (no record, a changed
# input, a missing list) runs them, and a passing run outside CI records the
# key. A project synced from an older template has neither file and always
# runs them.
SELFTEST_DESC="skipped"
if [[ -d tests/template ]]; then
  st_start=$SECONDS
  if (( FAST )); then
    fast_selftest
    SELFTEST_DESC="$((SECONDS - st_start))s"
  else
    reuse_out=""
    reuse_ok=0
    reuse_able=0
    if [[ -f scripts/selftest-reuse.sh && -f tests/template/selftest-inputs.list ]]; then
      reuse_able=1
      if [[ "${CHECK_SELFTEST:-}" != full && "${CI:-}" != true ]] && reuse_out="$(bash scripts/selftest-reuse.sh check 2>&1)"; then
        reuse_ok=1
      fi
    fi
    if (( reuse_ok )); then
      echo "$reuse_out (CHECK_SELFTEST=full forces a run)"
      SELFTEST_DESC="reused"
    else
      # The key is taken before the run and recorded only if it is the same
      # after it: an input edited while the suite ran (the detached stop gate
      # lets work continue) was never tested, so it is never recorded (ADR 0019).
      pre_key=""
      if (( reuse_able )) && [[ "${CI:-}" != true ]]; then
        pre_key="$(bash scripts/selftest-reuse.sh key 2>/dev/null)" || pre_key=""
      fi
      if ./scripts/selftest.sh; then
        if [[ -n "$pre_key" ]]; then
          if [[ "$(bash scripts/selftest-reuse.sh key 2>/dev/null)" == "$pre_key" ]]; then
            bash scripts/selftest-reuse.sh record "$pre_key" || echo "WARNING: scripts/selftest-reuse.sh record failed; the next run will not reuse this result."
          else
            echo "selftest-reuse: an input changed while the self-tests ran; not recorded, so the next run tests it"
          fi
        fi
      else
        gerr "scripts/selftest.sh failed"
      fi
      SELFTEST_DESC="$((SECONDS - st_start))s"
    fi
  fi
fi
# timing_line: one line per successful full or fast run, so a slow step shows.
timing_line() {
  local stack="${1:-}" line
  line="check.sh: timing: selftest $SELFTEST_DESC"
  [[ -z "$stack" ]] || line="$line, stack ${stack}s"
  echo "$line, total $((SECONDS - CHECK_START))s"
}

# 4h. The "- Template: <url> <ref>" line names the last recorded template
# sync (docs/procedures/upstream.md). Offline; nothing to check in template
# mode; skipped where the project does not carry the sync script.
if [[ -f scripts/template-sync.sh ]]; then
  ./scripts/template-sync.sh --status || gerr "scripts/template-sync.sh --status failed (fix the - Template: line in AGENTS.md)"
fi

# 4i. The preference registers (docs/preferences/*.md) are well formed: every
# rule has a source date and a named check or Review, references exist, IDs
# are unique, baselines resolve. Warnings (an unwired feedback hook) are
# printed by the script and do not fail. Skipped where the project does not
# carry the script (docs/procedures/preferences.md).
if [[ -f scripts/preferences.sh ]]; then
  bash scripts/preferences.sh check || gerr "scripts/preferences.sh check failed (docs/preferences/README.md has the format)"
fi

# 4j. No private term (a gitignored list the owner keeps, docs/rules/
# security.md) in staged content, tracked paths, local branch names or
# unpushed commits. Without the list, as in CI, the script says so and
# passes. Skipped where the project does not carry the script.
if [[ -f scripts/private-terms.sh ]]; then
  bash scripts/private-terms.sh check || gerr "scripts/private-terms.sh check failed (a private term is in the repository; the lines above name where, masked)"
fi

# 4k. Test-code growth stays visible: past tests/BUDGET's ceiling plus its
# allowance, consolidate tests or raise the ceiling with a dated reason
# (docs/procedures/tests.md, "Test audit"). The script skips when tests/BUDGET
# is absent; skipped where the project does not carry the script.
if [[ -f scripts/test-budget.sh ]]; then
  bash scripts/test-budget.sh check || gerr "scripts/test-budget.sh check failed (the lines above say how far over tests/BUDGET the test code is)"
fi

# The tree line is armed here: both modes exit below, and on_exit prints it on a clean full run (ADR 0017).
TREE_LINE=1

# Step 5: template-mode gate. Before start runs there is no stack to
# check, so the gauntlet checks the template itself: a green badge means
# the template is intact, not merely that nothing executed.
if [[ ! -f .start-done ]]; then
  echo "TEMPLATE MODE - start has not run; running the template self-test."
  tfail=0
  terr() { echo "TEMPLATE SELF-TEST FAILED: $*" >&2; tfail=1; }

  # 5a. Shell syntax of every script.
  for s in scripts/*.sh; do
    bash -n "$s" || terr "bash -n: $s"
  done

  # 5b. Every shipped template file exists (the blueprint tree, mechanized).
  required=(
    AGENTS.md CLAUDE.md README.md BACKLOG.md BUILD_NOTES.md CONTRIBUTING.md
    SECURITY.md LICENSE manifest.md cliff.toml .kernel.hash .gitignore
    .editorconfig .gitattributes
    .github/workflows/ci.yml
    .github/pull_request_template.md
    .github/ISSUE_TEMPLATE/bug_report.yml
    docs/BLUEPRINT.md docs/ARCHITECTURE.md docs/operations.md
    docs/decisions/0001-template-architecture.md
    docs/decisions/0002-complexity-budgets-and-workflow-delegation.md
    docs/procedures/start.md docs/procedures/ship.md docs/procedures/retro.md
    docs/procedures/maintain.md docs/procedures/bugfix.md
    docs/procedures/audit.md docs/procedures/longjob.md
    docs/rules/architecture.md docs/rules/security.md
    docs/rules/data-provenance.md docs/rules/scientific-integrity.md
    docs/rules/destructive-actions.md docs/rules/ci-baseline.md
    docs/lessons/INDEX.md docs/lessons/PENDING.md docs/lessons/QUARANTINE.md
    docs/lessons/UPSTREAM.md
    scripts/check.sh scripts/check.ps1 scripts/check.cmd
    scripts/kernel-hash.sh scripts/ci-watch.sh scripts/new-task.sh
    scripts/bg.sh scripts/session-context.sh
    .work/TASK.md .work/done/.gitkeep .work/jobs/.gitkeep
    .claude/settings.json
    .claude/agents/reviewer.md .claude/agents/explore.md
    .claude/agents/worker.md .claude/agents/monitor.md
    .claude/skills/start/SKILL.md .claude/skills/ship/SKILL.md
    .claude/skills/retro/SKILL.md .claude/skills/maintain/SKILL.md
    .agents/skills/start/SKILL.md .agents/skills/ship/SKILL.md
    .agents/skills/retro/SKILL.md .agents/skills/maintain/SKILL.md
    .codex/agents/reviewer.toml .codex/agents/worker.toml
    .codex/agents/monitor.toml
    .archive/README.md
    docs/decisions/0003-self-improving-template.md
    docs/procedures/discover.md docs/procedures/bughunt.md
    docs/procedures/upstream.md docs/procedures/tests.md
    docs/rules/orchestration.md docs/rules/models.md
    docs/DEFECT_MEMORY.md
    docs/profiles/README.md docs/profiles/software/PROFILE.md
    docs/profiles/scientific/PROFILE.md
    docs/profiles/embedded-firmware/PROFILE.md
    docs/profiles/hardware-pcb/PROFILE.md
    docs/profiles/hardware-pcb/LAYOUT_PROCESS.md
    docs/profiles/hardware-pcb/CHECKS.md
    docs/profiles/data-analysis/PROFILE.md
    scripts/lessons.sh scripts/taskgraph.sh scripts/template-sync.sh
    scripts/template-release.sh scripts/fleet.sh
    .claude/skills/template-update/SKILL.md .agents/skills/template-update/SKILL.md
    tests/template/test_template_release.sh tests/template/test_fleet.sh
    scripts/dream.sh scripts/dream/dream.py scripts/dream/ruff.toml
    tests/template/test_dream.sh docs/procedures/dream.md
    docs/library/ruff.toml docs/profiles/ruff.toml
    tests/template/test_selftest.sh tests/template/fixtures/fake-ruff.sh
    .claude/agents/dreamer.md .codex/agents/dreamer.toml
    scripts/dream/taste.py tests/template/test_taste.sh
    .claude/agents/taste-dreamer.md .codex/agents/taste-dreamer.toml
    .claude/skills/dream/SKILL.md .agents/skills/dream/SKILL.md
    scripts/quickgate.sh scripts/selftest.sh
    tests/template/lib.sh tests/template/test_kernel_hash.sh
    tests/template/test_new_task.sh tests/template/test_lessons.sh
    tests/template/test_taskgraph.sh tests/template/test_template_sync.sh
    tests/template/test_quickgate.sh tests/template/test_check_always.sh
    tests/template/test_blueprint_parity.sh tests/template/fixtures/check.sh
    tests/template/test_style_scan.sh
    docs/decisions/0004-profile-agent-sets.md docs/library/README.md
    tests/template/test_profile_tools.sh
    docs/decisions/0005-department-agent-roster.md docs/roster/README.md
    docs/decisions/0006-claude-code-hooks-enforce-the-destructive-action-rule-and-th.md
    docs/procedures/adr.md scripts/adr.sh scripts/worker-git-guard.sh
    .claude/skills/adr/SKILL.md .agents/skills/adr/SKILL.md
    tests/template/test_adr.sh tests/template/test_ci_watch.sh
    tests/template/test_worker_git_guard.sh
    scripts/destructive-guard.sh scripts/stop-gate.sh scripts/tasklint.sh
    scripts/doc-eval.sh docs/procedures/doc-eval.md tests/docs/questions.md
    tests/template/test_destructive_guard.sh tests/template/test_stop_gate.sh
    tests/template/test_tasklint.sh tests/template/test_doc_eval.sh
    tests/template/test_session_context.sh tests/template/test_test_files.sh
    scripts/feedback-log.sh scripts/preferences.sh scripts/find-python.sh
    scripts/dream/feedback.py scripts/dream/preferences.py
    docs/preferences/README.md docs/procedures/preferences.md
    tests/template/test_feedback.sh tests/template/test_preferences.sh
    scripts/papercut.sh scripts/dream/papercut.py tests/template/test_papercut.sh
    tests/template/test_find_python.sh tests/template/test_taste_project.sh
    scripts/doctor.sh tests/template/test_doctor.sh
    .codex/hooks.json scripts/codex-hook.cmd tests/template/test_codex_hooks.sh
    scripts/private-terms.sh tests/template/test_private_terms.sh
    scripts/refuse-shell-stdin.sh scripts/hooks-dispatch.sh
    scripts/hooks/refuse_shell_stdin.py scripts/hooks/ruff.toml
    scripts/hooks/tests/test_refuse_shell_stdin.py
    tests/template/test_shell_stdin_hook.sh tests/template/test_hooks_dispatch.sh
    scripts/tree-id.sh tests/template/test_tree_id.sh
    scripts/dream/fleet.py tests/template/test_dream_fleet.sh
    scripts/profiles.sh tests/template/test_profiles.sh
    scripts/start-reset-lessons.sh tests/template/test_start_reset_lessons.sh
    scripts/selftest-reuse.sh tests/template/selftest-inputs.list
    tests/template/test_selftest_reuse.sh
    scripts/test-budget.sh tests/BUDGET tests/template/test_test_budget.sh
    scripts/fleet-status.sh tests/template/test_fleet_status.sh
    scripts/rating.sh tests/template/test_rating.sh
    tests/template/selftest-weights.txt docs/procedures/ci-cost.md
    docs/profiles/product-render/PROFILE.md
    scripts/push-scan.sh tests/template/test_push_scan.sh
    tests/template/check_always_lib.sh tests/template/test_check_always_fast.sh
    tests/template/test_check_always_selftest.sh tests/template/test_check_always_reuse.sh
    tests/template/test_check_always_template.sh tests/template/test_check_always_started.sh
    tests/template/test_ci_gate_files.sh
    scripts/doc-budget.sh tests/template/test_doc_budget.sh
    tests/docs/procedure-anchors.txt
    scripts/fleet-sync.sh tests/template/test_fleet_sync.sh
  )
  for f in "${required[@]}"; do
    [[ -f "$f" ]] || terr "required template file missing: $f"
  done

  # 5c. CLAUDE.md is exactly the one-line import.
  [[ "$(cat CLAUDE.md)" == "@AGENTS.md" ]] || terr "CLAUDE.md must be exactly '@AGENTS.md'"

  # 5d. Template placeholders intact; nothing pretends to be started.
  grep -q '{{FILLED_BY_START}}' AGENTS.md || terr "AGENTS.md lost its {{FILLED_BY_START}} placeholders"
  grep -q 'Status: TEMPLATE' AGENTS.md || terr "AGENTS.md lost its template status line"
  # The stack steps belong to each project's own scripts/stack-check.sh, so
  # the template carries the hand-off and never a stack-check.sh of its own.
  grep -q '\./scripts/stack-check\.sh ' scripts/check.sh || terr "check.sh lost its hand-off to scripts/stack-check.sh"
  [[ ! -e scripts/stack-check.sh ]] || terr "scripts/stack-check.sh is project-owned; the template must not ship one"
  # TASK.md is valid in two states: the pristine template, or a live
  # in-progress task file. Both must carry a declared Budget (ADR-0002).
  grep -q '^## Budget' .work/TASK.md || terr ".work/TASK.md lost its Budget section"
  if ! grep -q '{{title}}' .work/TASK.md && ! grep -q '^# Task: ' .work/TASK.md; then
    terr ".work/TASK.md is neither the pristine template nor an in-progress task"
  fi

  # 5e. Agent and skill frontmatter is structurally sound.
  for f in .claude/agents/*.md .claude/skills/*/SKILL.md .agents/skills/*/SKILL.md; do
    [[ "$(sed -n 1p "$f")" == '---' ]] || terr "frontmatter must open with ---: $f"
    grep -q '^name:' "$f" || terr "frontmatter missing name: $f"
    grep -q '^description:' "$f" || terr "frontmatter missing description: $f"
  done
  for f in .codex/agents/*.toml; do
    grep -q '^name = ' "$f" || terr "missing name field: $f"
    grep -q '^description = ' "$f" || terr "missing description field: $f"
    grep -q '^developer_instructions = ' "$f" || terr "missing developer_instructions field: $f"
  done

  # 5f. settings.json parses as JSON (Python exists in CI; degrades locally).
  # A subshell, so a missing or odd helper cannot end this script under set -e.
  PY="$(bash -c '. scripts/find-python.sh 2>/dev/null; printf %s "${PY:-}"')"
  if [[ -n "$PY" ]]; then
    "$PY" -c 'import json; json.load(open(".claude/settings.json"))' \
      || terr ".claude/settings.json is not valid JSON"
  else
    echo "WARNING: python not found; settings.json not validated here (CI validates it)."
  fi

  # 5g. The executable-bit check moved to the always section (step 4f2).

  # 5h. Every ADR a procedure, rule or profile cites exists: scripts/adr.sh
  # check verifies it in step 4d, in template mode and after start alike.

  # 5i. The pristine check.sh fixture the self-tests run against is this file.
  # After start wires the stack, the fixture keeps the template version.
  cmp -s scripts/check.sh tests/template/fixtures/check.sh \
    || terr "tests/template/fixtures/check.sh is not identical to scripts/check.sh (cp scripts/check.sh tests/template/fixtures/check.sh)"

  # 5j. The blueprint tree and the required list agree in both directions
  # (BLUEPRINT drift): every required file is in the section 2 tree by full
  # path, and every file the tree lists exists.
  while IFS= read -r msg; do
    if [[ -n "$msg" ]]; then terr "$msg"; fi
  done < <(blueprint_parity docs/BLUEPRINT.md "${required[@]}")

  # 5j2. Reverse direction: every tracked file under a core folder is listed
  # in section 2 (ADRs and scripts added without a tree line went unnoticed).
  tracked_core=()
  while IFS= read -r f; do tracked_core+=("$f"); done < <(git ls-files -- scripts tests/template docs/procedures docs/rules docs/decisions docs/profiles .claude .codex .agents .github)
  while IFS= read -r msg; do
    if [[ -n "$msg" ]]; then terr "$msg"; fi
  done < <(blueprint_core_unlisted docs/BLUEPRINT.md "${tracked_core[@]+"${tracked_core[@]}"}")

  # 5k. Template Python carries its own ruff contract. Projects that run
  # "ruff check ." or "ruff format --check ." with stricter rules must not
  # fail on synced template files, so every tracked .py lies under a folder
  # below the root with its own ruff.toml (ruff uses the closest config; a
  # root config is never synced), and the pinned ruff passes check and
  # format --check there. format --check guards the folders' format exclusion.
  # The same two runs repeat from a scratch root whose config selects every
  # rule, so the folder config must win over a strict project config.
  # Runner: ruff on PATH at exactly RUFF_PIN, else uvx, else pipx (network on
  # first use; pinned by exact version since the template has no lockfile).
  # Test hook: TEMPLATE_RUFF names the ruff command (the self-tests' fake).
  RUFF_PIN="0.16.10"
  ruff_dirs=()
  while IFS= read -r f; do ruff_dirs+=("${f%/ruff.toml}"); done < <(git ls-files -- '*/ruff.toml')
  while IFS= read -r p; do
    covered=0
    for d in "${ruff_dirs[@]+"${ruff_dirs[@]}"}"; do
      if [[ "$p" == "$d/"* ]]; then covered=1; break; fi
    done
    (( covered )) || terr "$p is template Python outside a folder with its own ruff.toml; projects would lint it with their own rules (move it under such a folder)"
  done < <(git ls-files -- '*.py')
  if (( ${#ruff_dirs[@]} > 0 )); then
    ruff_cmd=(); ruff_via=""
    if [[ -n "${TEMPLATE_RUFF:-}" ]]; then
      ruff_cmd=("$TEMPLATE_RUFF"); ruff_via="TEMPLATE_RUFF ($TEMPLATE_RUFF)"
    elif command -v ruff >/dev/null 2>&1 && [[ "$(ruff --version 2>/dev/null || true)" == "ruff $RUFF_PIN" ]]; then
      ruff_cmd=(ruff); ruff_via="ruff on PATH"
    elif command -v uvx >/dev/null 2>&1; then
      ruff_cmd=(uvx "ruff@$RUFF_PIN"); ruff_via="uvx"
    elif command -v pipx >/dev/null 2>&1; then
      ruff_cmd=(pipx run "ruff==$RUFF_PIN"); ruff_via="pipx"
    fi
    if (( ${#ruff_cmd[@]} == 0 )); then
      terr "ruff $RUFF_PIN is needed for the template's Python (${ruff_dirs[*]}): install exactly that version, or uv (uvx) or pipx"
    elif ! ruff_ver="$("${ruff_cmd[@]}" --version 2>&1)"; then
      terr "could not run ruff $RUFF_PIN through $ruff_via: $ruff_ver"
    else
      echo "template ruff: $ruff_via, $ruff_ver"
      "${ruff_cmd[@]}" check --no-cache --quiet "${ruff_dirs[@]}" \
        || terr "ruff check failed on the template's Python (${ruff_dirs[*]})"
      "${ruff_cmd[@]}" format --no-cache --check --quiet "${ruff_dirs[@]}" \
        || terr "ruff format --check failed on the template's Python; keep the [format] exclude in each folder ruff.toml"
      scratch="$(mktemp -d "${TMPDIR:-/tmp}/template-ruff.XXXXXX")"
      printf '[tool.ruff]\nline-length = 40\n\n[tool.ruff.lint]\nselect = ["ALL"]\n' > "$scratch/pyproject.toml"
      while IFS= read -r f; do
        mkdir -p "$scratch/$(dirname "$f")" && cp "$f" "$scratch/$f"
      done < <(git ls-files -- '*/ruff.toml' '*.py')
      if ! (cd "$scratch" && "${ruff_cmd[@]}" check --no-cache --quiet "${ruff_dirs[@]}" \
            && "${ruff_cmd[@]}" format --no-cache --check --quiet "${ruff_dirs[@]}"); then
        terr "a strict project-root ruff config overrides a folder ruff.toml; projects would lint template Python with their own rules"
      fi
      case "$scratch" in */template-ruff.*) rm -rf -- "$scratch" ;; esac
    fi
  fi

  # 5l. No script pipes into head. Under pipefail the writer dies with
  # SIGPIPE (exit 141) once its output outlives head, which turned a long dash
  # list into a crash; use sed -n '1,Np', which reads all its input.
  heads="$(git grep -nE '\|[[:space:]]*head([[:space:]]|$)' -- 'scripts/*.sh' | grep -vE '^[^:]+:[0-9]+:[[:space:]]*#' || true)"
  if [[ -n "$heads" ]]; then
    printf '%s\n' "$heads"
    terr "a script pipes into head (exit 141 under pipefail on long output); use sed -n '1,Np'"
  fi
  # Same mechanism: grep -q, --quiet, --silent, -m or --max-count stops
  # reading at the first match, so a pipe into it can end the writer with
  # SIGPIPE (the blueprint parity check failed in CI that way). Refused: a pipe
  # into grep with any of those options, bundled or not (| grep -q, | grep -Fxq,
  # | grep -E --quiet, | grep -m 1, | grep --max-count=1). Allowed: grep -q on
  # a file or a here-string (<<<), "|| grep -q", | grep -c, and comment lines.
  # Use a case match on the newline-framed string (blueprint_parity above).
  # Limits: a grep option given after a pattern argument, or a pipe continued
  # on the next line, is not seen.
  qgreps="$(git grep -nE '(^|[^|])\|[[:space:]]*grep([[:space:]]+-[^[:space:]|]*)*[[:space:]]+(-[A-Za-z]*[qm]|--quiet|--silent|--max-count)' -- 'scripts/*.sh' | grep -vE '^[^:]+:[0-9]+:[[:space:]]*#' || true)"
  if [[ -n "$qgreps" ]]; then
    printf '%s\n' "$qgreps"
    terr "a script pipes into an early-exit grep (-q, --quiet, --silent, -m, --max-count; exit 141 under pipefail on long output); match the captured string with case instead"
  fi

  # 5m. The template's skills are exactly the core list scripts/lessons.sh
  # counts apart from project skills (kernel rule 10, ADR 0012), so a core
  # skill added without its CORE_SKILLS entry cannot ship as a project skill.
  core_want="$(./scripts/lessons.sh core-skills | sort)"
  core_have="$(find .claude/skills -mindepth 1 -maxdepth 1 -type d -exec basename {} \; | sort)"
  if [[ "$core_want" != "$core_have" ]]; then
    terr "the template's .claude/skills ($(echo $core_have)) differ from CORE_SKILLS in scripts/lessons.sh ($(echo $core_want))"
  fi

  # 5n. The procedures stay readable in one sitting and keep every frozen
  # rule anchor (scripts/doc-budget.sh; the cut of 2026-11-18).
  ./scripts/doc-budget.sh check || terr "scripts/doc-budget.sh check failed (the lines above name the procedure, anchor or path)"

  if (( tfail || gfail )); then
    fail "template self-test found the problems listed above"
  fi
  echo "template self-test: OK (${#required[@]} required files, script syntax, frontmatter, placeholders, check.sh fixture, blueprint parity, template Python ruff contract, no pipe into head, core skills list, procedure budget; always section: style and characters, memory caps, task graph, task state, ADR format and refs, test budget, doc questions, selftest, preference registers, private terms)"
  timing_line
  exit 0
fi

# Project mode: the always section decides before the stack block runs.
if (( gfail )); then
  fail "the always checks found the problems listed above"
fi

# Stack gauntlet. The project's own steps live in scripts/stack-check.sh,
# which the project owns and template-sync never touches, so this file stays
# the template's and syncs without conflicts. The start procedure
# (docs/procedures/start.md, step 3) writes stack-check.sh from the stack
# reference table in docs/BLUEPRINT.md section 4, one role per step below;
# every role is filled or its gap is logged in START_REPORT.md with a reason.
# It receives --full-mutation (the full mutation run instead of changed files
# only) and --quick (skip the build and the mutation run) and must honour
# both. It runs under bash, so it needs no executable bit: a bit set on a
# Windows checkout never reaches git, and CI would then refuse the file.
#
#   - Format check
#   - Typecheck
#   - Lint + boundary rules
#   - Tests (with each adopted profile's gates and each installed tool's tests)
#   - Secret scan (gitleaks)
#   - Production build (when the project has one)
#   - Mutation testing
#   - CHANGELOG freshness: regenerate with git-cliff to a temp path and diff;
#     fail on drift

if [[ ! -f .claude/skills/verify/SKILL.md ]] || grep -q '{{' .claude/skills/verify/SKILL.md; then
  fail "software profile SW-15: .claude/skills/verify/SKILL.md is missing or still holds a {{ wiring placeholder; fill and install it per docs/procedures/start.md step 4 (a project synced from an older template: docs/procedures/upstream.md, Verify skill upgrade)"
fi
if [[ ! -f scripts/stack-check.sh ]]; then
  fail ".start-done exists but scripts/stack-check.sh is missing. Write the stack steps there (docs/procedures/start.md step 3), or remove .start-done."
fi
stack_args=()
if (( FULL_MUTATION )); then stack_args+=(--full-mutation); fi
if (( QUICK )); then stack_args+=(--quick); fi
stack_start=$SECONDS
bash ./scripts/stack-check.sh ${stack_args[@]+"${stack_args[@]}"} || fail "scripts/stack-check.sh failed"
echo "check: OK (always section and scripts/stack-check.sh)"
timing_line "$((SECONDS - stack_start))"
