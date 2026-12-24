# Measure and improve - trust a performance number, then move it

Adopt by copying this file to `docs/procedures/measure.md`. Origin: new. The
checklist follows ideas in the pstack benchmark skill (cursor/plugins, MIT) and
the improvement loop follows karpathy/autoresearch; both are rewritten here. No
project has used it yet.

Use part 1 whenever a speed, size, cost or accuracy number decides something.
Use part 2 when one number has to get better over many attempts.

## Part 1: before you believe a number

1. Write the claim first: what gets better, by how much, for which input. A
   claim written after the run fits whatever came out.
2. Name what limits the result: processor, disk, network, waiting, or the size
   of the input. If you cannot name it, profile before you compare.
3. Check that both sides do the same work and that it succeeds. A run that
   fails early looks fast, so count the errors.
4. Alternate the two sides, at least five runs each, on the same machine. Runs
   of one side followed by runs of the other also measure what else the
   computer was doing.
5. Report the median and the range of each side. When the ranges overlap,
   the result is "no difference shown".
6. Say what was measured and what was not: first run or later runs, elapsed
   time or processor time, which machine, which commit.

## Part 2: the improvement loop

Set these before the first attempt, in `.work/TASK.md`:

- the number, the command that prints it, and the direction that is better;
- the checks that must stay green whatever happens to the number;
- the files an attempt may change. The measuring command and its data are never
  among them;
- the budget: a number of attempts or a time limit.

Then, for each attempt:

1. Commit the current best on the task branch, so there is something to return
   to.
2. Make one change, with one sentence on why it should help.
3. Run the checks, then the measuring command as in part 1.
4. Keep the change if the checks are green and the gain is larger than the
   spread between runs. Otherwise undo it with `git restore` on the files it
   touched, after `git status` shows nothing else in them.
5. Log the attempt either way: the change, the number, kept or undone. Failed
   attempts belong in the log so that nobody repeats them.

Stop when the budget is used, when the target is met, or after five attempts in
a row without a gain. Then confirm the best version once on data the loop never
saw. A number that improves only on the data it was tuned on has not improved.

A loop that runs longer than one session follows `docs/procedures/longjob.md`.
