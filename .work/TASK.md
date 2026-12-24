# Task: b21 central wave - papercuts, project tools, writing skill, MCP servers, article advice
Mode: standard
Branch: b21/central
Date: 2026-12-25

## Goal
Bring the owner's reusable work from the other local projects into this public
template without changing those projects: the writing skill and its research, the
upgraded KiCad and Inventor MCP servers, the unfinished mesh-to-cad item and small
tools and fixes. Make the writing skill improve through the dream. Finish the
papercut work of PR 24 and take in PR 25. Apply the advice of the claude.dev
articles and four agent-skill repositories where it closes a real gap. End with
main as the only branch.

## Non-goals
- No change in any other project folder; they are read only.
- Two other private tools stay out (owner, 2026-12-25): no licence and content that is not public.
- Two items from an employer's repositories: ownership not confirmed.
- Fleet dream proposals and taste proposals: not approved by the owner on 2026-12-25.
- Kernel text. Renaming the ship skill (BACKLOG row). Fleet project syncs.

## Budget
- Wall-clock: 6 hours
- Subagents / workflow runs: 1 survey workflow, 3 dream readers, 4 builders, 1 reviewer per round
- Retries per failing step: 2
- Escalate to human when: budget exhausted | criteria unreachable | scope exceeds Non-goals
- Reducer: builders own disjoint files in one worktree and commit nothing; the advisor
  integrates library README, BLUEPRINT, required lists and budgets, then runs the gate.

## Assumptions
- [confirmed] The owner asked on 2026-12-25 for the papercut work to be done; its design stands: a gitignored local log, a script plus one session line, 200 entries, a required refusal field.
- [confirmed] KiCad and Inventor MCP work may be published here; the writing skill is an optional library item whose master is this repository; mesh-to-cad joins main as unfinished (owner's answers, 2026-12-25).
- [confirmed] Dream report 2026-12-25 of this repository: all ten proposals approved.
- [verified] mixelpixx/KiCAD-MCP-Server and NeonGlay/inventor-mcp are MIT -> docs/library/mcp

## Acceptance criteria
- [ ] A change to a path selftest-inputs.list declares `exists:`, or under .work/, selects no test in check.sh --fast -> tests/template/test_check_always_fast.sh
- [ ] scripts/papercut.sh refuses bad fields, enforces the cap, lists groups, and the digest shows them -> tests/template/test_papercut.sh
- [ ] tree-id.sh works while check output is written inside .work/ -> tests/template/test_tree_id.sh
- [ ] Session start prints a bounded task record that keeps open criteria and the latest progress, and warns on an unfilled record on a branch with commits -> tests/template/test_session_context.sh
- [ ] private-terms.sh finds the main checkout's terms file from a linked worktree -> tests/template/test_private_terms.sh
- [ ] The writing checker flags what it claims, including curly apostrophes, and ignores Markdown links -> docs/library/tools/tests/test_writing_check.py
- [ ] The owner's remarks on writing reach the dream digest under their own ids, and the dreamer may propose an exact edit to the writing skill -> tests/template/test_feedback.sh
- [ ] stl_bbox reports size and count for binary and ASCII files -> docs/library/tools/tests/test_stl_bbox.py
- [ ] The owner's closed design loop (design, analyse, redesign until a clean round) is a rule every project gets, with a library skill and procedure -> judgment: docs/rules/scientific-integrity.md and docs/library/procedures/design-loop.md read against the source project's practice
- [ ] No private name, path or owner quote in any new file -> judgment: private-terms.sh check with the owner's list plus a reviewer read
- [ ] The full gate is green on the pushed head -> judgment: CI check job log with its verified tree line

## Plan
| node | depends on | owner files | worker tier | status |
|---|---|---|---|---|
| N1 | - | scripts/tree-id.sh, scripts/session-context.sh, scripts/private-terms.sh, scripts/check.sh, .github/workflows/ci.yml | strong | done |
| N2 | - | docs/library/skills/writing-for-people/SKILL.md, docs/library/tools/tests/test_writing_check.py, docs/research/2026-12-24-writing.md | strong | done |
| N3 | - | scripts/dream/feedback.py, scripts/dream/dream.py, .claude/agents/dreamer.md, .codex/agents/dreamer.toml | strong | done |
| N4 | - | docs/library/mcp, docs/library/procedures/mcp-server.md | strong | done |
| N5 | - | AGENTS.md, REVIEW.md, .claude/settings.json, .claude/agents/reviewer.md, docs/procedures, docs/rules/models.md, docs/library/tools/stl_bbox.py | advisor | done |
| N6 | N1, N2, N3, N4, N5 | docs/library/README.md, docs/BLUEPRINT.md, BACKLOG.md, tests/BUDGET | advisor | doing |

## Plan verdict

## Progress log
- 2026-12-25 N1 to N5 done. Local results: test_tree_id 24, test_session_context 140, test_check_always_fast 46, test_ci_gate_files 16, test_private_terms 147, test_feedback 119, test_dream 439, writing check 26, stl_bbox 8 passed, 0 failed; Inventor server 70 passed with a fake Inventor, 11 live tests not run on the copy; KiCad patches apply at cbb59a6, 17 tests passed. CadQuery absent, so 10 mesh tests skipped.
- 2026-12-25 The writing detector was tried on 4603 real local messages: it first caught about 8 true remarks and missed clear requests to reword a text; STRONG_ACT added with failing tests first.
- 2026-12-25 A builder ran git fetch --dry-run in a live server clone outside this repository, against the brief: unused objects were added to its .git folder; its branch and files are unchanged. Told the owner.
- 2026-12-25 Owner added two points in chat: mark the KiCad patches unfinished, and bring in the closed design loop. Both done; the loop is written from one project's records, generic.
- 2026-12-25 Review round 1 (HEAD 24f31fb): FAIL. Blocking: the CI log was not ready; test sentences and one pattern followed the owner's own wording, and Non-goals named two private items. Minor: a slow pattern in feedback.py, a bugfix.md sentence without its subject, a tab in an example path, the wording in style-exempt.list. All fixed; the slow pattern had a failing test first.
- 2026-12-25 PR 24, PR 25 and task/mesh-to-cad merged onto b21/central; dream set A applied; 79 finished backlog rows archived.

## Review verdict
<!-- written ONLY by the independent reviewer -->

## Retro
<!-- filled by docs/procedures/retro.md -->
