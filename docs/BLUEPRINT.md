# BUILD PROMPT v2 - Self-Improving Agentic Template Repository

**Your first action, before anything else:** initialize a new git repository and save this entire file, verbatim, to `docs/BLUEPRINT.md`. Build from the saved copy, not from conversation memory - context gets compacted; the file does not. After any compaction or new session during this build, re-read `docs/BLUEPRINT.md` before continuing.

Style rule that applies to every file you create, including this one once saved: plain hyphens only. No em dashes, no en dashes, anywhere - code, docs, commits, comments.

---

## 0. What you are building

A greenfield **template repository**. It is cloned to start new coding projects. It contains no application code. It gives any coding agent that opens it: a governing instruction file, an enforcement gauntlet, a memory system that learns from external signal and forgets on schedule, a task-state protocol that survives context compaction, a delegation model, and a one-shot `/start` ritual that interviews the human and adapts the template to the specific project.

Owner constraints:

- **Fully AI-operated.** No human writes code. Humans give tasks, answer the start interview, approve specs (waivable), approve prose lessons, and authorize irreversible or outward-facing actions.
- **Subscription billing.** Optimize context-window occupancy and compaction survival, not per-token cost.
- **Cross-harness.** Must work under Claude Code, Codex CLI, Cursor, Gemini CLI, and others. `AGENTS.md` is the single source of truth. Anything harness-specific is an optional accelerator that degrades gracefully.
- **Language-agnostic at rest.** The start procedure wires a concrete stack per project.
- **Greenfield projects only** (for now).

If a capability referenced here does not exist in your harness, implement the portable form and record the gap in `BUILD_NOTES.md`.

---

## 1. Design principles (do not violate these while building)

1. **Mechanize first.** A rule that can be a lint rule, type, test, hook, or script must be one. Prose is the last resort: resident text costs context every turn and gets ignored under pressure; checks cost nothing and cannot be ignored.
2. **External signal only.** In a full-AI loop, the agent grading its own work is the least reliable data in the system. Ground truth is tests, CI, and human reports. Memory records only what external signal confirms.
3. **Progressive disclosure.** Resident text is minimal and stable. Everything else loads on trigger (one-line index, open on match) or on query (grep git log, ADRs, CHANGELOG). Detailed reference rules live in `docs/rules/` and are indexed, not resident.
4. **Detection over prevention for kernel drift.** No harness can hard-block an agent from editing a file. The kernel section is hash-checked; drift fails the build loudly. Legitimate edits are a deliberate two-step (edit plus hash update) visible in the diff.
5. **Portable core, accelerator shell.** Procedures are plain markdown in `docs/procedures/` that any agent can follow. `.claude/` contents are thin wrappers. Enforcement lives at git and CI level; harness hooks are optional speed-ups.
6. **Forgetting is a feature.** Every memory artifact has a retire condition and a usage counter. Hard caps force pruning.
7. **Server-side enforcement is the only real enforcement.** Local hooks are bypassable by the agent they constrain. CI on the exact pushed SHA, plus branch protection where the chosen workflow uses it, is the outer wall.
8. **Generated artifacts are never hand-edited.** Change the source or the generator and rebuild. This applies to CHANGELOG.md, lockfiles, and any build product.

---

## 2. Repository tree - build exactly this

```
AGENTS.md                     # source of truth: kernel + standards + rules index + project decisions
CLAUDE.md                     # exactly one line: @AGENTS.md
README.md                     # for humans: start, adopt, sync, what the template enforces
CONTRIBUTING.md               # rules for changing the template itself
SECURITY.md                   # vulnerability reporting
REVIEW.md                     # what blocks a merge and what review tools skip
LICENSE                       # MIT
BACKLOG.md                    # remaining work, priority, reason (template: empty scaffold)
BUILD_NOTES.md                # gaps/uncertainties hit while building (create only if needed)
manifest.md                   # declarative environment expectations
cliff.toml                    # git-cliff config: Conventional Commits -> CHANGELOG.md
.kernel.hash                  # sha256 of the kernel block in AGENTS.md
.gitignore
.editorconfig                 # deterministic whitespace/line endings
.gitattributes                # deterministic line endings across platforms
.github/
  workflows/
    ci.yml                    # runs scripts/check.sh; optional deploy job gated on same SHA
  ISSUE_TEMPLATE/
    bug_report.yml
  pull_request_template.md
docs/
  BLUEPRINT.md                # this file, saved verbatim
  DEFECT_MEMORY.md            # confirmed defects: what happened, why, the check that prevents it
  assets/                     # the template README's illustrations (hero.svg, checks.svg, learning.svg); start may drop them
  preferences/
    README.md                 # register format, check grammar, ladder, baselines; other files here are project-owned
  ARCHITECTURE.md             # {{FILLED_BY_START}}: modules, boundaries, data flow
  operations.md               # {{FILLED_BY_START if deploy target}}: deploy, rollback, monitoring
  decisions/
    0001-template-architecture.md
    0002-complexity-budgets-and-workflow-delegation.md
    0003-self-improving-template.md
    0004-profile-agent-sets.md
    0005-department-agent-roster.md
    0006-claude-code-hooks-enforce-the-destructive-action-rule-and-th.md
    0007-product-render-capability.md
    0008-template-releases-reach-projects-through-tags-a-notice-and-a.md
    0009-local-dreaming.md
    0010-template-python-is-linted-with-a-pinned-ruff-under-folder-co.md
    0011-personal-taste-profile.md
    0012-template-core-skills-are-counted-apart-from-project-skills.md
    0013-project-taste.md
    0014-codex-hooks.md
    0015-shell-stdin-hook-in-core-and-project-hook-folders.md
    0016-the-software-profile-ships-a-verify-skill-that-runs-the-real.md
    0017-verdicts-bind-to-the-reviewed-tree-lessons-carry-triggers.md
    0018-gate-changes-need-a-human-label.md
    0019-reuse-the-template-self-test-result-when-its-declared-inputs.md
    0020-template-kernel-adoption.md
    0021-the-writing-skill-improves-through-the-dream.md
  procedures/
    start.md                  # the /start interview + adaptation ritual (one-shot)
    ship.md                   # done-gate: verify, version, changelog, push, monitor to terminal
    retro.md                  # end-of-task learning capture
    maintain.md               # pruning, caps, freshness
    bugfix.md                 # reproduce -> root cause -> failing test -> smallest fix
    audit.md                  # full-repo review with P0-P3 priorities
    longjob.md                # background work: checkpointed, resumable, polite
    discover.md               # capability discovery before start: tool inventory and build list
    bughunt.md                # proactive defect hunting from profile checklists and defect memory
    tests.md                  # test harness and layers wired from day one
    upstream.md               # lessons up to the template, template sync down, adoption
    adr.md                    # record a decision: scripts/adr.sh new, format, superseding
    doc-eval.md               # fresh agent answers tests/docs/questions.md by navigation; traps declined
    dream.md                  # consolidate memory against session transcripts; proposals approved by number
    preferences.md            # capture owner feedback, record register rows, repeats ladder, baselines, draft review
    ci-cost.md                # slow or expensive checks: measure, delete waste, stage, reuse, select, localise, cache, balance
  rules/                      # triggered reference rules; indexed one line each in AGENTS.md
    architecture.md
    security.md
    data-provenance.md
    scientific-integrity.md
    destructive-actions.md
    ci-baseline.md
    orchestration.md          # task graph, waves, disjoint owner files, worker rules
    models.md                 # model tiers (cheap/standard/strong/inherit), harness adapters, parity
  profiles/                   # project-type bundles selected at start
    README.md                 # index and the selection procedure
    ruff.toml                 # ruff contract for the profiles' Python: default rules, no format (synced)
    software/PROFILE.md       # always on
    software/skills/          # verify skill template, filled and installed by start (ADR 0016)
    scientific/PROFILE.md
    scientific/skills/        # shipped skill set, installed by start (ADR 0004)
    embedded-firmware/PROFILE.md
    embedded-firmware/skills/ # shipped skill set
    embedded-firmware/tools/  # shipped tools with tests/
    hardware-pcb/PROFILE.md
    hardware-pcb/LAYOUT_PROCESS.md   # the routability-first layout order and router verdicts
    hardware-pcb/CHECKS.md           # the issue-to-check ledger pattern
    hardware-pcb/agents/      # shipped agents: <n>.md plus Codex twin <n>.toml
    hardware-pcb/skills/      # shipped skill set
    hardware-pcb/tools/       # shipped tools with tests/
    data-analysis/PROFILE.md
    data-analysis/skills/     # shipped skill set
    data-analysis/tools/      # shipped tools with tests/
    product-render/PROFILE.md # rules and gates; procedure, skill and tools live in docs/library/
  library/                    # opt-in single-project items (ADR 0004)
    README.md                 # one-project-evidence rule, adoption, graduation, item table
    ruff.toml                 # ruff contract for the library's Python: default rules, no format
    agents/                   # agents with Codex twins
    skills/                   # skills a project may adopt into its 2 project skill slots
    procedures/               # procedures the library skills follow
    tools/                    # generic tools with tests/
    examples/                 # worked examples of library procedures (records only)
    toolchains/               # checked sets of external tools for an activity
    mcp/                      # upgraded MCP servers: upstream licence, base commit and changes
  roster/                     # opt-in department agents (ADR 0005; render roles ADR 0007)
    README.md                 # department chart, kind, tier, folder, adoption
    agents/                   # leads (read-only) and specialists, each with a Codex twin
  lessons/
    INDEX.md                  # one line per approved lesson + usage counters
    PENDING.md                # proposed lessons awaiting human approval
    QUARANTINE.md             # flaky tests parked here, each as an open task
    UPSTREAM.md               # process lessons to send back to the template
    MAINTENANCE.log           # dated maintain-pass entries and template-sync lines
scripts/
  check.sh                    # the single gauntlet: local == CI
  kernel-hash.sh              # --verify | --update (the only sanctioned way to touch .kernel.hash)
  ci-watch.sh                 # poll checks for the exact HEAD SHA until terminal; nonzero on failure
  new-task.sh                 # branch + .work/TASK.md scaffold from template
  bg.sh                       # start/status/tail/stop a background job with log, pidfile, exit marker
  session-context.sh          # SessionStart hook body: mode line, rule-7 reminder, in-progress task
  check.ps1                   # Windows wrapper: locates Git Bash, forwards to check.sh
  check.cmd                   # Windows one-command entry (execution-policy safe), CRLF
  lessons.sh                  # lessons caps, counters and expiry, enforced mechanically
  taskgraph.sh                # validates the .work/TASK.md task graph
  template-sync.sh            # pull template updates into a project, never touching Project decisions
  template-release.sh         # template only: propose the next template-v tag with grouped notes; --tag creates it
  fleet.sh                    # template only: one read-only status row per local project (fleet.local.list)
  fleet-status.sh             # per-project template ref, last sync date and releases behind (read-only, offline)
  fleet-sync.sh               # template only: a template-sync branch per fleet project in a sibling worktree; never commits or pushes
  doc-budget.sh               # procedure line budget, frozen rule anchors, paths AGENTS.md cites (check.sh step 5n)
  rating.sh                   # the numbers behind a template rating
  tree-id.sh                  # working-tree tree id for the verify line and the review verdict (ADR 0017)
  profiles.sh                 # the one parser of the AGENTS.md Profiles line (template-sync, lessons)
  feedback-log.sh             # UserPromptSubmit hook body: logs the owner's prompt and its situation to .work/feedback/log.jsonl
  papercut.sh                 # file and list papercuts: an agent's friction reports in .work/papercuts/log.jsonl, evidence for the dream (wrapper for dream/papercut.py)
  find-python.sh              # sourced helper: PY is the first of python3, python that runs as Python 3
  doctor.sh                   # first-run tool check: runs each required and recommended tool, prints install commands
  preferences.sh              # check: the preference registers in docs/preferences/ are well formed
  private-terms.sh            # check and history: no term from the gitignored .work/private-terms.txt in the repository, output masked
  dream.sh                    # dream digest, due, done, status, hygiene, scorecard, taste, fleet (wrapper for dream/dream.py, dream/taste.py, dream/fleet.py)
  dream/                      # template Python lives under a folder ruff.toml (check.sh step 5k)
    dream.py                  # stdlib: transcript signals read once per line, byte offsets, due by file stats and retro commit dates
    feedback.py               # stdlib: hook body, classifies the owner's prompt and appends it with its situation to the feedback log
    papercut.py               # stdlib: papercut add (validated fields, 200-entry cap) and list (groups, correct refusals apart)
    preferences.py            # stdlib: register and baseline checks behind scripts/preferences.sh
    taste.py                  # stdlib: project taste digest (this project's sessions), evidence pool, approved lines into docs/preferences rows
    fleet.py                  # stdlib: template-only fleet digest: projects' open UPSTREAM entries, newest dream reports, opt-in transcript signals; read-only
    ruff.toml                 # ruff contract: default rules, no format, so a project's ruff config never governs it
  quickgate.sh                # fast in-work subset of the gauntlet
  selftest.sh                 # runs tests/template/ (or the named test files) against the template scripts, SELFTEST_JOBS files at a time, results in file order
  selftest-reuse.sh           # content-keyed reuse of the template self-test result: key, check, record, verify-inputs
  test-budget.sh              # check | report: caps test-code growth against tests/BUDGET
  adr.sh                      # check (numbering, format, cited ADRs, records folder, origin numbers) | new <title>
  start-reset-lessons.sh      # start step 6: reset the lessons files to their format headers; --check
  worker-git-guard.sh         # worker PreToolUse hook body: refuses git commit and push
  destructive-guard.sh        # PreToolUse hook body, every session: refuses destructive rm and git forms
  stop-gate.sh                # Stop hook body: task-state checks; quickgate in the background once every criterion is ticked
  codex-hook.cmd              # Windows launcher for the Codex hooks: finds Git Bash, runs scripts/<name>.sh; CRLF
  refuse-shell-stdin.sh       # PreToolUse hook launcher: picks Python via find-python.sh, runs hooks/refuse_shell_stdin.py; fails open
  push-scan.sh                # PreToolUse hook: runs private-terms.sh check before any git push (exit 2 on failure)
  hooks-dispatch.sh           # EVENT: runs the project's own hooks in scripts/hooks.d/<EVENT>/; PreToolUse fails closed (ADR 0015)
  hooks/                      # template hook bodies in Python, under their own ruff.toml (ADR 0015)
    refuse_shell_stdin.py     # stdlib: refuses python from stdin and here-documents; --warn-long adds additionalContext over 4096 bytes
    ruff.toml                 # ruff contract: default rules, no format, so a project's ruff config never governs it
    tests/
      test_refuse_shell_stdin.py # unittest: patterns, refusals, malformed input, the optional KiCad rule, --warn-long
  hooks.d/                    # project-owned, not shipped: <EVENT>/ executable files for hooks-dispatch.sh
  tasklint.sh                 # check | ship: criteria evidence, assumption status, autopilot plan verdict
  doc-eval.sh                 # check | brief: the documentation question table
tests/
  BUDGET                      # test-code line ceiling, allowance and dated raises read by scripts/test-budget.sh
  style-exempt.list         # files the style scans skip (literal paths or vendored folders); the secret scan never reads it
  template/                   # fixtures and tests for the scripts above; called from check.sh
    selftest-weights.txt      # shard weights for selftest.sh --shard (proxy now; generated by selftest.sh --write-weights from measured times)
    selftest-inputs.list      # declared repository inputs of the self-tests; exists: entries are presence only
    lib.sh                    # shared assertion helpers, fixtures, t_parallel sections, t_check_exec
    test_kernel_hash.sh       # verify, update, drift, CRLF, missing markers, a failed update keeps the hash
    test_new_task.sh
    test_lessons.sh
    test_taskgraph.sh
    test_template_sync.sh
    test_quickgate.sh
    test_check_always.sh
    check_always_lib.sh       # shared fixtures of the test_check_always*.sh files (sourced, not run)
    test_check_always_fast.sh
    test_check_always_selftest.sh
    test_check_always_reuse.sh
    test_check_always_template.sh
    test_check_always_started.sh
    test_ci_gate_files.sh     # ci.yml gate-file list evaluated, gate-label has no skip path
    test_doc_budget.sh        # procedure caps, lost and moved anchors, cited paths, the anchors at their freeze commit
    test_fleet_sync.sh        # sync branches per project, kernel override phrase, nothing pushed, dry run
    test_blueprint_parity.sh  # full-path parity both ways, a tree larger than a pipe buffer
    test_profile_tools.sh     # runs the tests of every shipped tool and hook
    test_adr.sh
    test_start_reset_lessons.sh # template and synthetic headers, --check, CRLF, refusals write nothing
    test_ci_watch.sh          # expected workflows, --expect, watch loop against a fake gh
    test_worker_git_guard.sh  # commit and push refused from Bash and PowerShell payloads
    test_destructive_guard.sh # destructive forms refused, safe forms allowed, both shells
    test_stop_gate.sh         # Stop hook decisions against a fake background quickgate
    test_codex_hooks.sh       # .codex/hooks.json commands run as Codex runs them, Unix and Windows, launcher fail-closed cases
    test_shell_stdin_hook.sh  # scripts/hooks/tests, the settings.json wiring run as Claude runs it, long-command context, Store stub
    test_push_scan.sh         # push-scan hook forms, target repo, fast path, malformed payload, wiring
    test_style_scan.sh        # check.sh step 4a scans: untracked files, the exempt list, the grep fallback without PCRE
    test_hooks_dispatch.sh    # hooks.d order, skips, exit 2, PreToolUse fail-closed, settings.json wiring for four events
    test_tasklint.sh
    test_doc_eval.sh
    test_session_context.sh   # mode line, git priming, task state, template update notice
    test_template_release.sh  # versions, grouped notes, kernel suggestion, --tag guards
    test_fleet.sh             # status rows against fixture projects
    test_tree_id.sh           # tracked, untracked, ignored and deleted files; the real index untouched
    test_profiles.sh          # Profiles line forms adopted and refused; template-sync uses the parser
    test_dream.sh             # digest kinds, cap, offsets, due and offer, hygiene, scorecard
    test_dream_fleet.sh       # fleet digest over fixture projects: entries, reports, caps, missing and bad lines, opt-in transcripts, read-only
    test_selftest.sh          # quarantine list, n/a lines, summary counts, parallel slots, named files, INT and TERM stop, exec-bit wiring
    test_taste.sh             # owner filter, signal kinds, project scope, pool, stop rules, evidence rule, outcome, guards
    test_feedback.sh          # hook log schema, classifier, situation, bounds, main-checkout log
    test_papercut.sh          # add fields and refusals, limits, JSON escaping, cap, list groups, ignored path, linked worktree
    test_preferences.sh       # register cells, baselines, template-mode guard, unwired-hook warning
    test_doctor.sh            # tool checks against PATH shims, install lines per system, the Store stub, run from inside scripts/
    test_find_python.sh       # stub python3 skipped by running it, no variable left, scripts that source the helper
    test_taste_project.sh     # per-project taste: other projects excluded, home untouched, register rows, duplicates, template mode
    test_test_files.sh        # guarded lib.sh load in every test, exec bits, t_check_exec and its T_EXEC_CHECK hook, t_parallel
    test_test_budget.sh       # under, at and over the ceiling, dated raises, malformed and absent BUDGET, report order
    test_fleet_status.sh      # fleet rows against fixture projects: ref, last sync, releases behind, offline
    test_rating.sh            # rating numbers against a fixture repository
    test_selftest_reuse.sh    # reuse key, check, record, verify-inputs, unknown means run
    test_private_terms.sh     # masked output, staged and binary content, paths, refs, unpushed and full history, merges, tags, refusals
    fixtures/
      check.sh                # pristine template check.sh the tests run against
      fake-ruff.sh            # ruff stand-in so no self-test reaches the network
      codex/                  # payloads recorded from a live Codex session, machine values replaced
        PreToolUse.json
        SessionStart.json
        Stop.json
        UserPromptSubmit.json
  docs/
    questions.md              # question set and answer key for docs/procedures/doc-eval.md
    procedure-anchors.txt     # one verbatim phrase per procedure rule or step, frozen 2026-11-18 (doc-budget.sh)
.work/
  TASK.md                     # current-task state (template with placeholders); committed
  done/                       # archived task files; committed
    .gitkeep
  jobs/                       # background-job STATE files and logs; GITIGNORED
    .gitkeep
.claude/
  settings.json               # attribution off; hooks: SessionStart, UserPromptSubmit feedback log, PreToolUse guard and shell-stdin hook, Stop gate; hooks-dispatch.sh on each
  agents/
    reviewer.md               # fresh-context adversarial review; model inherit
    explore.md                # read-only codebase search; model haiku
    worker.md                 # mechanical execution; model sonnet; Bash|PowerShell hook blocks git commit/push
    monitor.md                # post-push CI watcher; model haiku; runs scripts/ci-watch.sh
    dreamer.md                # read-only dream: digest and memory files in, numbered proposals out; model sonnet
    taste-dreamer.md          # read-only taste pass: taste digest and registers in, numbered register lines out; model sonnet
  skills/
    start/SKILL.md            # thin wrapper -> docs/procedures/start.md
    ship/SKILL.md             # thin wrapper -> docs/procedures/ship.md
    retro/SKILL.md            # thin wrapper -> docs/procedures/retro.md
    maintain/SKILL.md         # thin wrapper -> docs/procedures/maintain.md
    adr/SKILL.md              # thin wrapper -> docs/procedures/adr.md
    template-update/SKILL.md  # thin wrapper -> docs/procedures/upstream.md step 6
    dream/SKILL.md            # thin wrapper -> docs/procedures/dream.md
.codex/
  hooks.json                  # Codex hooks: SessionStart, UserPromptSubmit, PreToolUse (Bash: guard, shell-stdin hook), Stop; trusted by the owner once in Codex
  agents/                     # Codex equivalents: monitor.toml, reviewer.toml, worker.toml, dreamer.toml, taste-dreamer.toml
.agents/
  skills/                     # Codex skills: start, ship, retro, maintain, adr, template-update, dream (same wrappers)
.archive/
  README.md                   # graveyard: moved-not-deleted, one-line reason each
  lessons/
    L010.md                   # archived lesson, reason in the README
  library-skills/
    adr/SKILL.md              # the library adr skill, graduated to a core skill (Amendment 3)
```

Placeholder convention: anything the start procedure must fill is written `{{LIKE_THIS}}`. Nothing may look finished when it is not.

---

## 3. File specifications

### 3.1 AGENTS.md

Five sections: Kernel, Standards, Response shape, Rules index and Project decisions. Total file <= 180 lines - hard budget, verified by check.sh. Copy the kernel byte-exact between the markers; do not paraphrase, reorder, or improve it:

```markdown
<!-- KERNEL:BEGIN -->
## Kernel - how this repo works and learns (edits require human approval + scripts/kernel-hash.sh --update in the same commit)

These rules govern process. Project truth lives in the Project decisions section and may be rewritten there.

1. Mechanize first. A lesson becomes prose only if no lint rule, type, test, or script can express it. Prefer checks over words.
2. Tests are ground truth. Never delete, skip, weaken, or loosen a failing test or gate to get green. A flaky test is a defect: quarantine it in docs/lessons/QUARANTINE.md and fix it as its own task.
3. Root cause, guard, repair. Reproduce first, on real data where it exists. A bug found after merge gets its failing regression test before the fix. Fix the cause at the owning layer, add the check that makes recurrence impossible, and repair existing damage. A workaround is acceptable only when the cause cannot safely be fixed now, and is recorded with its follow-up.
4. Spec before code, tests before implementation. Non-trivial tasks get .work/TASK.md filled in (goal, acceptance criteria, plan, progress). Criteria become executable tests where possible and are approved by the human unless the task is marked autopilot. Patch the smallest safe surface; no unrelated cleanup in the same change.
5. Done is layered. Implementation done: behavior at the correct layer, contracts explicit, tests cover it, nothing unrelated included. Verification done: acceptance tests green, ./scripts/check.sh green, rendered output inspected when presentation matters, reviewer verdict recorded in .work/TASK.md. Delivery done: CI and any deploy for the exact pushed SHA reached terminal success. A push is not done while any required check is queued or running; never report an in-progress state as success.
6. Git discipline. Follow the recorded workflow in Project decisions (default: branch + gated merge). Conventional Commits; a fix commit body states the exact issue, the fix, and the files and functions touched. Inspect git status before editing and before committing; untracked or unrelated changes are preserved, never staged, reverted, or overwritten. No --no-verify, no force-push, no destructive git commands unless explicitly requested with a verified target.
7. Session protocol. At session start and after any compaction: re-read AGENTS.md, .work/TASK.md, and BACKLOG.md before acting. At session end: run the retro procedure and leave the worktree state understandable.
8. Memory tiers. Resident: this file (<= 180 lines). Triggered: scan docs/lessons/INDEX.md and the rules index below before non-trivial work; open only matching entries and increment their usage counter. Queryable: docs/decisions/, CHANGELOG.md, git log - grep on demand. Memory is a snapshot: before acting on something memory says exists, verify it still does.
9. Learning is gated. Proposed lessons go to docs/lessons/PENDING.md as: what happened / what check should have caught it / what was added / retire-when. Confirmed-good calls count as lessons too, not only corrections. Never record what is derivable from the repo itself. Pending entries are not acted on; a human moves approved entries into INDEX.md.
10. Forgetting is mandatory. Hard caps: 20 approved lessons, 180 lines for this file, the template's core skills (at most 8) plus 2 project skills plus the skills the adopted profiles declare. The maintain procedure archives on evidence (unused > 45 days, or retire-when met), never on vibes.
11. Archive, never delete. Removing a repo artifact means moving it to .archive/ with a one-line reason, only during a maintenance pass, never mid-task. Anything else destructive follows docs/rules/destructive-actions.md: exact absolute target verified read-only first, never a root, home, workspace root, broad glob, or unresolved variable, narrowest recoverable operation, result verified and reported.
12. Security defaults. Proprietary code and data are private by default. Never commit credentials, tokens, production data, or unapproved raw datasets; the secret scan in check.sh is not optional. Widening exposure (public repos, removed auth, wider network access) requires explicit human authorization. See docs/rules/security.md.
13. Dependencies are justified. Check existing capability first; the commit body states why. Lockfile committed; lockfile changes reviewed; unused dependencies removed at maintenance.
14. Evidence before claims. Run it and read the output in this turn before saying it passes. Distinguish built, trained, evaluated, validated, deployed, and production-ready. Never fabricate a value: unverifiable stays empty as "N/A - reason" and is reported. A plausible wrong answer is worse than a visible gap. Full numerical precision internally; round only for display.
15. Scope and autonomy. Read-only inspection authorizes no edits. A build request authorizes normal reversible work inside the requested scope. Irreversible or outward-facing actions (publishing, deleting data, deployments, external messages, cost changes) need human approval; approval is per-instance until the human records a standing override in Project decisions, after which stop re-asking. Do the requested scope completely, then stop; propose extras separately.
16. Delegation. The main session is the advisor: it decomposes, designs schemas, reviews, verifies, and commits. The plan is a task graph: nodes with dependencies, a worker tier and owner files, and nodes in one wave own disjoint files. Workers execute bounded mechanical tasks with exact paths and known pitfalls, never commit, and never edit the same file concurrently. A monitor agent tracks every push to terminal state. No agents for conversational turns, judgment calls, or trivial edits. Speed comes from parallel rigor, not less rigor.
17. Long work runs as checkpointed, resumable background processes with a gitignored STATE file, never as a token-burning agent loop. See docs/procedures/longjob.md.
18. Generated artifacts (CHANGELOG.md, lockfiles, build products) are never hand-edited. Change the source or generator and rebuild; CI freshness-checks them.
19. Escape hatch. A task prefixed "quick:" skips spec and plan ceremony. It never skips rules 2, 6, 12, 14, or 15, and anything merged still requires green CI.
20. Style. Plain hyphens only - no em dashes or en dashes anywhere in repo output. No attribution trailers of any kind. Concise, lead with the result, observational reporting: quote the numbers and let evidence carry the conclusion.
<!-- KERNEL:END -->
```

**Section 2 - Standards** (editable; the start procedure may extend it per stack):

```markdown
## Standards

- Non-obvious modules open with a header: purpose, inputs, outputs, dependencies, assumptions, and the validation source when logic is ported from elsewhere.
- Comments explain why, constraints, or provenance - never what, and never the current task or ticket.
- Errors are explicit and actionable; malformed input is never silently converted into plausible output.
- Tests are deterministic: await the actual promises and events, never race real work against a wall-clock timeout. Test contracts and behavior, not incidental internals. Cover empty, malformed, extreme, duplicate, partial, and missing inputs.
- Ported or numerical logic gets golden-master tests pinned to validated real numbers with units, source, and documented tolerance. Never change expected values just to match a new implementation.
- Architectural boundaries are enforced mechanically (lint/import rules wired at start), with dependencies pointing inward and external systems behind adapters.
- No speculative abstraction: three similar lines beat a premature abstraction. Match the surrounding code's idioms. Typed arrays and minimal allocation in numeric hot loops; measure before optimizing and record before/after evidence.
- Local folders mirroring canonical records are named by the canonical ID, no parallel schemes.
- README stays present-tense: what the thing IS, not a history.
```

**Section 3 - Response shape** (editable):

```markdown
## Response shape

- Lead with the result or next action.
- Keep active steps bounded and visible.
- Finish the primary issue before presenting secondary issues separately.
- Distinguish confirmed causes from hypotheses; never present an inference as evidence.
- Preserve relevant information when brevity would make the answer incomplete.
```

**Section 4 - Rules index** (one line each; open on match, never load wholesale; the CI cost line since 2026-11-17):

```markdown
## Rules index (triggered)

- Architecture and boundaries -> docs/rules/architecture.md
- Security, secrets, exposure -> docs/rules/security.md
- Data classes, provenance, hashing, what enters git -> docs/rules/data-provenance.md
- Experiments, models, leakage, validation status -> docs/rules/scientific-integrity.md
- Deleting or overwriting anything material -> docs/rules/destructive-actions.md
- CI permissions, pinning, caching, deploy gating -> docs/rules/ci-baseline.md
- Advisor, workers, reviewer, monitor, task graph, time caps -> docs/rules/orchestration.md
- Model tiers, harness adapters, mirror parity -> docs/rules/models.md
- Project type bundles (rules, gates, tools, playbooks) -> docs/profiles/README.md
- Before the first feature: what to automate, which tools exist or must be built -> docs/procedures/discover.md
- Hunting defects proactively; defect memory -> docs/procedures/bughunt.md, docs/DEFECT_MEMORY.md
- Tests from day one, quarantine, oracle first -> docs/procedures/tests.md
- Lessons back to the template; staying in sync -> docs/procedures/upstream.md
- Consolidating memory against session transcripts (dreaming) -> docs/procedures/dream.md
- Owner preferences, feedback capture, baselines, draft review -> docs/procedures/preferences.md
- CI cost, slow or expensive checks, staging, reuse, selection, sharding -> docs/procedures/ci-cost.md
```

**Section 5 - Project decisions** (template state; start fills every line):

```markdown
## Project decisions

Status: TEMPLATE - not initialized. Run docs/procedures/start.md before any project work.

- Purpose, users, non-goals, boundary: {{FILLED_BY_START}}
- Ownership and visibility: {{private/public, solo/team}}
- Git workflow: {{branch+gated merge (default) OR direct-to-main, recorded as an explicit choice}}
- Release model and versioning source of truth: {{FILLED_BY_START}}
- Deploy target and exposure: {{FILLED_BY_START or none}}
- Canonical verification: ./scripts/check.sh
- Decision records: {{docs/decisions (default) or the folder the project already keeps ADRs in}}
- Data policy: {{what may enter git; where large/private data lives}}
- Risk profile: {{ordinary / scientific / safety-sensitive / embedded}}
- Profiles: {{FILLED_BY_START - software always; add scientific, embedded-firmware, hardware-pcb, data-analysis as adopted}}
- Capability map: {{FILLED_BY_START - docs/CAPABILITY_MAP.md date and the top tools to build}}
- Standing overrides recorded by the human: {{none yet}}
- Stack and commands: {{FILLED_BY_START - must exactly match scripts/check.sh}}
```

### 3.2 CLAUDE.md

Exactly one line:

```
@AGENTS.md
```

(Claude Code expands the import at load time; other harnesses read AGENTS.md directly. One file of truth. Do not mention any local instruction file here.)

### 3.3 scripts/check.sh

The single entry point; CI runs this exact script so local and CI cannot diverge. Requirements:

- `#!/usr/bin/env bash`, `set -euo pipefail`, executable bit set.
- Step 1, always: kernel hash verify via `scripts/kernel-hash.sh --verify`. On mismatch, print a loud multi-line error explaining kernel drift and the sanctioned edit path (human approval + `--update` in the same commit); exit 1.
- Step 2, always: AGENTS.md line budget, `wc -l` <= 180, else fail.
- Step 3, always: untracked-files report. `git status --porcelain` untracked entries are printed as a warning block (non-fatal) so nothing new is silently left unstaged. New modules that pass locally while never being staged is a known CI-breaker.
- Flags: `--quick` (the in-work lane), `--fast` (since 2026-11-17: `--quick` with the self-tests cut to those the changed files map to; prints that it is not the full gate) and `--full-mutation`.
- Step 4, always (Amendment 2): the index executable bits of scripts/ and tests/template/ (step 4f2, before the self-tests, since 2026-11-17), the dash scan on tracked files, the memory caps and mirror parity (`scripts/lessons.sh check`), the task graph (`scripts/taskgraph.sh check`), the ADR numbering and format (`scripts/adr.sh check`, Amendment 3) and `scripts/selftest.sh` whenever `tests/template/` exists, the preference register check (`scripts/preferences.sh check`) and the private-terms check (`scripts/private-terms.sh check`) and the test-code budget (step 4k: `scripts/test-budget.sh check` against tests/BUDGET, skipped when tests/BUDGET is absent) whenever each script exists. `--quick` never skips this step. The self-tests are reused when the declared inputs are unchanged (`scripts/selftest-reuse.sh`; `CHECK_SELFTEST=full` forces a run, CI never reuses), check.sh prints a timing line, and `--fast` prints on stderr why each self-test was selected (since 2026-11-18).
- Step 5: template-mode gate. If `.start-done` does not exist: run the template self-test (script syntax, required-file tree, placeholders, skill frontmatter, settings.json validity, the `tests/template/fixtures/check.sh` identity, BLUEPRINT tree parity, the template Python ruff contract with pinned ruff 0.16.10 from PATH, `uvx` or `pipx` (network on first use), no pipe into `head` in `scripts/*.sh`, `.claude/skills` equal to the `CORE_SKILLS` list in `scripts/lessons.sh`), print `TEMPLATE MODE - start has not run; running the template self-test.` and exit 0 only if the self-test and step 4 passed. A green badge in template mode attests template integrity, not inactivity.
- The stack steps live in the project-owned `scripts/stack-check.sh`, which check.sh runs last with `--full-mutation` and `--quick` passed through; template-sync never touches it, so check.sh stays template-owned and syncs cleanly. Start writes it, each step a clearly commented block: format check -> typecheck -> lint (including mechanical boundary rules) -> tests -> secret scan (gitleaks) -> production build if the stack has one -> mutation testing on changed files (full run behind a `--full-mutation` flag) -> generated-artifact freshness check (regenerate CHANGELOG.md with git-cliff to a temp path and diff; fail on unexplained drift).

### 3.4 scripts/kernel-hash.sh

`--verify`: extract the block from `<!-- KERNEL:BEGIN -->` through `<!-- KERNEL:END -->` inclusive, sha256, compare to `.kernel.hash`, exit accordingly. `--update`: recompute and overwrite `.kernel.hash`, printing a reminder that this belongs in a human-approved commit. Write the extraction logic once, here; check.sh calls this script rather than duplicating it.

### 3.5 scripts/ci-watch.sh

Mechanizes "a push is not done until CI is terminal." Capture the exact HEAD SHA; verify the remote branch points at it (`git ls-remote`); then poll every required check for that SHA via `gh` until each reaches a terminal state, printing transitions. Exit 0 only if all succeed; on failure, print workflow, job, and log URL, exit nonzero. Before polling it prints the workflows the commit can trigger, derived from the files it changes and each workflow's push filters (branches, tags, paths, paths-ignore), and waits for each of those to finish; a filter it cannot decide counts as expected, a root commit expects all and says so, and a SHA not in the local repository is reported as underivable (only a confident derivation may conclude that nothing is expected); `--expect` overrides, `--base` diffs from the pre-push remote SHA for a push of several commits, `--plan` prints the set and exits (Amendment 3). Sensible timeout with clear message; a timeout exits 3 so the monitor re-runs it. On a SHA mismatch print both SHAs; on failure print the failing log tail verbatim. Degrade: if `gh` is absent, say exactly what could not be verified and exit nonzero (unverified is not success - kernel rule 14).

### 3.6 scripts/new-task.sh

Args: slug and optional mode. Creates a branch per the recorded workflow, instantiates `.work/TASK.md` from the template with title, mode, branch, and date filled, prints next steps. Refuses to overwrite an in-progress TASK.md.

### 3.7 scripts/bg.sh

Minimal background-job wrapper: `start <name> -- <command>` (nohup, log to `.work/jobs/<name>.log`, pidfile, exit-marker file with code and finish time), `status`, `tail`, `stop`. Jobs must checkpoint their own progress; the wrapper's README-comment says so and points to docs/procedures/longjob.md.

### 3.8 .github/workflows/ci.yml

- Top comment: the start procedure fills setup, enables branch protection requiring this check when the recorded workflow uses gated merges (via `gh api` if available, else logged as a manual step), and sets repo description/topics.
- `permissions:` block set least-privilege (contents: read as baseline).
- Job `check`: checkout (pinned action version), `{{SETUP_STEPS_FILLED_BY_START}}` (pin runtime version, frozen lockfile install), run `./scripts/check.sh`.
- Job `deploy` ({{delete if no deploy target}}): needs `check`, runs only on version tags, `concurrency:` group to serialize, `{{DEPLOY_STEPS_FILLED_BY_START}}`, records deployed SHA and result in the run summary. Deployment depends on validation of the same SHA, per docs/rules/ci-baseline.md.

### 3.9 docs/procedures/ - portable, numbered, any agent can follow

Each procedure's text lives only in its own file; this section summarises it and points there (the files own the steps and change faster than this record).

- **start.md** (`docs/procedures/start.md`): the one-shot ritual that turns the template into a project. It refuses to run again once `.start-done` exists, runs the doctor and capability discovery first, asks one batched interview, wires the stack into `scripts/stack-check.sh` and `ci.yml`, fills Project decisions (including `Profiles:`), writes ARCHITECTURE, README and the first ADR, configures the harness, verifies a clean non-template `./scripts/check.sh`, and writes `.start-done` and `START_REPORT.md`. It never touches the kernel or `.kernel.hash`.
- **ship.md** (`docs/procedures/ship.md`): the done-gate. Confirm scope, version, run `./scripts/check.sh` and keep its output and verified tree id, reviewer gate bound to that tree, regenerate CHANGELOG, conventional commit, push and monitor the exact SHA to terminal success, release when a wave ships, then the fixed handoff format.
- **retro.md** (`docs/procedures/retro.md`): end-of-task learning capture. Each defect is classified by discovery route; escaped or human-reported ones need a failing-then-fixed test and, if no check can express the cause, one PENDING entry; confirmed-good calls and time-costing traps count; counters are updated, the TASK.md Retro is filled and the file is archived to `.work/done/`.
- **maintain.md** (`docs/procedures/maintain.md`): periodic pruning, never mid-task. Caps through `scripts/lessons.sh check`, archival on evidence, the full mutation run, local-first and dependency audit, kernel hash and changelog freshness, and a dated MAINTENANCE.log entry.
- **bugfix.md** (`docs/procedures/bugfix.md`): reproduce on real data, find the numeric root cause, regression test first and shown failing, smallest patch, targeted tests then the gate, adversarial review, ship.
- **audit.md** (`docs/procedures/audit.md`): full-repo review with triggers, scope, P0-P3 priorities, and confirmed defects kept apart from risks and ideas.
- **longjob.md** (`docs/procedures/longjob.md`): slow work runs through `scripts/bg.sh` with checkpoints and a STATE file, politely, and resumes rather than restarts.

### 3.10 docs/rules/ - triggered reference rules (each <= 40 lines, dense, no filler)

- **architecture.md**: domain/analysis logic independent from UI, storage, hosting, SDKs; dependencies point inward through explicit contracts; external systems behind adapters; validate and normalize at boundaries, pass typed values into the core; document units, sign conventions, frames, sampling assumptions, missing-value behavior; expensive work off the UI thread; async UI guarded against stale results with cancellation; unavailable controls disabled with a reason or omitted; the dependency-direction diagram (UI -> workflows -> pure core; external -> adapters -> contracts).
- **security.md**: private by default; never commit passwords, tokens, keys, certificates, connection strings, production data; secrets in the approved store; least privilege per identity; no widening exposure without human authorization; no sensitive values in logs, artifacts, or screenshots; validate file type/size/recursion/decompression limits; normalize paths, reject traversal and writes outside the intended root; never execute imported content or interpolate untrusted data into shell commands; review lockfile changes; rotate exposed secrets immediately.
- **data-provenance.md**: keep raw source, normalized data, features, labels, models, and reports distinct; no large raw datasets in git unless designed for them; commit only minimal approved fixtures with source linkage; SHA-256 digests identify external sources; never credentials or private URLs in manifests; preserve original counts, derive percentages reproducibly; never overwrite raw observations with adjusted values; record absolute-vs-control semantics and units in schemas; versioned schemas, strict validation, explicit duplicate policy.
- **scientific-integrity.md**: start from an accepted reference or hand-calculated fixture; record input, expected output, units, source, precision, tolerance (derive the tolerance, do not default to 1 percent unless it is the accepted contract); deterministic seeds stored with parameters; never change expected values to match a new implementation - if the reference is wrong, document evidence and the decision first; independent runs stay independent groups; split train/validation by run group to prevent leakage; report independent-run count, uncertainty, limitations; few-run models are prototypes; software verification is not field or regulatory validation - state validation status honestly.
- **destructive-actions.md**: the seven-step protocol from kernel rule 11, expanded with examples of forbidden targets and the recoverable-first preference.
- **ci-baseline.md**: frozen lockfile installs, fail on metadata/lockfile disagreement; least-privilege workflow permissions; pin third-party actions; cache keys include lockfile/toolchain hashes; upload failure artifacts without secrets; deployment depends on validation of the same SHA; serialize racing deploys; never cancel a production deploy unless rollback design makes it safe; record deployed commit, artifact, environment, time, result; documented rollback path.

### 3.11 .work/TASK.md - template content

```markdown
# Task: {{title}}
Mode: standard | quick | autopilot
Branch: {{branch}}
Date: {{date}}

## Goal
{{one paragraph}}

## Non-goals
- {{what this task will not do; scope creep is checked against this list}}

## Budget
<!-- declare before work starts; on exhaustion: stop, keep the best verified
     artifact, and report unresolved items with reasons - never hide a partial
     result behind a fluent answer -->
- Wall-clock: {{max}}
- Subagents / workflow runs: {{max}}
- Retries per failing step: {{max, default 2}}
- Escalate to human when: {{budget exhausted | criteria unreachable | scope exceeds Non-goals}}

## Assumptions
<!-- Amendment 4: [confirmed] the human said so, [verified] -> evidence, [open];
     scripts/tasklint.sh ship fails while any line is [open], except in quick mode -->
- [open] {{assumption}}

## Acceptance criteria
<!-- each maps to an executable test where possible; list test paths; a ticked
     line needs -> an existing path or -> judgment: reason (scripts/tasklint.sh) -->
- [ ] {{criterion}} -> {{test path or "judgment: reason"}}

## Plan
<!-- task graph (Amendment 2): one node per line; nodes in one wave own disjoint files; validated by scripts/taskgraph.sh -->
| node | depends on | owner files | worker tier | status |
|---|---|---|---|---|
| {{node}} | {{- or node names}} | {{paths}} | {{cheap/standard/strong/advisor}} | todo |

## Plan verdict
<!-- Amendment 4, autopilot only: the reviewer's plan review before any node starts -->

## Progress log
<!-- timestamped one-liners; this is what survives compaction -->

## Review verdict
<!-- written ONLY by the independent reviewer -->

## Retro
<!-- filled by docs/procedures/retro.md -->
```

### 3.12 docs/lessons/

- **INDEX.md**: header explaining format, then zero entries. Format: `- [L001] <one-line, situation-triggered description> - <the lesson, one or two lines> (used: 0, last: -, approved: YYYY-MM-DD, retire-when: <condition>, trigger: <globs>)`; the trigger field is optional and last (path globs a diff can show, matched by `scripts/lessons.sh match`, ADR 0017) and `approved:` follows `last:`. Separate file per lesson only if genuinely long.
- **PENDING.md**: header: proposed lessons await human approval; unapproved entries are never acted on; approval = human moves the entry to INDEX.md. Confirmations and corrections both belong here.
- **QUARANTINE.md**: header: flaky tests are defects; each entry carries test path, observed flake behavior, date, and an owner task. A quarantined test may not be deleted.

### 3.13 .claude/ - accelerators only; the repo must function without this directory

- **settings.json**: minimal safe defaults; disable commit/PR attribution trailers (verify the current setting keys against Claude Code docs at build time; if unverifiable, ship `{}` plus a comment in START_REPORT territory - do not invent keys) (VERIFY). Also a `SessionStart` hook running `scripts/session-context.sh`, which injects the mode line, the kernel rule 7 reminder and any in-progress `.work/TASK.md` at startup, resume, clear and after compaction (mechanizes rule 7 for Claude Code; other harnesses keep the prose rule); since Amendment 4 it also prints the branch, `git status --short` (capped at 20 lines) and the last 10 commits. Amendment 4 adds a `PreToolUse` hook (matcher `Bash|PowerShell`) running `scripts/destructive-guard.sh` and a `Stop` hook (timeout 120 seconds; the quick gate runs detached and a later stop reads its result, since 2026-11-15) running `scripts/stop-gate.sh` (VERIFY 2026-10-29: Stop stdin carries `stop_hook_active`, exit 2 blocks with stderr fed back, project hooks also run inside subagents). Since Amendment 5 to 7 the file also wires a `UserPromptSubmit` hook running `scripts/feedback-log.sh` (the preference feedback log, ADR 0011), the `PreToolUse` shell-stdin refusal `scripts/refuse-shell-stdin.sh --warn-long` beside the destructive guard (matcher `Bash|PowerShell`, ADR 0015), and `scripts/hooks-dispatch.sh <EVENT>` as the first hook of SessionStart, UserPromptSubmit, PreToolUse (matcher `Bash|PowerShell|Edit|Write|NotebookEdit`) and Stop, which runs the project's own `scripts/hooks.d/<EVENT>/` hooks (PreToolUse fails closed).
- **agents/reviewer.md**: `model: inherit`, read-only tools (VERIFY current tools syntax). Body: fresh-context adversarial reviewer; receives the diff, `.work/TASK.md`, the verify output (Amendment 3), and files it chooses to read; must not receive implementer reasoning; returns FAIL when the verify output is missing, truncated or not clean at every stage; checks criteria met, tests assert requirements not current behavior, no gate weakened, no secrets, no unjustified dependencies, edge cases handled, the AGENTS.md rules index and the adopted profiles' rules; writes PASS/FAIL ending with an Evidence checked list with specifics into the Review verdict section; gains nothing by being agreeable.
- **agents/explore.md**: `model: haiku`, read-only; fast search and summarization; returns conclusions with file:line, quotes a few lines at most, skips vendored, build and dependency folders, never modifies.
- **agents/worker.md**: `model: sonnet`; edit-capable but git commit and push blocked by a PreToolUse hook (Amendment 3: matcher `Bash|PowerShell`, body `scripts/worker-git-guard.sh`, VERIFY 2026-10-23; this mechanizes "workers never commit"). Body: executes exactly the scoped instruction it is given - precise paths, schemas, pitfalls; replies with files touched, each check's command and verbatim result ("could not run" stated as such) and conflicts; no version bump unless briefed; if its instruction conflicts with observed evidence, follows the evidence and says so.
- **agents/monitor.md**: `model: haiku`; tools limited to Bash for `scripts/ci-watch.sh` and gh reads (VERIFY). Body: given a SHA, watch every required check to terminal state and report in the monitor's own format; runs in the foreground at the maximum tool timeout and re-runs on timeout, never in the background.
- **agents/dreamer.md** and **agents/taste-dreamer.md**: `model: sonnet`, read-only (Read, Grep, Glob); the dream's memory pass and taste pass return numbered proposals with evidence and never edit (ADR 0009, ADR 0011).
- **skills/**: seven thin wrappers (start, ship, retro, maintain, adr, template-update and dream), each pointing at its procedure. Each SKILL.md: a description written to trigger on the situation ("Initialize this template for a new project...", "A logical change is complete and ready to land...", "A task just finished; capture what external signal showed...", "Periodic pruning and cap enforcement..."), body = "Follow docs/procedures/<name>.md exactly." Procedures are the truth; skills are pointers.

### 3.14 manifest.md

```markdown
# Environment manifest (declarative - start checks, reports, degrades; it does not assume)

Required for start to complete: git; a working language toolchain; ability to execute scripts/check.sh end to end.
Strongly recommended: gh CLI (checks, releases, branch protection, repo metadata); gitleaks; git-cliff.
Recommended methodology plugin (Claude Code): Superpowers, via the official plugin marketplace (VERIFY current install command at start time). Other harnesses: docs/procedures/ is the fallback methodology.
Policy: CLI tools over MCP servers. MCP schemas cost resident context every turn; CLIs cost nothing until invoked. Add an MCP server only when no CLI equivalent exists; record the justification as an ADR.
Search: prefer rg for repository text search. Edits: patch-based, scoped, reviewable. Non-interactive commands; deterministic scripts.

## Delegation accelerators (harness-specific; kernel rule 16 governs)

- Claude Code: for large parallel scoped work (per-file audits, mass
  migrations, extraction across many documents), prefer a dynamic workflow
  over hand-rolled worker spawning - Claude writes the orchestration script,
  intermediate state lives in script variables instead of the advisor's
  context, and caps are 16 concurrent / 1,000 total per run (VERIFY current
  availability and caps in the Claude Code workflows docs at run time).
  Declare the TASK.md Budget before any fan-out and define the reducer first.
- Never fragment coherent-context work (architecture design, tightly coupled
  refactors, narrative documents). One context, per kernel rule 16.
- Parallel edit isolation: concurrent edit-capable workers each get their
  own git worktree; within one tree, two workers never touch the same file
  (kernel rule 16).
- Other harnesses: use the native parallel mechanism or sequential workers;
  the budget-first and reducer-first rules still apply.
```

### 3.15 Remaining files

- **cliff.toml**: standard git-cliff config parsing Conventional Commits (feat, fix, docs, test, refactor, perf, build, ci, chore) into Added/Fixed/Changed sections.
- **README.md** (template state): what this template is (one paragraph); quickstart: clone -> open your coding agent -> say "run /start" (Claude Code) or "follow docs/procedures/start.md" (any harness) -> answer one batched interview -> the repo rewrites itself for your project; the philosophy in three lines (checks over prose; external signal only; memory that forgets); a short map of where things live; note that /start rewrites this README; "add a LICENSE before publishing."
- **BACKLOG.md**: scaffold with column headers (item, priority, reason, status) and no rows.
- **docs/ARCHITECTURE.md** and **docs/operations.md**: placeholder headers + `{{FILLED_BY_START}}`.
- **docs/decisions/0001-template-architecture.md**: ADR (Context/Decision/Consequences) recording: AGENTS.md-as-truth with CLAUDE.md import; kernel hash detection; check.sh single gauntlet; four-tier memory with gated learning and mandatory forgetting; generated-changelog-with-detailed-commit-bodies (and why hand-edited changelogs were rejected: generated artifacts are never hand-edited, and commit bodies make the record atomic by construction); CLI-over-MCP; delegation with commit-denied workers. Point to BLUEPRINT.md.
- **.editorconfig**: root=true; utf-8; lf; final newline; trim trailing whitespace (markdown excepted for double-space breaks if desired).
- **.gitattributes**: `* text=auto eol=lf` plus common binary exclusions.
- **.gitignore**: `.env`, `.env.*` (allow `!.env.example`), `.work/jobs/` contents (keep `.gitkeep`), the local instruction file name used by the harness (single line, no comment advertising it), OS/editor junk, caches, coverage, build products. Comment: `.work/TASK.md` and `.work/done/` are deliberately committed - they are memory.
- **.archive/README.md**: two lines: nothing here is deleted, only moved; every entry gets a one-line reason in the moving commit.
- **.kernel.hash**: generated last via `scripts/kernel-hash.sh --update` once AGENTS.md is final.

### 3.16 docs/profiles/ - project-type bundles (Amendment 2)

A profile carries what a project type needs beyond the software baseline: rules to promote into the AGENTS.md rules index, gates to wire into `scripts/stack-check.sh` and CI, tools to install or build, playbooks and defect-pattern checklists, an agent and skill set, parameters and record conventions, and additions to the definition of done. `docs/profiles/README.md` holds the index and the selection procedure; each profile is `docs/profiles/<name>/PROFILE.md`.

- `software`: always on; the baseline every project gets.
- `scientific`: reference fixtures, golden masters, deterministic seeds, documented tolerances, validation status.
- `embedded-firmware`: code that drives physical outputs; safe states, fault latching, host-side simulation, hardware-in-loop gate.
- `hardware-pcb`: board design with a decision log, requirements, issue ledger, datasheet store and release gate.
- `data-analysis`: raw instrument files and logs, import contracts, provenance, analysis and reporting.
- `product-render` (2026-11-17, second-project evidence): CAD-to-render stills and films in Blender; rules RND-1 to RND-13 and gates over the library `product-render` procedure, skill and tools, which stay in `docs/library/` and are pointed to, not copied.

Start question 7 (risk profile) is answered with a list; the selection is recorded in Project decisions as one `Profiles:` line, and every name must have a folder here. A profile gate that cannot run on the machine is logged in START_REPORT.md, never wired as a no-op.

### 3.17 New procedures (Amendment 2)

- `docs/procedures/discover.md`: capability discovery before start (start step 0). Classifies every project activity as automate, semi-automate or human only; inventories CLI and MCP tools (CLI over MCP); lists tools to build ranked by hours saved over hours to build; writes `docs/CAPABILITY_MAP.md`.
- `docs/procedures/bughunt.md`: proactive defect hunting, distinct from bugfix. Concerns chosen from the profile checklist and `docs/DEFECT_MEMORY.md`, a ten-pass review by fresh-context readers, findings recorded and fixed through bugfix.
- `docs/procedures/tests.md`: tests from day one. Harness, gate step and one passing test per applicable layer wired at start; the determinism contract; oracle before implementation.
- `docs/procedures/upstream.md`: process lessons flow up to the template through `docs/lessons/UPSTREAM.md`; template updates flow down through `scripts/template-sync.sh`; the same file lists the core file set and steps for adopting the template into an existing project.
- `docs/DEFECT_MEMORY.md`: project memory of confirmed defects with the check that now prevents each; a fix without a row is not done.
- `docs/rules/orchestration.md` and `docs/rules/models.md`: the task graph, waves and disjoint owner files; model tiers rather than model names, harness adapters and the parity rule.

### 3.18 New scripts and tests/template (Amendment 2)

- `scripts/lessons.sh`: enforces the lesson caps, usage counters and retire-when expiry mechanically instead of by reading.
- `scripts/taskgraph.sh`: validates the `.work/TASK.md` Plan table (known nodes, no cycles, disjoint owner files within a wave, valid tiers and statuses).
- `scripts/template-sync.sh`: fetch the template at a tag, diff the core files, apply non-conflicting updates, never touch Project decisions, re-verify the kernel hash, log the run.
- `scripts/quickgate.sh`: the fast subset of the gauntlet for use during work; the full gate runs before publication.
- `scripts/selftest.sh`: runs `tests/template/` against `kernel-hash.sh`, `new-task.sh`, `lessons.sh`, `taskgraph.sh`, `quickgate.sh`, `template-sync.sh`, `adr.sh`, `ci-watch.sh`, `worker-git-guard.sh` (the last three since Amendment 3), the check.sh always section and the blueprint parity function, and `test_feedback.sh` and `test_preferences.sh` cover the feedback hook and the preference registers; called from check.sh in every mode whenever `tests/template/` exists.
- `scripts/adr.sh` (Amendment 3): `check` enforces contiguous NNNN numbering, `NNNN-slug.md` names, the `# NNNN - Title` line, `Date:` and `Status:`, the Context, Decision and Consequences sections in order, superseded-by targets and no leftover placeholders; `new <title>` writes the next ADR from the template. Since 2026-11-17 `check` also reads the records folder from the Project decisions "Decision records" line (default docs/decisions), fails on ADRs kept in another known folder, checks that every ADR cited by path in docs/procedures, docs/rules and docs/profiles exists (formerly check.sh step 5h, template mode only), and compares numbers added on the branch with the remote default branch, saying so when it cannot fetch. Runs in check.sh's always section.
- `scripts/worker-git-guard.sh` (Amendment 3): the worker agent's commit and push block, one script for every shell the harness offers.
- `scripts/destructive-guard.sh`, `scripts/stop-gate.sh`, `scripts/tasklint.sh`, `scripts/doc-eval.sh` (Amendment 4): see the Amendment 4 entry below.
- `tests/template/`: fixtures and plain-bash tests (no test framework required) so the template's own scripts are verified, not assumed.

---

## 4. Stack reference table (start fills stack-check.sh from this; verify tool currency at start time)

| Role | Python | TypeScript/Node | Go | Rust |
|---|---|---|---|---|
| Format | ruff format | prettier or biome | gofmt | rustfmt |
| Lint + boundaries | ruff + import-linter | eslint or biome + import rules / tsconfig refs | golangci-lint | clippy |
| Typecheck | pyright or mypy (strict) | tsc --noEmit (strict) | built-in | built-in |
| Tests | pytest | vitest (+ playwright for e2e) | go test | cargo test |
| Mutation | mutmut | Stryker | go-mutesting (weak - note it) | cargo-mutants |
| Secrets | gitleaks | gitleaks | gitleaks | gitleaks |
| Pinning | pyproject + lockfile (uv/poetry) | pnpm + lockfile, frozen in CI | go.mod/go.sum | Cargo.lock |

Profiles: scientific work adds reference fixtures, golden-master tests, deterministic seeds, documented tolerances. Embedded adds pinned toolchain, firmware build, protocol fixtures, host-side tests, and a documented hardware-in-loop gate. Other stacks: research current equivalents for every role; unfillable roles are logged in START_REPORT.md with a reason.

---

## 5. Build order

1. `git init`; save this file to `docs/BLUEPRINT.md`; first commit.
2. AGENTS.md (kernel byte-exact) + CLAUDE.md; then `scripts/kernel-hash.sh` and run `--update`.
3. `scripts/check.sh` and the other four scripts; verify check.sh runs green in template mode, and verify it FAILS when you temporarily alter one kernel character (restore after).
4. `ci.yml`, `.gitignore`, `.editorconfig`, `.gitattributes`, `manifest.md`, `cliff.toml`.
5. `docs/` procedures, rules, lessons files, ARCHITECTURE/operations placeholders, ADR-0001.
6. `.work/` templates, `.archive/README.md`, `BACKLOG.md`.
7. `.claude/` agents, skills, settings.
8. `README.md`.
9. Conventional commits per logical unit throughout; final tag `template-v0.2.0`.

## 6. Acceptance checklist - self-verify before declaring done

- [ ] Tree matches section 2 exactly; every unfilled value is wrapped `{{ }}`.
- [ ] Kernel block byte-exact per 3.1; `scripts/kernel-hash.sh --verify` passes; mutating one kernel character makes check.sh fail (restored after).
- [ ] `wc -l AGENTS.md` <= 180. CLAUDE.md is exactly `@AGENTS.md`.
- [ ] `bash -n` clean on all five scripts; executable bits set; ci.yml is valid YAML.
- [ ] `grep -rP '[\x{2013}\x{2014}]' .` finds no em or en dashes anywhere in the repo, including docs/BLUEPRINT.md.
- [ ] No plugin installed, no start run, no stack wired, no dependencies added; the template stays project-agnostic.
- [ ] Git history is conventional commits; tagged `template-v0.2.0`.
- [ ] Every (VERIFY) item was checked against current docs, or left as a marked TODO with the uncertainty stated in BUILD_NOTES.md.

## 7. Do-nots

- Do not paraphrase or improve the kernel text.
- Do not run the start procedure; that happens per-project.
- Do not add languages, frameworks, example code, or extra tooling to pad value.
- Do not exceed the line and count budgets anywhere; the budgets are the design.
- Do not use em dashes or en dashes in any file you write.
- Do not silently guess on (VERIFY) items; verify or mark TODO.

---

## Amendment 1 (2026-08-01)

Per-task complexity budgets and dynamic-workflow delegation, from the Karpathy autoresearch / Anthropic workflow synthesis (ADR-0002). TASK.md template (3.11) and new-task.sh gain a Budget block; manifest.md (3.14) gains the Delegation accelerators section; start.md now says "the next-numbered ADR" instead of hardcoding 0002. Kernel untouched: budgets are task-state, workflow pointers are harness-specific.

## Amendment 2 (2026-10-09)

Self-improving template (ADR-0003). The original build above is kept as the record; this amendment and sections 3.16 to 3.18 add to it.

Added: project-type profiles (software, scientific, embedded-firmware, hardware-pcb, data-analysis); the discover procedure that runs before start; proactive bug hunting and defect memory; tests from day one; lessons mechanized with caps, counters and expiry; the upstream and sync channel between the template and the projects built from it; a task graph in `.work/TASK.md` validated by `scripts/taskgraph.sh`; model tiers and harness adapters; template self-tests wired into check.sh. Sections 2, 3.3, 3.11 and 3.13 were reconciled with the repository as built (the post-build rounds in BUILD_NOTES.md). Kernel amendments applied (rules 10 and 16 edited, `.kernel.hash` updated with `scripts/kernel-hash.sh --update`) under the owner's blanket authorisation of 2026-10-09 recorded in `.work/TASK.md`: rule 10 skills cap becomes "8 core skills plus the skills the adopted profiles declare" (counted by `scripts/lessons.sh` from each profile's `Skills:` line); rule 16 gains "the plan is a task graph; nodes in one wave own disjoint files" (detailed in `docs/rules/orchestration.md`).

Why: four real projects exposed gaps that the original template could not catch. An embedded controller firmware project (control with safety states) showed that host simulation, defect memory and proactive hunts find what bench tests and reactive fixes miss. A controller PCB project (a large per-issue ledger, decision log, datasheet store) showed that a hardware design needs requirements traceability, a release gate, and tools built early (routability checker, board-from-netlist builder). A vibration data analysis project (raw instrument files) showed the need for provenance rules, import contracts and golden-master fixtures. A CAD add-in project showed that capability discovery (what tools exist, what must be built) belongs before the first feature. Across all four, caps and rules that were prose only were not enforced, so the template now enforces them by script.

## Amendment 3 (2026-10-23)

Ten lessons approved by the owner on 2026-10-23 (L001 to L010 in `docs/lessons/INDEX.md`) applied to the core. The reviewer takes the verify output as input and fails without it, ends its verdict with an Evidence checked list, and checks the rules index and adopted profiles' rules. The worker replies in a fixed format with verbatim check results; its commit and push block moved into `scripts/worker-git-guard.sh` under matcher `Bash|PowerShell`. The monitor stays in the foreground and re-runs on timeout; `scripts/ci-watch.sh` derives the expected workflows from the changed files and path filters, with `--expect` and `--plan`. Explore returns conclusions. The retro records time-costing traps and routes durable decisions to ADRs; bugfix requires every regression test to fail first for the stated root cause. The library adr skill graduated to a core procedure, skill and `scripts/adr.sh`, wired into check.sh's always section (core skills: 5 of 8). Kernel untouched.

## Amendment 4 (2026-10-29)

Nine process ideas from a public knowledge base on agentic coding (coleam00/cole-medin-knowledge-base, no license, so ideas re-expressed and no text copied), approved by the owner on 2026-10-29. Hooks: `scripts/destructive-guard.sh` (PreToolUse, every session) refuses recursive removal of roots, home, the workspace, bare globs and unresolved variables, and destructive git forms (force push, `--no-verify`, `reset --hard`, `clean -f`, `branch -D`, whole-tree checkout and restore, `stash drop` and `clear`), mechanizing kernel rules 6 and 11; `scripts/stop-gate.sh` (Stop) blocks a turn end on broken task state and runs `scripts/quickgate.sh` once every criterion is ticked, cached by working-tree state, because the quick lane takes minutes where template self-tests exist; `scripts/session-context.sh` primes the session with branch, status and the last 10 commits. Task state: TASK.md gains Assumptions and Plan verdict sections, and `scripts/tasklint.sh` (check in the always section, ship in the full gate only) requires evidence for ticked criteria, a status per assumption, no open assumption at ship, and a PASS plan verdict for an autopilot task that has started; the reviewer documents the plan review. Documentation: `docs/procedures/doc-eval.md` with `tests/docs/questions.md` and `scripts/doc-eval.sh` test that a fresh agent finds answers by navigation and declines trap questions; maintain runs it. Style: check.sh also fails on curly quotes, the ellipsis character, non-breaking space, the replacement character and mojibake. ADR 0006 records the hook decisions. The hardware-pcb profile ships `tools/check_quotes.py`, which verifies a cited quote against the stored document and page. Upgrade note: a project that syncs this while an autopilot task is already running (a node doing or done) adds a `## Plan verdict` section with the reviewer's plan review, or `scripts/tasklint.sh check` fails. Kernel untouched.

## Amendment 5 (2026-10-29): product render capability

ADR 0007. The roster gains a CG render department (four leads, seven
specialists) and CG additions to five creative roles; the library gains the
`product-render` procedure and skill, 19 render tools with stdlib cores and
tests, and `docs/library/examples/product-render-sample/`. `scripts/lessons.sh
check` now enforces roster twin parity and hand-off names. No profile yet
(one-project evidence); the outline is the BACKLOG graduation target. Kernel
untouched.

## Amendment 6 (2026-11-08): core skills counted apart

Kernel rule 10 edited with the owner's approval (ADR 0012, `.kernel.hash`
updated in the same commit): the skills cap is the template's core skills (at
most 8) plus 2 project skills plus the skills the adopted profiles declare.
`scripts/lessons.sh` holds the core list, check.sh step 5m pins it to the
template's `.claude/skills`, and `scripts/template-sync.sh` reports a cap
breach after a sync as an action item.

## Amendment 7 (2026-11-18): decisions since Amendment 6 and the CI cost work

One line each; the record is the ADR or file named.

- ADR 0009 `docs/decisions/0009-local-dreaming.md`: the dream procedure consolidates memory against session transcripts, proposals approved by number; `scripts/dream.sh` and `scripts/dream/`.
- ADR 0010: template Python is linted with ruff 0.16.10 under folder-level `ruff.toml` files (check.sh step 5k).
- ADR 0011 and ADR 0013: a personal taste profile and per-project taste, built from the feedback hook's log; `scripts/preferences.sh` and `docs/preferences/`.
- ADR 0012 (Amendment 6): core skills are counted apart from project skills.
- ADR 0014: Codex hooks in `.codex/hooks.json` with payload fixtures in `tests/template/fixtures/codex/`, launched by `scripts/codex-hook.cmd`.
- ADR 0015: the shell-stdin refusal hook is core, and projects add their own hooks under `scripts/hooks.d/<EVENT>/` through `scripts/hooks-dispatch.sh`.
- ADR 0016: the software profile ships a verify skill that runs the real gate (`docs/profiles/software/skills/`).
- ADR 0017: a review verdict binds to the reviewed tree (`scripts/tree-id.sh`, `scripts/tasklint.sh ship`) and lessons carry triggers read by `scripts/lessons.sh match`.
- ADR 0018: a gate change needs a human label on its pull request; agents never add it.
- ADR 0019 `docs/decisions/0019-reuse-the-template-self-test-result-when-its-declared-inputs.md`: the template self-test result is reused when its declared inputs hash to the same content key; unknown means run, CI never reuses, and `scripts/selftest-reuse.sh verify-inputs` proves the input list.
- The 2026-11-18 CI cost work: `docs/procedures/ci-cost.md` is the procedure, with `scripts/test-budget.sh` and `tests/BUDGET` capping test-code growth, `scripts/selftest-reuse.sh` reusing the self-test result by content key, shard weights in `tests/template/selftest-weights.txt`, and a quieter Stop gate (`scripts/stop-gate.sh` runs the quick gate detached, timeout 120 seconds).
- Fleet and rating: `scripts/fleet-status.sh` (per-project template ref, last sync, releases behind) and `scripts/rating.sh` (the numbers behind a template rating), both read-only and offline-capable.
- Profiles: `product-render` graduates from the library into `docs/profiles/product-render/PROFILE.md` (rules RND-1 to RND-13); its procedure, skill and tools stay in `docs/library/`.
- Reconciliation: section 2 lists every ADR, the Codex fixtures and the archive entries; sections 3.1, 3.3, 3.9, 3.12 and 3.13 are present-tense and point at the procedure files that own their text. Kernel untouched.

## Amendment 8 (2026-11-18): faster, enforced gates and kernel-safe fleet sync

- `scripts/lessons.sh` judges each class of shipped agent and skill files with one awk instead of one process per file (83 s to about 11 s of a 109 s `check.sh --fast` on Windows), with identical output.
- `tests/template/test_check_always.sh` is split into six files sharing `tests/template/check_always_lib.sh`, so the shards can spread it.
- CI scans every pull request and push range against the `PRIVATE_TERMS` secret (`scripts/private-terms.sh range`); `gate-label` runs on every pull request and cannot skip; main requires `check`, `gate-label` and `private-terms` with admins included (ADR 0018 amendment).
- ADR 0020: `scripts/template-sync.sh --accept-kernel` and `scripts/fleet-sync.sh`; non-kernel files always sync, and a kernel change is accepted per project by the human or by the standing override phrase the human records.
- `scripts/doc-budget.sh` (step 5n) holds `docs/procedures` to 1100 lines, 160 per file, with every anchor in `tests/docs/procedure-anchors.txt` still under `docs/`.

## Amendment 9 (2026-12-25): work from other projects, and a writing skill that learns

- ADR 0021: `docs/library/skills/writing-for-people` is the master copy of the writing skill. The feedback hook tags the owner's remarks on writing, the digest lists them, and the dreamer proposes `[writing]` edits that the owner approves by number.
- `scripts/papercut.sh` files what got in the agent's way in a local log; each dream digest shows it.
- `docs/library/mcp/` holds KiCad server patches and a changed copy of an Inventor server; `docs/library/` also gains `mesh-to-cad` (unfinished), `stl_bbox`, `mcp-server`, `skill-eval` and `measure`.
- Session start prints a digest of a task record above 12000 bytes. `scripts/private-terms.sh` uses the main checkout's list in a linked worktree. `scripts/tree-id.sh` ignores files being written in `.work/`.
- `docs/rules/scientific-integrity.md` states design as a closed loop; the library `design-loop` skill and procedure carry the steps, the feature register and the round log.
- `REVIEW.md` says what blocks a merge. Later review rounds get the earlier findings, and a third FAIL goes to the owner.
