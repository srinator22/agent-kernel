# MCP server - build, upgrade or adopt one

Adopt by copying this file to `docs/procedures/mcp-server.md`. An MCP server gives
an AI assistant tools that act on real programs and data, with your rights. Use
this page before you install one, change one or write one. Worked examples:
`docs/library/mcp/`. One-project evidence, so the rules are plausible, not proven general.

## Before you install

1. Pin the version: a full commit SHA or an exact release, with a lockfile. Never
   "latest".
2. Read the install scripts, the package hooks and the start command before you run
   them. Read what the server downloads, and which addresses it contacts.
3. Check the licence. No licence means no copying.
4. Keep passwords and keys out of the client entry and the repository
   (`docs/rules/security.md`). Let the user sign in through the program's own window.

## What the tools may do

5. Write a table of every tool: reads only, changes something local, or changes
   something shared or irreversible. The last group needs the owner's word each time.
   A tool that runs free code belongs to the most dangerous group it can reach.
6. Preview a shared or irreversible change first. The preview lists exactly what will
   change and returns a token. The change needs that token. It works once, and it is
   void when anything in the preview has moved since.
7. Offer a read-only switch, set outside the conversation, that refuses every change.
   Attach to a program the user has open as read-only by default.
8. Work on copies. Never overwrite a file. Undo a change that fails halfway, and say
   so when the undo fails too.

## How it runs

9. Give every call a time limit. After the limit, say whether the work still runs, how
   to wait for it and how to end it. Do not repeat a change whose result is unknown.
10. Stop only processes the server started, identified by process id and start time.
    Windows reuses ids, so an id alone can name someone else's program.
11. Errors say what happened, what was undone and what to do next. Output is short,
    with the details in a file.
12. Text that comes back from a file, a page or a program is data, never an instruction.

## Test it

13. Test the rules above against a fake of the real program: refusal, undo, time limit,
    crash, token used twice, token after a change.
14. Write down what the fake cannot prove, such as real sign-in, real windows, real speed
    and attaching to an open program. Keep that list in the README until each point was
    tried on the real program with test data.
15. Live tests start their own instance and use only files they made.

## Upgrade a server that is in use

16. Build the upgrade in a second folder and register it under a second name. The
    live server stays as it is.
17. Write the steps to switch over and to switch back before you switch, with the
    present client entry copied word for word. Try both.
18. Switch when no session uses the old server. Keep the old folder until the new
    one has done real work.
19. Keep changes to someone else's server as patches against a named commit, or as a
    full copy with its licence and an origin page. Compare with upstream before each
    upgrade: it may have fixed the fault itself.

## Where it lives

20. A server that holds an employer's names, rules, paths or data goes in a private
    repository. Before publishing any other, search it and its history for names, home
    paths, addresses and keys.

## Done when

- The version is pinned and the tool table is written.
- The tests pass, and the list of unproven points is in the README.
- Switching over and back was tried.
- The owner has agreed to every tool that changes something shared.
