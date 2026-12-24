# Skill evaluation - does the new wording work better than the old one?

Adopt by copying this file to `docs/procedures/skill-eval.md`. Origin: new,
from published advice on tuning prompts against test cases and from the skill
evaluation contract in garrytan/gstack (MIT). No project has used it yet.

Use it before keeping a change to what a skill tells the agent to do. A typo,
a broken link or a renamed file needs no evaluation. A new pattern in a checker
script needs an ordinary unit test instead: one text it must flag, one it must
leave alone.

## Why

An edit written after one complaint fixes that complaint and can quietly spoil
the cases that worked. Reading the new wording does not show this. Running it
does.

## Steps

1. Write the cases before the edit. Two or three short requests for each kind
   of work the change touches, phrased as a person would ask. Invent them: the
   owner's real messages stay in `.work/`. For each, write down what a good
   answer must contain and what it must not.
2. Hold back at least one case per kind. Whoever edits the skill does not see
   it.
3. Run each case three ways, in fresh contexts: the old skill, the new skill,
   and no skill. Use the same model and effort for all three. Run each three
   times if the result decides something costly; once is enough for a small
   wording change.
4. Judge blind. Shuffle the answers and remove anything that says which skill
   made them. A fresh agent marks each against the list from step 1, then picks
   the better of old and new. It may say there is no difference.
5. Decide:
   - keep the edit when it fixes the case it was written for, the held-back
     cases are no worse, and nothing that passed now fails;
   - drop it otherwise, and note why in the proposal so it is not tried again;
   - when no skill does as well as the new one, propose removing those lines.
6. Record one line in the Progress log of `.work/TASK.md`: the date, the skill,
   the number of cases, how many each version passed, and the decision.

## Limits

Two or three cases find a clear step backwards. They cannot prove a small
improvement, so do not report one. For writing, the owner's own judgment of two
unlabelled versions is worth more than the agent judge; ask when the change
alters how all of the owner's text will sound.
