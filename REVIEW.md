# Review instructions

Read by code review tools and by anyone reviewing a pull request here. The
reviewer agent's own contract is `.claude/agents/reviewer.md`.

## What blocks a merge

- A wrong result, data loss, or a crash on input the change claims to handle.
- A secret, a private name, a home path or a project name in this public
  repository.
- A test, gate or threshold that was removed, skipped or loosened, or a check
  that now passes without checking.
- A script that no longer works in Git Bash on Windows, on Linux, or, for the
  destructive guard, under bash 3.2.
- A hook that can fail or stall a session.
- An acceptance criterion in `.work/TASK.md` that the change does not meet.

## How to report

- Give the file and line, the input that goes wrong, and what happens. Without
  that evidence it is a question, so ask it as one.
- Name every place the same fault occurs, in one finding.
- Mark a fault that was there before the change as pre-existing. It goes to
  `BACKLOG.md` and does not block.
- At most five minor remarks. Leave out the rest and say how many.

## What to skip

CI already checks line endings, dash characters, line and word budgets, the
kernel hash, matching `.claude` and `.agents` skills, private terms and test
count. Do not repeat those. `CHANGELOG.md` and `.archive/` need no review.
