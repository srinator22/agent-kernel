# Two patches for the KiCad MCP server

**Unfinished.** The patches work on the older upstream commit named below. The second
one still has to be ported to the newest upstream, the patched server has not been
built from this copy, and neither patch has been offered upstream.

These patches fix three faults in an MCP server that lets an AI assistant work in
KiCad. The server itself is not in this folder.

- Upstream: https://github.com/mixelpixx/KiCAD-MCP-Server, MIT licence ([LICENSE](LICENSE)).
- Base: upstream commit `cbb59a6203997f5e916be7e0480d63fe5519134a`.

| Patch | What it does |
|---|---|
| `0001-use-only-the-running-kicad-python-paths.patch` | On Windows with two KiCad versions, the server loads the Python packages of the KiCad it runs under. Before, the other version could be loaded instead. |
| `0002-project-relative-library-paths-and-multi-unit-symbols.patch` | A library registered for a project is stored relative to the project (`${KIPRJMOD}/...`), so the project can be moved or cloned. In `create_symbol`, a pin can name its unit, so one symbol can have several units. Adds two test files and one expected output. |

## Apply

Work in a fresh clone, not in the folder of a server that is in use. Replace
`<patches>` with the absolute path of this folder.

```
git clone https://github.com/mixelpixx/KiCAD-MCP-Server.git
cd KiCAD-MCP-Server
git checkout cbb59a6203997f5e916be7e0480d63fe5519134a
git apply --check <patches>/0001-use-only-the-running-kicad-python-paths.patch
git apply <patches>/0001-use-only-the-running-kicad-python-paths.patch
git apply --check <patches>/0002-project-relative-library-paths-and-multi-unit-symbols.patch
git apply <patches>/0002-project-relative-library-paths-and-multi-unit-symbols.patch
```

Then install and build as upstream's README says. The second patch changes a
TypeScript file, so the build is needed.

Checked on 2026-12-25: both patches apply to a fresh clone at the base commit.

## Newer upstream versions

Compared with upstream main at `d58f6af` (2026-12-24), by reading its code:

| Change | In upstream main? | Use there |
|---|---|---|
| Packages of the running KiCad only | No, on Windows it still adds every KiCad it finds, newest first | The first patch applies (`git apply --check` passes) |
| Project-relative library paths | Yes, for a library inside the project folder. A library beside the project folder still gets an absolute path; the patch makes it `${KIPRJMOD}/../...` | Prefer upstream's version |
| Several units in `create_symbol` | No, every pin goes to unit 1 | The second patch does not apply and must be ported by hand |

Check this again before you use a later version.
