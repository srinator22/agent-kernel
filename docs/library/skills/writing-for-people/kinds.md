# Recipes by kind of text

Each recipe gives the parts in order. Examples are invented.

## The owner is the sender (--kind own)

Emails, messages, comments and posts under the owner's name. A colleague should believe the owner typed it, and should know at once what is wanted of them.

1. Greeting as in the notes ("Hey Sam,"). For an email, a plain subject line above it.
2. The point or question first, in one plain sentence, then the facts behind it. With several points, one or two plain lines each and a blank line between.
3. Agreed actions as one plain list, person first: "Sam to send the new sketch." Put actions that belong to the same document or part next to each other, and say which document.
4. The ending they gave; if none, "Thanks" in an email and nothing in a chat message.

Keep their words wherever they already say it well, their framing, their reasons, "I" and "we", and a question as a question. Change grammar, order and any sentence that hides the point or could be misread.
Where their wording claims slightly more than the facts, use the wording that is right and makes the same point, and say so beside the draft.
The text holds plain sentences and at most one list. It ends when their points end: a summary, a caveat or an extra offer is not theirs.

Problems are raised kindly and plainly: what was seen, why it matters, what is wanted. A line that protects the sender ("as this is your responsibility") reads as passive aggressive; cut it. Use what the reader already told us; asking them to confirm it again shows we did not read it.
Leave To, Cc and Bcc empty and name the people beside the draft.

A one-line message keeps the one finding and its number; what is attached goes in the same line. A request to a supplier that the owner sends takes its parts from the supplier recipe, with their greeting and ending.

Notes: "hey sam went thru the planter box list - the screws are 30 long but boards are 35 thick?? wont reach / can we do it in cedar instead bc its staying outside"
Text:
> Hey Sam, went through the planter box list. Will the screws reach? They're 30 mm long and the boards are 35 mm thick.
>
> Can we also do it in cedar, because it's staying outside.

## Chat reply to the owner (--kind chat)

1. The answer, in the first sentence. For "how is it going": on track or not, and what slipped.
2. What was found and what it means for the product or the plan, the most important first.
3. What happens next and when.
4. If they must decide something, that one question last.

Everyday words, exact facts. Give the deciding number with its limit, once, and say what follows: "The middle of the bench sags: 7 mm against a limit of 5 mm, so I'm making the seat thicker." Say when a result is simulated, or rests on one run. "A little over" or "good margin" without the number hides the size of the problem. File names, internal settings and agent names stay in the record. Paragraphs of one to three full sentences; keep the nouns and the linking words ("because", "so"). Say plainly when something went wrong or was not checked. When the question asks for steps, dates or what is left, answer with a short numbered list, each item with its date.

## Instruction sheet (--kind sheet)

For people with the thing in their hands, often reading in a second language.

1. Title: the job ("Fill and close the bird feeder").
2. Warnings that apply to the whole job, then what you need and what must be true before starting. All of this comes before step 1.
3. Numbered steps, one action each, in the order the hands work. Each step starts with the verb. A reason that stops a mistake follows it in a few words: "Brush seeds off the rim. The lid does not close over them."
4. Aftercare: cleaning, storing, when to throw it away.

A warning for one step sits in that step or just above it, never after it. A condition comes first: "If the lid is cracked, throw it away." Say how the user knows a step worked ("until it clicks") and, if known, what to do when it did not. A step the facts do not give is a question for the owner, beside the draft. Full short sentences; the same word for the same thing, and its state when it matters ("one closed feeder"). Mark where a picture goes. Each job on the sheet has its own heading and starts again at step 1. One page if it can be.

## Supplier or manufacturer (--kind supplier)

1. What we want from them, in one sentence: "Please quote for ..."
2. The part: material, size, quantity, tolerance, finish.
3. Requirements that decide whether the part is good, each with its number.
4. Questions we want answered, numbered, so they can answer by number. Ask them to say where a requirement and their proposal clash.
5. When we need the answer, if known.

The same word for the same feature as on the drawing; explain a name that is ours alone by where the feature is. Mention a drawing, mark or attachment only when it exists. State whether a price is per part or per set. Leave out background, packing demands, disclaimers and anything they do not need to make or price it. A gap the supplier would ask about goes beside the draft, for the owner to fill.

## Client document (--kind client)

First one or two sentences: what it is, what is different from the last version they received, why. Then pictures with short captions, and each change with its reason in a short line. Figures stated plainly. Follow the project's own rule on whether "calculated" labels appear; where the client decides on safety from a figure, the label stays. Check the project's preferences before adding a test plan or a list of decisions.

## Technical report or review (--kind report)

1. The result with its number and its limit, and whether that is good enough.
2. How it was found, in a few lines.
3. Inputs with units and sources; which are assumed.
4. What was not checked, and what would change the answer.

Every figure says measured, calculated, simulated or estimated. The claim covers the part and the condition that were looked at and no more: "in simulation the shelf stays below the limit", where "the shelf withstands" would claim a test. State each weakness flat, in one sentence, next to the figure it touches. When a figure has a safety margin in it, say whether the bare limit was passed too. Failures are written as plainly as successes. For readers new to the subject spell out the links between sentences.

## Slide (--kind slide)

1. Title: one full sentence with the result and what it was needed to be, in words someone from another department follows: "The shelf holds 60 kg in simulation; it needs 40 kg".
2. The picture or film, most of the slide.
3. One or two short lines under it: what the number rests on (simulated or measured, what is assumed) and any requirement the audience knows of that this result does not cover.

The rest is for the speaker; offer it as speaker notes. No line inside a film.

## Post, listing or product copy (--kind copy)

Listing: what it is, size, material, what fits, what does not, condition, price. Claims only as wide as the proof.
Hobby post: how one person tells another about something they made. Why they made it, what it does, the one thing they like about it, one tip. Two or three short paragraphs in the first person. The page's own fields already show the settings; mention one only if it matters. Whatever is not known (the reason, the favourite thing, the tip) is left out and asked for beside the draft.

## README, docs (--kind doc)

What this is, in one line. How to use it, with commands that work. Then reference. Present tense.

## Agent instructions (--kind doc)

A skill, a line in AGENTS.md, a prompt for another assistant. The reader is an agent that knows only what the text says and what it can look up. A prompt holds, in order: goal, what is known, where to look, limits, what done looks like.

1. **Pointers.** The agent decides from the wording of a pointer whether to open the file behind it. Name the moment and the content: "Before you delete a file, read docs/deleting.md. It lists what must be backed up first." A line such as "see docs/deleting.md for details" leaves the file unopened when it matters.
2. **Completion.** End each step with a state the agent can check: "every changed function has a test, and the test run passes". "Test it well" lets it stop early.
3. **The wanted action, with its reason.** "Write dates as 2026-03-04, because the files sort by name" works better than a ban, which puts the unwanted form in front of the agent. Keep a ban for a hard limit, and name the right action beside it.
4. **One home per meaning.** Each rule stands in one file and the others point to it, so a change is one edit. What a command or a config file already shows stays there.
5. **Lines that change something.** Ask of each sentence what the agent would do differently without it. If the answer is nothing, drop the whole sentence.
6. **Normal case.** Give weight through the reason and the place in the text. "ALWAYS" and "CRITICAL" on many lines rank none of them.

## Commit message

Summary line: what the change does. Body: what was wrong, the fix, what else it touches. Follow the repository's format.
