# 0021 - The writing skill improves through the dream

Date: 2026-12-25
Status: accepted

## Context

The owner's remarks on wording, length and tone are the best evidence of what
the writing skill gets wrong. In one measurement 15 of 16 such remarks were
filed as plain messages, which the digest's Feedback section leaves out, so
no dream could learn from them. The skill also exists in several copies: one
in the owner's user folder, one per project that adopts it.

## Decision

- The master copy is `docs/library/skills/writing-for-people`, an optional
  library item. A project copy sends useful changes back through UPSTREAM.md.
- The feedback hook adds `"writing": true` to a log line whose message remarks
  on the quality of a text. The kind stays as it was. The digest lists these
  lines under "## Writing remarks", and one alone is enough for a dream.
- The dreamer may propose `[writing]`: an exact edit to the skill, or a new
  checker pattern with a text it must flag and one it must not. It needs two
  remarks or one plainly general statement. A project without the skill gets
  a row in docs/preferences instead.
- Nothing changes without the owner's approval of the numbered proposal. A
  changed recipe is first compared with the old one on invented examples.
- A personal copy in the owner's user folder likely wins over a project copy,
  so the proposal names it and the owner approves the same edit there.
- No tracked file quotes the owner or names a project.

## Alternatives considered

- A core skill in every project: rejected, since it takes a core slot and
  context in projects that write little for people.
- Automatic edits from remarks: rejected, since the tag is a word-list guess
  and one remark about one text is not a rule (kernel rule 9).
- A new kind instead of a flag: rejected, since a remark can also be a
  correction or preference and would leave the Feedback and Repeats sections.

## Consequences

- The tag misses some remarks and catches some that are not. The dreamer
  judges each one, and a wrong tag costs one digest line.
- The section adds at most 4000 bytes to a digest.
- Copies can drift until the owner approves the edit in each.
