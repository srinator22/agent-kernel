---
name: design-loop
description: Design a physical part, mechanism or board through repeated rounds of design, analysis and adversarial review until a full round finds nothing to fix. Use when the owner asks to design, improve, strengthen or perfect something that is judged by calculation or simulation, or when an analysis fails its target. Do not use for a change one calculation settles, or for software.
---

Follow docs/procedures/design-loop.md exactly. A failed check changes the
design and starts the next round; it is not the end of the task. Keep the
feature register and the round log current, put a revision on every result, and
stop only when one complete round on one revision raises no must-fix item, or
when a stop rule sends the question to the owner.

Adopting this skill: copy `docs/library/procedures/design-loop.md` to
`docs/procedures/`. Until it is copied, read it from
`docs/library/procedures/design-loop.md`.
