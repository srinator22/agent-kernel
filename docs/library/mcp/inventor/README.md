# inventor-mcp

> This is a changed copy of the upstream project. See [ORIGIN.md](ORIGIN.md) for the upstream, the changes,
> how to install this copy and what is not proven. The clone address below gives upstream without the changes.

**MCP server for parametric 3D modeling in Autodesk Inventor — drive Inventor with Claude (or any MCP client) in natural language.**

Build real parametric parts — flanges, shafts, nuts, brackets, sheet-metal enclosures — by talking to an AI assistant. The server wraps Inventor's COM API with high-level, millimeter-based tools and ships with battle-tested knowledge of Inventor 2026 API quirks that aren't documented anywhere else.

```
You:    "Build a DIN 934 M16 hex nut with proper conical chamfers"
Claude: creates sketch → hexagon → extrude → tapped M16×2 hole →
        revolve-cut chamfers → done. Fully parametric, dimensioned sketches.
```

## Features

- **Sessions**: `session(action="open")` starts a private hidden Inventor that works on copies; `connect()` attaches to your visible one, read-only
  until unlocked. Each session runs in its own process, so a hang or crash of Inventor cannot take the server down.
- **Safe changes**: every change runs in a transaction and is undone when it fails, makes a feature unhealthy or splits the part. A block list stops
  API calls known to crash Inventor or to open windows.
- **check_model, compare_models, clash**: small faces, thin strips, sharp inside edges, creases, draft, undercuts, wall thickness, changed faces, overlap and gaps.
- **picture**: named views, cut views, marked findings, close-ups, before and after at one camera.
- **select, name_items**: edges and faces by feature, shape, position or a stored name that survives edits.
- **export_checked**: STEP, STL, PDF, DWG, DXF with a version in the name, never overwritten, read back and compared.
- **batch, build, sweep, job, summary, api_docs**: many steps in one call, parts from JSON, variants, background work, cached overview, real API signatures.
- **Modeling tools**: sketches, extrude, revolve, holes, fillets, chamfers, patterns, sheet metal, parameters.
- **`execute_python`** for everything else.

## Requirements

- Windows with **Autodesk Inventor** (developed and tested on Inventor 2026; older versions may need enum adjustments — see [docs/inventor-api-notes.md](docs/inventor-api-notes.md))
- **Python 3.12+**
- `pip install "mcp[cli]" pywin32 numpy scipy pillow`

## Installation

1. Clone this repository:
   ```
   git clone https://github.com/NeonGlay/inventor-mcp.git
   ```

2. Install dependencies:
   ```
   pip install "mcp[cli]" pywin32 numpy scipy pillow
   ```

3. Register the server with your MCP client. For Claude Code, add to `.mcp.json` in your project root (see `.mcp.json.example`):
   ```json
   {
     "mcpServers": {
       "inventor": {
         "command": "python",
         "args": ["-m", "src.server"],
         "cwd": "C:/path/to/inventor-mcp"
       }
     }
   }
   ```

4. Ask your AI assistant to build something. It opens its own hidden Inventor; start Inventor yourself only to let it look at your open model.

> **Do NOT use `win32com.client.gencache.EnsureDispatch`** in your own scripts against the same Python install — the generated `gen_py` cache breaks `GetActiveObject`. If it happens: delete `%LOCALAPPDATA%\Temp\gen_py`. See the API notes for the full story.

## Skills (optional, recommended)

The `skills/` directory contains two [Agent Skills](https://code.claude.com/docs/en/skills) that teach Claude the workflow and the Inventor 2026 API quirks:

- **inventor-modeling** — core patterns: units, sketch discipline, hole placement, sheet metal, diagnostic verification, common failure modes
- **inventor-din-parts** — parametric recipes for DIN/ISO standard parts (hex nuts DIN 934, bolts DIN 933, washers DIN 125, flanges DIN 2573) with dimension tables

Install by copying into your skills directory:
```
cp -r skills/inventor-modeling ~/.claude/skills/
cp -r skills/inventor-din-parts ~/.claude/skills/
```

## Why this exists

Inventor's COM API documentation is wrong or silent about many things in recent versions. This project encodes empirically verified knowledge:

- Correct Inventor 2026 enum values (`kPartDocumentObject = 12290`, dimension orientation `19201/19202/19203`, …)
- `ChamferFeatures.AddUsingDistance(EdgeCollection, d)` — the 2026 replacement for the removed `CreateChamferDefinition`
- Sheet-metal `FlangeDefinition`: the Distance argument is **silently ignored**; the real height is set via `feature.Definition.HeightExtent.Distance.Expression` (and the angle is in radians — pass `90` and you get 5156°)
- `CreateLinearPlacementDefinition` requires a `BiasPoint` argument that dynamic dispatch won't tell you about
- Edge indices renumber after every feature; fillets shift adjacent edges
- …and more in [docs/inventor-api-notes.md](docs/inventor-api-notes.md)

## Architecture

```
src/server.py        FastMCP server — tool definitions (stdio transport)
src/inventor_api.py  InventorConnection — COM wrapper, all geometry logic (mm units)
skills/              Agent Skills for Claude
docs/                Hard-won API knowledge
```

## Contributing

Contributions welcome! Especially valuable:
- Testing on Inventor 2024/2025 (enum values may differ — please report)
- Assembly (IAM) and drawing (IDW) support
- More DIN/ISO part recipes
- Bug reports with the exact COM error and Inventor version

## License

MIT — see [LICENSE](LICENSE).
