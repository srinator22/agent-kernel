"""MCP server for Autodesk Inventor: tool surface only.

Every operation in ops.py becomes a tool with the same arguments plus session, and unlock and guard when it changes
the model. The work runs in one worker process per session (manager.py, worker.py), so a hang or a crash of
Inventor cannot take this server down.
"""

import inspect
import json
import os
import sys
import threading
from functools import partial

import anyio
from mcp.server.fastmcp import FastMCP, Image

from . import apidocs, registry, safety
from .core import OPS
from .manager import Manager
from .safety import ToolError

INSTRUCTIONS = (
    "Parametric 3D modeling in Autodesk Inventor. All lengths in millimeters.\n"
    "Sessions: session(action='open') starts a private hidden Inventor (about 10 s; preferred; opens working copies). "
    "connect() attaches to the owner's visible Inventor, read-only until unlock=true. "
    "Leave session= out only while one session is open. Close private sessions when done.\n"
    "Every change runs in a transaction and is undone when it fails, a feature turns unhealthy or the body count changes. "
    "guard='max_dv=500 allow=bodies,unhealthy' limits the volume change (mm3) or accepts; guard='off' disables it.\n"
    "Save round trips: batch (many steps, one call), build (JSON to part), sweep (variants), job (run in background), "
    "summary (cached model overview), check_model, select (faces and edges by meaning), api_docs (real signatures: look up "
    "before you guess), execute_python for the rest. Answers are short; details go to a file whose path is given."
)

registry.load()
mcp = FastMCP("Autodesk Inventor", instructions=INSTRUCTIONS)
M = Manager()


def _text(r) -> str:
    return r if isinstance(r, str) else json.dumps(r, ensure_ascii=False, separators=(",", ":"), default=str)


async def _thread(fn, *a, **k):
    try:
        r = await anyio.to_thread.run_sync(partial(fn, *a, **k), abandon_on_cancel=True)
        if isinstance(r, dict) and "_image" in r:
            return [_text({k: v for k, v in r.items() if k != "_image"}), Image(path=r["_image"])]
        return _text(r)
    except ToolError as e:
        raise RuntimeError(f"[{e.kind}] {e}") from None


def _make_tool(o):
    """A tool with the operation's own signature and docstring, plus the shared arguments."""
    sig = inspect.signature(o.fn)
    own = set(sig.parameters)
    kw = inspect.Parameter.KEYWORD_ONLY
    extra = [inspect.Parameter("session", kw, default="", annotation=str)]
    if o.write and "unlock" not in own:
        extra.append(inspect.Parameter("unlock", kw, default=False, annotation=bool))
    if o.guarded and "guard" not in own:
        extra.append(inspect.Parameter("guard", kw, default="", annotation=str))
    if o.long:
        extra.append(inspect.Parameter("timeout_s", kw, default=0, annotation=float))
    added = {p.name for p in extra}

    async def tool(**kwargs):
        shared = {n: kwargs.pop(n) for n in list(kwargs) if n in added}
        return await _thread(M.call, shared.get("session", ""), o.name, kwargs, shared.get("timeout_s", 0),
                             shared.get("guard", ""), shared.get("unlock", False))

    tool.__name__ = o.name
    tool.__doc__ = o.fn.__doc__
    params = [p.replace(kind=kw) for p in sig.parameters.values()]
    tool.__signature__ = inspect.Signature(params + extra, return_annotation=str)
    tool.__annotations__ = {p.name: p.annotation for p in params + extra} | {"return": str}
    return tool


for _o in OPS.values():
    if _o.public:
        mcp.add_tool(_make_tool(_o), name=_o.name, description=inspect.cleandoc(_o.fn.__doc__ or ""),
                     structured_output=False)  # a structured copy would double every answer


# ---------- Sessions ----------

@mcp.tool(structured_output=False)
async def connect(visible: bool = True, pid: int = 0) -> str:
    """Attach to the owner's visible, running Inventor as session "owner" (read-only until unlocked).

    Never starts Inventor: use session(action="open") for a private hidden one.
    pid picks one when several are visible. visible is kept for old callers and has no effect.
    """
    def go():
        s = M.open("owner", "owner", pid)
        return f"Connected to the owner's Inventor {s.version}, pid {s.pid}, session 'owner', read-only."
    return await _thread(go)


@mcp.tool(structured_output=False)
async def session(action: str = "list", name: str = "", discard: bool = False, timeout_s: float = 0) -> str:
    """Manage Inventor sessions.

    list: all sessions with pid, state and documents.   open: start a private hidden Inventor (name optional).
    close: close its documents and quit it; unsaved work is kept as recovery copies unless discard=true.
    restart: end a hung or dead session and start it again clean.   wait: wait for a call that passed its time limit.
    unlock / lock: allow or refuse changes in the owner session. Unlock only when the owner agreed.
    """
    def go():
        if action == "list":
            return M.listing() or "no sessions"
        if action == "open":
            s = M.open(name)
            return f"Session '{s.name}' ready: private hidden Inventor {s.version}, pid {s.pid}. Working files in {s.cfg['dir']}"
        if action == "close":
            return M.close(name or M.pick("").name, discard)
        if action == "restart":
            s = M.restart(name or next(iter(M.sessions), ""))
            return f"Session '{s.name}' restarted, pid {s.pid}. Its earlier documents are closed."
        if action == "wait":
            return M.wait(name, timeout_s)
        if action in ("unlock", "lock"):
            s = M.pick(name or "owner")
            if s.kind != "owner":
                return f"session '{s.name}' is private and always writable"
            return M.call(s.name, "_unlock", {"on": action == "unlock"})
        raise ToolError("bad_input", "action must be list, open, close, restart, wait, unlock or lock")
    return await _thread(go)


@mcp.tool(structured_output=False)
async def reload_api(session: str = "") -> str:
    """Load edited operation modules from disk again without a restart. Keeps the Inventor of the session.
    New tools or changed arguments still need a server restart."""
    return await _thread(M.call, session, "_reload", {})


@mcp.tool(structured_output=False)
async def job(action: str = "status", id: str = "", op: str = "", args: dict | None = None, session: str = "",
              guard: str = "", unlock: bool = False, wait_s: float = 0) -> str:
    """Run a long operation in the background.

    start: op (any tool name of this server that works on a model, e.g. "sweep") and args; returns an id at once.
    status: state and progress (wait_s waits up to that long).   result: the answer.   list: all jobs.
    cancel: ends the job by restarting its session (its open documents are lost).
    """
    def go():
        if action == "start":
            if op not in OPS:
                raise ToolError("bad_input", f"no operation '{op}'. Known: {', '.join(sorted(OPS))}")
            j = M.job_start(session, op, args or {}, guard, unlock)
            return f"job {j['id']} started: {op} in session '{j['session']}'"
        if action == "list":
            return [M.job_view(i) for i in M.jobs] or "no jobs"
        if action == "status":
            return M.job_view(id, wait_s)
        if action == "result":
            v = M.job_view(id, wait_s)
            return v if v["state"] == "running" else M.jobs[id]["result"]
        if action == "cancel":
            v = M.job_view(id)
            if v["state"] != "running":
                return v
            s = M.restart(v["session"])
            return f"job {id} ended; session '{s.name}' restarted, pid {s.pid}"
        raise ToolError("bad_input", "action must be start, status, result, list or cancel")
    return await _thread(go)


# ---------- Block list, API trial, API docs (no session needed) ----------

@mcp.tool(structured_output=False)
async def blocklist(action: str = "list", name: str = "", reason: str = "", instead: str = "") -> str:
    """API members that must not be called, with reasons; checked before any code runs.
    add: name (member name), reason, instead (what to use). Entries are removed only by editing the file."""
    def go():
        if action == "add":
            import datetime
            safety.add_block(name, reason, instead, datetime.date.today().isoformat())
            return f"{name} blocked from now on (running sessions: also for code text, at run time after a restart)"
        return "\n".join(f"{e['name']}: {e['reason']}" + (f" Instead: {e['instead']}" if e.get("instead") else "") for e in safety.load_blocklist())
    return await _thread(go)


@mcp.tool(structured_output=False)
async def try_api(code: str, open_path: str = "", timeout_s: float = 120) -> str:
    """Try a new or doubtful API call in a throw-away hidden Inventor that is ended afterwards.

    open_path: a part to open as a copy first. Reports the output, or that Inventor died and the last members used.
    Takes about 15 s more than a plain call, but no other session is at risk. Blocked members stay blocked.
    """
    def go():
        safety.check_code(code)
        s = M.open(f"try{len(M.jobs)}_{threading.get_native_id()}")
        try:
            if open_path:
                M.call(s.name, "open_document", {"path": open_path})
            out = M.call(s.name, "execute_python", {"code": code, "guard": "off"}, timeout_s)
            return "SURVIVED\n" + out
        except ToolError as e:
            word = {"inventor_gone": "INVENTOR DIED", "timeout": "HUNG"}.get(e.kind, "SURVIVED, call failed")
            return f"{word}\n{e}"
        finally:
            M.close(s.name, True)
    return await _thread(go)


@mcp.tool(structured_output=False)
async def api_docs(query: str, max_count: int = 12, summaries: bool = True) -> str:
    """Search the Inventor API of the installed version: real signatures, enum values, one-line summaries.

    query: "Type.Member", "Type" (all members), an enum or enum value name, a number (finds the enum value), or words
    such as "extrude distance". Several queries: separate with ;  Needs no session.
    """
    def go():
        qs = [q for q in query.split(";") if q.strip()]
        return "\n\n".join(apidocs.search(q, max_count, summaries) for q in qs)
    return await _thread(go)


def _slim(s):
    """Drop the titles pydantic writes into every schema: they repeat the names and cost tokens."""
    if isinstance(s, dict):
        return {k: _slim(v) for k, v in s.items() if not (k == "title" and isinstance(v, str))}
    return [_slim(x) for x in s] if isinstance(s, list) else s


for _t in mcp._tool_manager._tools.values():
    _t.parameters = _slim(_t.parameters)


def main():
    ended = M.reap()
    if ended:
        print(f"ended private Inventor instances of an earlier server: {ended}", file=sys.stderr)
    try:
        mcp.run(transport="stdio")
    finally:
        M.close_all()
        sys.stderr.flush()
        os._exit(0)  # threads that still wait for a hung call must not keep the server alive


if __name__ == "__main__":
    main()
