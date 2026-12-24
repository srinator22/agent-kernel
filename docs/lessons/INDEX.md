# Lessons index

One approved lesson per line. Scan this file before non-trivial work and
open only matching entries; increment `used:` and update `last:` for each
lesson consulted (kernel rule 8). Hard cap: 20 approved lessons (kernel
rule 10); the maintain procedure archives on evidence - unused > 45 days
or retire-when met.

Format:

- [L001] <one-line, situation-triggered description> - <the lesson, one
  or two lines> (used: 0, last: -, approved: YYYY-MM-DD, retire-when: <condition>,
  trigger: <globs>)

`approved:` is the date the owner approved the lesson (required, right after
`last:`). `scripts/lessons.sh check` fails a lesson with `used: 0` more than
45 days after that date: archive it in a maintain pass or record a use.

The trigger field is optional and comes last: space-separated path globs a
diff can show (`*` also crosses `/`), each optionally prefixed `A:` (added),
`M:` (modified) or `D:` (deleted). `scripts/lessons.sh match <diff file or git
revisions>` prints the lessons whose trigger matches a changed path, and the
reviewer applies them (ADR 0017). A lesson no diff can reveal carries none.

- [L014] Taking an outward action (merge, release, publish, rename or change visibility, upload, commit to a connected app) - the auto-mode check refuses unless the owner asked for that action in words; name the action, ask for it, and continue other work meanwhile (used: 7, last: 2026-12-24, approved: 2026-11-09, retire-when: the auto-mode check passes these actions without a per-action request, VERIFY at that time)
- [L015] Running a shell command whose text contains a refused form (test strings, commit bodies, heredocs) - write the text to a file with the file tool and run by path; commit with git commit -F; for real deletes pass the literal absolute path, not a variable (used: 4, last: 2026-11-17, approved: 2026-11-09, retire-when: the harness passes hook payloads that separate data from the command, or the guard parses heredoc bodies as data)
- [L021] Launching parallel agents - brief each with a log and commit-message file name unique to the agent and repository (used: 1, last: 2026-11-17, approved: 2026-11-18, retire-when: a helper hands each agent its own scratch folder)
- [L022] Faking an outside-repo folder (per-user projects folder, home) in a test - create it next to the fixture repository, never inside it, or git lists it as untracked and the check passes through git (used: 0, last: -, approved: 2026-11-18, retire-when: the test helpers create outside-repo folders through one function, trigger: tests/template/*)
