# Origin, installation and limits of this copy

This is a changed copy of an MCP server that lets an AI assistant build and check
parts in Autodesk Inventor. It runs on Windows only and needs an installed Inventor.

- Upstream: https://github.com/NeonGlay/inventor-mcp, MIT licence, archived by its author.
- Base: upstream commit `3809700`. The changes were made up to 2026-12-22.
- Licence: upstream's [LICENSE](LICENSE) and copyright notice apply to the whole folder.

`README.md`, `docs/`, `skills/`, `llms-install.md` and `assets/` come from upstream.
`llms-install.md` and parts of the skills still describe upstream: there, `connect`
could start Inventor, and here it cannot. Where they differ, this page is right.

## What the upgrade adds

- **Sessions.** Each session has its own process and its own hidden Inventor, which
  works on copies of files. A hang or crash of Inventor does not stop the server.
  `connect` attaches to the Inventor already on screen and is read-only until unlocked.
- **Undo on a bad result.** A change runs in a transaction. It is undone when it
  fails, makes a feature unhealthy or changes the number of separate pieces.
- **Limits.** A time limit per call, a list of API calls that must not run, and a
  watch that hides and reports any window of a hidden Inventor.
- **Only its own processes.** The server ends a process only when both its id and
  its start time match one it started.
- **Checks and pictures.** `check_model`, `compare_models`, `clash`, `picture`.
- **Selection by meaning.** `select` and `name_items` instead of edge numbers.
- **Checked export.** `export_checked` never overwrites. It reads STEP and STL files
  back and compares them with the model, and for a drawing PDF it compares the page count.
- **Fewer calls.** `batch`, `build`, `sweep`, `job`, `summary`, `api_docs`, `try_api`.

New dependencies: numpy (mesh checks), scipy (nearest-point search), pillow
(marked pictures), pytest (tests only). `uv.lock` pins every version.

## Changes to tools that existed before

| Tool | Now |
|---|---|
| `connect` | attaches to the visible Inventor only, read-only; it never starts one |
| every tool that changes a model | needs `unlock=true` in the visible Inventor; is undone on a bad result |
| `execute_python` | checked against the block list; changes before an error are undone (`guard="off"` keeps them) |
| `save_document` with a new path, `export_document` | refuse to overwrite an existing file |
| all tools | `session=` may be left out only while one session is open |

## Install beside a server you already use

Copy this folder out of the repository first, to a folder that stays. `uv` creates
its environment inside the folder it runs from. Replace `<new>` with that folder
and `<old>` with the folder of the server you use today. The commands are for Claude Code.

1. Read `pyproject.toml` and `uv.lock`, then install: `uv sync --frozen --directory <new>`
2. Run the tests that need no Inventor (about 1 minute): `uv run --directory <new> pytest`
3. Add it under a second name:
   `claude mcp add --scope user inventor-next -- uv run --directory <new> python -m src.server`
4. Start a new session and call `session(action="open")` on the `inventor-next` tools.
   It answers with the process id of a hidden Inventor after about 10 seconds.

To remove it again: `claude mcp remove --scope user inventor-next`

## Switch over

1. Write down the present entry: `claude mcp get inventor`
2. Finish work that uses the old server and close the sessions that use it.
3. `claude mcp remove --scope user inventor`
4. `claude mcp add --scope user inventor -- uv run --directory <new> python -m src.server`
5. Start a new session and call `session(action="list")`. It answers "no sessions".

## Switch back

1. `claude mcp remove --scope user inventor`
2. Add the entry you wrote down. For the upstream server started with uv:
   `claude mcp add --scope user inventor -- uv run --directory <old> python -m src.server`
3. Start a new session. The old folder was never changed.

## Settings

Environment variables of the server, all optional.

| Name | Default | Meaning |
|---|---|---|
| `INVENTOR_MCP_HOME` | `%LOCALAPPDATA%/inventor-mcp` | working copies, detail files, pictures, caches, your own block list |
| `INVENTOR_MCP_TIMEOUT_S` | 120 | time limit of one call, in seconds |
| `INVENTOR_MCP_START_S` | 300 | time limit for starting an Inventor, in seconds |
| `INVENTOR_MCP_IDLE_S` | 1800 | a hidden Inventor without calls closes after this many seconds |
| `INVENTOR_MCP_MAX_PRIVATE` | 3 | hidden Inventors at the same time |
| `INVENTOR_MCP_CPU_CORES` | 0 (no limit) | cores for each hidden Inventor, at least 2 when set |
| `INVENTOR_MCP_KEEP_VAULT` | 0 | 1 keeps Autodesk's Vault add-in loaded in hidden sessions |
| `INVENTOR_BIN` | newest found | Inventor's `Bin` folder, for `api_docs` |

## What was tested

- 70 tests use a fake Inventor or none. They passed on this copy on 2026-12-25
  (Python 3.13, versions from `uv.lock`).
- 11 tests drive one hidden Inventor (`uv run --directory <new> pytest -m live`, about
  2 minutes). They last passed with Inventor 2027 on 2026-12-22, before the copy was
  made. They were not run on the copy.

## What is not proven

- **Attaching to the Inventor on your screen was tested only with a fake.** Try the
  first `connect` on a test part, before real work.
- A real crash of Inventor was never provoked. The recovery was tested with the fake.
- `clash` between parts of an open assembly was written but never tested.
- The checks were tried on small blocks of up to 14 faces. Time and results on a part
  with thousands of faces are unknown.
- For DWG and DXF exports only the file type is checked, not the drawing.
- Only Inventor 2027 was used for the live tests. Upstream was written for 2026.

## Known limits

- With several Inventors running, Windows hands out only the one that registered
  first. If that is a hidden one, `connect` says so and takes no other.
- Reading a STEP file back took about 13 seconds. Use `job` for many exports.
- `execute_python` runs with your rights. The block list and the read-only view stop
  mistakes, not a determined attacker.

## Changed for this copy

Two working notes were left out. Their useful parts are on this page. A pointer to this page was added under
the title of `README.md`. An example part name in `tests/test_building.py` was
replaced on three lines. Line endings are LF. No code under `src/` was changed.
