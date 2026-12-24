---
name: writing-for-people
description: Use when writing, rewriting, shortening or reviewing any text another person will read - an email, message, comment, document, report, slide, caption, instruction sheet, supplier or client document, listing, product copy or README - or text an agent will follow (a skill, AGENTS.md, a prompt), or when the owner says a text sounds like AI, is too long, too wordy, confusing, or should sound like them.
---

# Writing for people

Good text tells one reader something particular, in words they already know, and was checked before it was sent. Text sounds machine-made when nobody decided what it had to say. Swapping suspicious words does not repair that; deciding does.

Two ways to fail, one cause. Padded text makes the reader dig. Clipped text makes the reader guess. Both were written without the reader in mind. The test for both: **could this reader act on it without asking anything back?**

## Steps

1. **Reader.** Name them. What do they already know, and what should they do or know afterwards?
2. **Point.** Say it in one sentence. That sentence, or a close copy, opens the text.
3. **Facts.** List the particulars only we have: numbers with units, names, dates, reasons. Mark each one checked, assumed or unknown. An unknown is written as unknown or asked about.
4. **Draft** from the recipe for this kind of text in [kinds.md](kinds.md). Open that file every time; the recipes differ on purpose. If the owner sends it under their own name, use the recipe "The owner is the sender".
5. **Rewrite.** Go sentence by sentence and do most of the work by replacing, less by deleting:
   - It could be about any other product, project or person: put in the particular, or drop it.
   - It holds a word this reader would have to look up or ask about: use the everyday word. A definition beside a hard word helps less than an easy word.
   - It names something not introduced yet: introduce it, or say what it is.
   - A clause splits the subject from its verb: give it its own sentence.
6. **Compare with the source,** claim by claim. Nothing added, nothing the reader needs lost, nothing made stronger, weaker or vaguer, no opinion smoothed into neutral. A guess of yours goes beside the draft, not into it. Do this even when the job was only to fix grammar.
7. **Check.** Run `python -I check.py --kind <kind> <file>` with the `check.py` that sits in this skill's folder, and look at every hit. A hit means look, and a clean run proves nothing. `--words <file>` adds the project's own shorthand, one term per line. Then read the text once as the reader.

Show the owner the text itself, ready to use. Beside it, in a few short lines and only when there is something: a fact in their notes that looks wrong, a gap they must fill, a promise the text makes that someone still has to keep.

## Always

- Plain hyphens. No long dashes.
- One name for each thing from start to end.
- A calculation or simulation is called that. "Test" means something physical happened.
- Describe what is. History belongs in a change sheet, which compares with the last version the reader received.
- Lists hold real lists, headings divide long texts, bold marks the one thing that must not be missed.
- Thanks, praise, apologies and bad news come from the owner. Tidy what they gave, even if it is one plain sentence, and ask beside it for the one detail that would make it theirs. Never make up the feeling or the detail.
- Leave out invented slang, typos and small talk meant to seem human. Being particular and honest is what reads as human.

A project preference in `docs/preferences/` beats this file.

## How this skill improves

The feedback hook collects the owner's remarks on a text. The dream proposes exact edits to these files from those remarks, and the owner approves each one by number (`docs/procedures/dream.md`).
