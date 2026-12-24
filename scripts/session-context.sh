#!/usr/bin/env bash
# session-context.sh - SessionStart hook target: mechanizes kernel rule 7
# for Claude Code (.claude/settings.json) and Codex (.codex/hooks.json).
# Fires at startup, resume, clear, and after compaction (SessionStart source
# "compact"), so the rule-7 re-read happens by mechanism, not memory. stdout
# is injected into the session context: keep it small and stable. Other
# harnesses rely on the prose rule.
set -euo pipefail

cd "$(dirname "${BASH_SOURCE[0]}")/.."

if [[ -f .start-done ]]; then
  echo "[session-context] Project mode (start has run)."
else
  echo "[session-context] TEMPLATE MODE: start has not run. Placeholders {{...}} are filled only by docs/procedures/start.md."
fi

echo "[session-context] Kernel rule 7: read AGENTS.md, .work/TASK.md, and BACKLOG.md before acting; scan docs/lessons/INDEX.md before non-trivial work."

# First-run setup: doctor's required checks only (git, bash, Python 3 through
# find-python.sh). No network command runs here. One line names the first
# problem; nothing prints when all work. Guarded: this hook must exit 0.
setup_block() {
  local out="" rc=0 first=""
  [[ -f scripts/doctor.sh ]] || return 0
  out="$(bash scripts/doctor.sh --required --quiet 2>/dev/null)" || rc=$?
  if (( rc != 0 )); then
    first="${out%%$'\n'*}"
    first="${first%% - install:*}"
    echo "[session-context] Setup: ${first:-a required tool is missing}; run bash scripts/doctor.sh"
  fi
  return 0
}
setup_block || true

# Git Bash skips its path conversion while MSYS_NO_PATHCONV is defined at all,
# empty value included, so a session that inherits it runs every script with
# unconverted paths (lesson L019). A hook only sees exported variables.
if [[ -n "${MSYS_NO_PATHCONV+x}" ]]; then
  echo "[session-context] WARNING: MSYS_NO_PATHCONV is exported, so Git Bash path conversion is off for every script this session runs; unset it and set it only on the single command that needs it (lesson L019)."
fi

# Git state: commit bodies carry the why (kernel rule 6), so the last commits
# and the working-tree status are the cheapest memory to load. Capped so a
# large untracked tree cannot flood the context. Outside a git repository
# this block prints nothing.
if git rev-parse --is-inside-work-tree >/dev/null 2>&1; then
  branch="$(git rev-parse --abbrev-ref HEAD 2>/dev/null || echo '?')"
  echo "[session-context] Branch: $branch"
  status="$(git status --short 2>/dev/null || true)"
  if [[ -z "$status" ]]; then
    echo "[session-context] Working tree: clean"
  else
    total="$(printf '%s\n' "$status" | wc -l | tr -d ' ')"
    echo "[session-context] Working tree ($total changed or untracked):"
    printf '%s\n' "$status" | sed -n '1,20p'
    if (( total > 20 )); then echo "  ... $((total - 20)) more (git status --short)"; fi
  fi
  log="$(git log --oneline -10 2>/dev/null || true)"
  if [[ -n "$log" ]]; then
    echo "[session-context] Last commits (git log for bodies):"
    printf '%s\n' "$log"
  fi
fi

# Work on a branch with no task record leaves the next session without the goal
# and the criteria. Local refs only: this hook must not wait on the network.
unfilled_task_block() {
  local base="" branch ref n
  [[ -f .work/TASK.md ]] && grep -q '{{title}}' .work/TASK.md || return 0
  branch="$(git symbolic-ref -q --short HEAD 2>/dev/null)" || return 0
  for ref in "$(git symbolic-ref -q refs/remotes/origin/HEAD 2>/dev/null || true)" refs/remotes/origin/main refs/heads/main; do
    if [[ -n "$ref" ]] && git rev-parse -q --verify "$ref^{commit}" >/dev/null 2>&1; then base="$ref"; break; fi
  done
  [[ -n "$base" ]] || return 0
  ref="${base#refs/heads/}"
  [[ "$branch" != "${ref#refs/remotes/origin/}" ]] || return 0
  n="$(git rev-list --count "$base..HEAD" 2>/dev/null)" || return 0
  if [[ "$n" =~ ^[0-9]+$ ]] && (( n > 0 )); then
    echo "[session-context] WARNING: .work/TASK.md is still the unfilled template, but branch $branch has $n commit(s) of its own; fill in the task record (kernel rule 4) before going on."
  fi
  return 0
}
unfilled_task_block || true

# task_digest SIZE: the parts of a large task record a session needs to go on:
# the header, Goal, [open] assumptions, unticked criteria, plan rows not done,
# the verdict's first line and the last 10 progress lines. A wrapped list item
# counts as one line. Lines are cut at 400 bytes and the whole at 12000, with
# the verdict, progress and criteria served before the assumptions and plan.
# POSIX awk only (mawk and BSD awk too); bytes are counted under LC_ALL=C.
task_digest() {
  LC_ALL=C awk -v size="$1" '
    # The cut drops the last multibyte character, which it may have split.
    function clip(s, max) {
      if (length(s) <= max) return s
      s = substr(s, 1, max - 4)
      sub(/[\300-\377][\200-\277]*$/, "", s)
      return s " ..."
    }
    function wanted(s) {
      if (sec == "A") return s ~ /^[-*] \[open\]/
      if (sec == "C") return s ~ /^[ \t]*[-*] \[ \]/
      if (sec == "V") return n["V"] == 0
      return sec != ""
    }
    function add(s) { n[sec]++; item[sec, n[sec]] = s }
    function plan_row(s,   row, c, k, st) {
      row = s
      gsub(/\\[|]/, "\001", row)
      k = split(row, c, "|")
      st = tolower(c[k - 1]); gsub(/[ \t]/, "", st)
      if (st == "done" || st ~ /^:?-+:?$/) return
      # A cut row keeps its status cell: blocked must not read as todo.
      if (length(s) > 400) s = clip(s, 394 - length(st)) " | " st " |"
      add(s)
    }
    # fit: how many lines of section k, from line a on, stay within cap bytes
    # and within what is left of the total.
    function fit(k, a, cap,   i, u, len) {
      from[k] = a; upto[k] = a - 1
      if (n[k] < a) return
      u = (k in head) ? length(head[k]) + 1 : 0
      for (i = a; i <= n[k]; i++) {
        len = length(clip(item[k, i], 400)) + 1
        if (u + len > cap || used + u + len > 11000) break
        u += len; upto[k] = i
      }
      if (upto[k] >= a) used += u
    }
    BEGIN { sec = "H" }
    { gsub(/\r/, "") }
    /^## / {
      comment = 0; open = 0; sec = ""
      if ($0 ~ /^## Goal/) sec = "G"
      else if ($0 ~ /^## Assumptions/) sec = "A"
      else if ($0 ~ /^## Acceptance criteria/) sec = "C"
      else if ($0 ~ /^## Plan[ \t]*$/) sec = "P"
      else if ($0 ~ /^## Review verdict/) sec = "V"
      else if ($0 ~ /^## Progress/) sec = "L"
      if (sec != "" && !(sec in head)) head[sec] = clip($0, 400)
      next
    }
    comment { if (index($0, "-->")) comment = 0; next }
    /^[ \t]*<!--/ { if (!index($0, "-->")) comment = 1; next }
    /^[ \t]*$/ { open = 0; next }
    sec == "P" { if ($0 ~ /^[|]/) plan_row($0); next }
    /^[ \t]/ && !/^[ \t]+[-*] / {
      # A wrapped line belongs to the item above it, printed or not.
      if (open && length(item[sec, n[sec]]) <= 400) {
        s = $0; sub(/^[ \t]+/, "", s)
        item[sec, n[sec]] = item[sec, n[sec]] " " s
      }
      if (open || sec == "A" || sec == "C") next
    }
    { open = 0; if (wanted($0)) { add($0); open = 1 } }
    END {
      fit("H", 1, 1500)
      fit("V", 1, 900)
      fit("L", n["L"] > 10 ? n["L"] - 9 : 1, 5000)
      fit("G", 1, 2000)
      fit("C", 1, 11000)
      fit("A", 1, 11000)
      fit("P", 1, 11000)
      m = split("H G A C P V L", order, " ")
      for (j = 1; j <= m; j++) {
        k = order[j]
        if (n[k] < 1) continue
        if (k in head) print clip(head[k], 400)
        for (i = from[k]; i <= upto[k]; i++) print clip(item[k, i], 400)
        if (upto[k] < n[k]) print "... " (n[k] - upto[k]) " more in this section"
      }
      print "[session-context] .work/TASK.md: " (size - used) " of " size " bytes left out; read the file for the rest."
    }
  ' .work/TASK.md 2>/dev/null
}

if [[ -f .work/TASK.md ]] && ! grep -q '{{title}}' .work/TASK.md; then
  echo "[session-context] In-progress task state (.work/TASK.md):"
  task_size="$(wc -c < .work/TASK.md 2>/dev/null | tr -d ' ' || true)"
  if [[ "$task_size" =~ ^[0-9]+$ ]] && (( task_size > 12000 )); then
    task_digest "$task_size" || echo "[session-context] .work/TASK.md: $task_size bytes, not printed; read the file."
  else
    cat .work/TASK.md || true
  fi
  # Unattended run: one line naming the owner's pre-approved scope and the report path.
  un="$(grep -m1 -E '^Unattended:[[:space:]]*yes' .work/TASK.md 2>/dev/null || true)"
  un="${un%$'\r'}"
  un="${un#Unattended:}"
  un="${un# }"
  if [[ -n "$un" ]]; then
    echo "[session-context] UNATTENDED RUN: ${un} (kernel rule 15 unchanged; stall rule: docs/procedures/longjob.md)"
  fi
fi

# Prints each register's rules (ID and Rule) grouped by area, so a session
# starts knowing them. POSIX awk only (mawk and BSD awk too): CR stripped, an
# escaped pipe kept as a pipe, fenced blocks and baselines tables skipped.
# Bytes are counted under LC_ALL=C and the printed lines stay within 4000
# bytes; past that one line names the files that hold the rest.
preference_rules() {
  LC_ALL=C awk -v cap=4000 '
    function flush() {
      if (cur != "") { print line; used += length(line) + 1 }
      cur = ""; line = ""
    }
    function note(p) { if (!(p in listed)) { listed[p] = 1; rest = rest (rest == "" ? "" : ", ") p } }
    FNR == 1 {
      f = FILENAME; sub(/^.*\//, "", f); sub(/\.md$/, "", f)
      fence = 0; t = 0; skip = 0
    }
    { gsub(/\r/, "") }
    /^[ \t]*(```|~~~)/ { fence = !fence; t = 0; next }
    fence { next }
    !/^[ \t]*\|/ { t = 0; next }
    {
      row = $0
      gsub(/\\[|]/, "\001", row)
      n = split(row, c, "|")
      for (i = 1; i <= n; i++) { gsub(/\001/, "|", c[i]); gsub(/^[ \t]+|[ \t]+$/, "", c[i]) }
    }
    c[2] == "ID" && c[3] == "Rule" { t = 1; skip = 1; next }
    c[2] == "Kind" { t = 0; next }
    t && f != "README" {
      if (skip) { skip = 0; next }
      if (c[2] == "" || c[3] == "" || c[2] ~ /^:?-+:?$/) next
      path = "docs/preferences/" f ".md"
      if (over) { note(path); next }
      if (f != cur) { flush(); cur = f; line = "[session-context] Preferences (" f "):"; first = 1 }
      add = " " c[2] " " c[3]
      if (used + length(line) + length(add) + 1 > cap) {
        over = 1
        if (first) { cur = ""; line = "" } else flush()
        note(path); next
      }
      line = line add; first = 0
    }
    END {
      if (!over) flush()
      if (rest != "") print "[session-context] Preferences: more rules in " rest "; not printed here, read them there."
    }
  ' docs/preferences/*.md 2>/dev/null || true
}

# Owner preferences (docs/procedures/preferences.md): one line with the
# register areas, the rule count and how many rules are still Review, counted
# with bash and awk so it works without Python. Prints nothing without
# registers. Also warns while the feedback hook script exists but neither
# .claude/settings.json nor .codex/hooks.json wires it. Every command is guarded: this hook
# must exit 0 whatever the registers hold.
preferences_block() {
  local f area areas="" counts rules=0 review=0
  for f in docs/preferences/*.md; do
    [[ -f "$f" ]] || continue
    area="$(basename "$f" .md)"
    [[ "$area" == "README" ]] && continue
    areas="${areas:+$areas, }$area"
  done
  if [[ -n "$areas" ]]; then
    counts="$(LC_ALL=C awk '
      FNR == 1 { fence = 0; t = 0 }
      /^[ \t]*```/ { fence = !fence; t = 0; next }
      fence { next }
      /^[ \t]*\|[ \t]*ID[ \t]*\|[ \t]*Rule[ \t]*\|/ { t = 1; skip = 1; next }
      t && /^[ \t]*\|/ {
        if (skip) { skip = 0; next }
        row = $0; gsub(/\\[|]/, "\001", row)
        n = split(row, c, "|")
        chk = c[5]; gsub(/\r/, "", chk); gsub(/^[ \t]+/, "", chk)
        rules++
        if (chk ~ /^Review/) review++
        next
      }
      { t = 0 }
      END { print rules + 0, review + 0 }
    ' docs/preferences/*.md 2>/dev/null || true)"
    if [[ "$counts" =~ ^([0-9]+)\ ([0-9]+)$ ]]; then
      rules="${BASH_REMATCH[1]}"; review="${BASH_REMATCH[2]}"
    fi
    echo "[session-context] Preferences: $areas ($rules rules, $review Review)"
    preference_rules
  fi
  if [[ -f scripts/feedback-log.sh ]]; then
    # One shared check (preferences.sh wired); without preferences.sh there is
    # nothing to compare against, so no warning.
    if [[ -f scripts/preferences.sh ]] && ! bash scripts/preferences.sh wired >/dev/null 2>&1; then
      echo "[session-context] WARNING: scripts/feedback-log.sh is not wired in .claude/settings.json or .codex/hooks.json; owner feedback is not logged. Merge a UserPromptSubmit hook entry running it with \"timeout\": 5 by hand (docs/procedures/upstream.md step 6, item 9)."
    fi
  fi
  return 0
}
preferences_block || true

# Papercuts: one line so the agent knows the command exists (no skill, no
# kernel text). Printed only while the script is present.
if [[ -f scripts/papercut.sh ]]; then
  echo "[session-context] Papercuts: a tool, doc or guard got in your way? File it at once: bash scripts/papercut.sh add (fields: bash scripts/papercut.sh help)."
fi

# Maintenance cadence (docs/procedures/maintain.md step 7): one line when
# docs/lessons/MAINTENANCE.log holds no "YYYY-MM-DD maintain: ..." entry dated
# within the last 35 days (or no log at all). Pure file read and shell
# arithmetic: no git, no subprocess beyond awk and date. LESSONS_TODAY
# overrides today's date, as in scripts/lessons.sh. Guarded: this hook must
# exit 0.
maintain_block() {
  local log="docs/lessons/MAINTENANCE.log" last="" now y m d
  now="${LESSONS_TODAY:-$(date -u +%F 2>/dev/null || true)}"
  [[ "$now" =~ ^[0-9]{4}-[0-9]{2}-[0-9]{2}$ ]] || return 0
  if [[ -f "$log" ]]; then
    last="$(LC_ALL=C awk '
      { sub(/$/, "") }
      /^[0-9][0-9][0-9][0-9]-[01][0-9]-[0-3][0-9] maintain:/ { d = substr($0, 1, 10); if (d > best) best = d }
      END { print best }' "$log" 2>/dev/null || true)"
  fi
  # Days since 1970-01-01 (civil-from-days, as scripts/lessons.sh day_number).
  daynum() {
    local yy=$((10#${1:0:4})) mm=$((10#${1:5:2})) dd=$((10#${1:8:2})) era yoe doy doe
    if (( mm <= 2 )); then yy=$((yy - 1)); fi
    era=$(( yy / 400 ))
    yoe=$(( yy - era * 400 ))
    doy=$(( (153 * (mm > 2 ? mm - 3 : mm + 9) + 2) / 5 + dd - 1 ))
    doe=$(( yoe * 365 + yoe / 4 - yoe / 100 + doy ))
    echo $(( era * 146097 + doe - 719468 ))
  }
  if [[ -z "$last" ]]; then
    echo "[session-context] Maintenance: no maintain pass recorded in docs/lessons/MAINTENANCE.log; run the maintain skill (docs/procedures/maintain.md)."
  elif (( $(daynum "$now") - $(daynum "$last") > 35 )); then
    echo "[session-context] Maintenance: last maintain pass $last, over 35 days ago; run the maintain skill (docs/procedures/maintain.md)."
  fi
  return 0
}
maintain_block || true

# Template update awareness. Project mode: tell the human when a newer
# template-v* tag exists than the last recorded sync. Template mode: tell the
# maintainer when synced-set commits have landed since the newest tag.
# Opt out with TEMPLATE_UPDATE_CHECK=0. Every command is guarded: this hook
# must print its other lines and exit 0 whatever happens here.
template_update_block() {
  local line rest url ref last tag cache dir tmp lowest newest n
  if [[ -f .start-done ]]; then
    line="$(grep -m1 -E '^- Template:' AGENTS.md 2>/dev/null | tr -d '\r' || true)"
    [[ -n "$line" ]] || return 0
    rest="${line#- Template:}"
    set -- $rest
    [[ $# -eq 2 ]] || return 0
    url="$1"; ref="$2"
    last="$(grep -E '^template-sync: ' docs/lessons/MAINTENANCE.log 2>/dev/null | tail -n 1 || true)"
    [[ -n "$last" ]] || return 0
    last="$(printf '%s\n' "$last" | awk '{print $2}' || true)"
    [[ -n "$last" ]] || return 0

    dir=".work/template-sync"
    cache="$dir/latest-tag"
    if [[ ! -f "$cache" ]] || [[ -n "$(find "$cache" -mmin +1440 2>/dev/null || true)" ]]; then
      mkdir -p "$dir" 2>/dev/null || true
      tmp="$dir/latest-tag.tmp.$$"
      # A SessionStart hook must not wait on the network, so the refresh runs
      # detached and lands in the cache for the next session. Tests set
      # TEMPLATE_UPDATE_SYNC=1 to run it in the foreground and avoid races.
      if [[ "${TEMPLATE_UPDATE_SYNC:-0}" == "1" ]]; then
        { bash scripts/template-sync.sh --latest-tag >"$tmp" 2>/dev/null && [[ -s "$tmp" ]] && mv -f "$tmp" "$cache"; } || rm -f "$tmp" 2>/dev/null || true
      else
        nohup bash -c 'bash scripts/template-sync.sh --latest-tag >"$1" 2>/dev/null && [ -s "$1" ] && mv -f "$1" "$2" || rm -f "$1"' _ "$tmp" "$cache" >/dev/null 2>&1 &
      fi
    fi

    tag="$(head -n 1 "$cache" 2>/dev/null | tr -d '\r' || true)"
    [[ -n "$tag" ]] || return 0
    [[ "$last" != "$tag" ]] || return 0
    if [[ "$last" != template-v* ]]; then
      echo "[session-context] Template update available: $tag (synced $last). Run /template-update."
      return 0
    fi
    lowest="$(printf '%s\n%s\n' "$last" "$tag" | sort -V | sed -n 1p || true)"
    if [[ "$lowest" == "$last" ]]; then
      echo "[session-context] Template update available: $tag (synced $last). Run /template-update."
    fi
  else
    newest="$(git tag -l 'template-v*' 2>/dev/null | sort -V | tail -n 1 || true)"
    [[ -n "$newest" ]] || return 0
    # One definition of "synced-set commit": template-sync.sh --synced-commits
    # (core, catalog, lessons header and AGENTS.md kernel or rules index). The
    # count and the kernel sentence come from its lines; a failure prints
    # nothing because session start must never fail.
    local lines NL
    NL="
"
    if lines="$(bash scripts/template-sync.sh --synced-commits "$newest..HEAD" 2>/dev/null)"; then :; else lines=""; fi
    n=0
    if [[ -n "$lines" ]]; then
      n="$(printf '%s\n' "$lines" | grep -c . || true)"
      [[ "$n" =~ ^[0-9]+$ ]] || n=0
    fi
    local differs=0
    # A bash match, not a pipe into grep -q: an early-exit reader under pipefail.
    case "$NL$lines$NL" in *" agents$NL"*) differs=1 ;; esac
    if (( n > 0 )); then
      rest="[session-context] Template release pending: $n synced-set commits since $newest. Cut one with scripts/template-release.sh."
      if (( differs == 1 )); then rest="$rest The kernel or rules index changed."; fi
      echo "$rest"
    fi
  fi
  return 0
}
if [[ "${TEMPLATE_UPDATE_CHECK:-1}" != "0" ]]; then
  template_update_block || true
fi
