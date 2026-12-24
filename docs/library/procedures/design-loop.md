# Design loop - design, analyse, redesign, until a full round finds nothing

Adopt by copying this file to `docs/procedures/design-loop.md` and the
`design-loop` skill. Origin: one moulded plastic product, taken through many
rounds of CAD, simulation and review. One-project evidence, so the steps are
plausible, not proven general. The project's own parts and numbers stay out.

Use it for a physical part, a mechanism, a board, or anything else whose quality
is judged by analysis before it is made. Do not use it for a change that one
calculation settles.

## The idea

Analysis is part of designing. A failed check changes the shape, the new shape is
analysed again, and this repeats until every feature meets its target with margin
and one complete round raises nothing that must be fixed. One good review is not
the end: later rounds find what the first one missed, and each fix can break a
neighbour.

    targets -> design -> quick checks -> full analysis -> adversarial review
                 ^                                                |
                 +------------- fix what failed <-----------------+
                          stop: one clean round on the same revision

## Before the first round

1. **Targets.** Write what the design must survive and do: loads, life in cycles
   or years, temperatures, handling, wrong use, how it is made, what it may cost.
   Each has a number, a unit, a source and a margin. A target without a source is
   marked as assumed, with a low, middle and high value.
2. **Feature register.** List every feature the user or the maker relies on, one
   row each. A feature without a row is a feature nobody checks.

   | ID | Feature | What it does | Requirement and target | Proof (number, limit, revision, file) | Proof kind | Status |
   |---|---|---|---|---|---|---|

   Proof kind is one of: calculated, simulated, measured in CAD, physically
   tested, none. Status is OK, OPEN with its action, or OWNER DECISION. OK never
   means tested unless the proof kind says so.
3. **Trusted tools.** A script gives no number to the design until it has passed a
   case with a known answer: a total weight, a textbook beam, a natural frequency.
   An unexplained correction factor is a fault to find. Several reviewers reading
   the same wrong script do not replace this test.
4. **Sources.** Material values come from the maker's datasheet, a standard, a
   handbook or a reviewed paper. Mark a guess as a guess and say whether it errs
   on the safe side.
5. **Stop rules.** A budget of rounds or hours, and what goes to the owner: a
   requirement that has to change, or three failed rounds on the same item.

## Each round

1. **Design.** Change the shape for a stated reason. Start with the simplest
   feature that could work: one obvious motion, easy to make, easy to clean. Give
   the changed shape the next revision number.
2. **Quick checks, minutes each.** Hand calculation, fit and overlap, wrong ways
   to assemble it, wall and draft rules, thin slivers and knife edges, and a look
   at pictures of every changed corner. Fix failures here. A long analysis of a
   shape with a known fault is wasted.
3. **Full analysis** of the features the change touches, and of their neighbours,
   at the worst temperature, tolerance and age. Compare with the hand calculation.
   State each result as the value against its limit.
4. **Sensitivity.** Vary each critical dimension over what production really
   delivers. When a small change spoils the result, change the shape. A tighter
   tolerance is the last resort.
5. **Adversarial review.** One fresh reviewer tries to break the design, with its
   own calculation by another route. For a disputed point, one agent argues for
   the design and one against, each with numbers. Then the maker's view: can it be
   moulded, machined, printed, assembled and repaired?
6. **Update the register and the round log.** A result belongs to the revision it
   was run on. After a change, a row it could affect goes back to OPEN.

   | Round | Revision | What failed (value against limit) | What changed and why | New result | Must-fix left |
   |---|---|---|---|---|---|

7. **Go again** without asking, while must-fix items remain and the budget allows.
   When one flaw is found, look for the same kind everywhere on the part, and add
   the check to step 2 so that it runs in every later round.

Physical tests that wait for parts are listed as pending and do not stop the loop.
They do limit the claim: until they are done, the design is "analysed", not
"tested".

## Stop

Stop when all of these hold on one and the same revision:

- every register row is OK or an owner decision that has been taken;
- a complete round, quick checks to review, raised no must-fix item;
- one independent check with a known answer or a different method agrees on the
  results that decide safety or life;
- the pending physical tests are listed, each with what would change if it fails.

When the budget runs out first, hand over the best revision with its open rows.
Never lower a target to end the loop: a target changes only by the owner's word,
recorded with the reason.

## Traps this method came from

- Every run of one simulation was wrong from the start, because its script had never run a known case,
  while several reviewers read the script and passed it.
- Results from an older shape were quoted for a newer one. Revision numbers on
  every result ended that.
- The fit check passed and the part still had knife edges, so the shape scan and
  the pictures are separate checks.
- A rule was followed by its wording and produced a complicated mechanism. The
  reason behind the rule allowed a simple one. Propose the simple one and name the
  rule it touches.

## Works with

`decision.md` for choices that need approval, `experiment.md` for physical tests,
`evidence-levels.md` for how strong a proof is, `measure.md` for improving a single
number, and `docs/procedures/longjob.md` for long analyses.
