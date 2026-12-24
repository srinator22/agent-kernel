"""Operation register and the rules every operation runs under (inside a session's worker process).

An operation is a plain function marked with @op. The MCP server makes one tool from each, and batch, build,
sweep and jobs call the same functions, so the safety rules live in one place: run_op().
"""

import inspect as _inspect
import json
import os
import time
from dataclasses import dataclass, field
from typing import Any, Callable

from . import safety
from .safety import ToolError


@dataclass
class Op:
    name: str
    fn: Callable
    write: Any = False       # changes documents: needs unlock in the owner session. May be a function of the arguments
    guarded: bool = True     # run inside a transaction that is rolled back on a bad result
    public: bool = True      # offered as a tool of its own
    long: bool = False       # offered with a timeout argument
    private_only: bool = False


OPS: dict[str, Op] = {}


def op(write: Any = False, guarded: bool = True, public: bool = True, long: bool = False, private_only: bool = False):
    def mark(fn):
        OPS[fn.__name__] = Op(fn.__name__, fn, write, guarded and bool(write), public, long, private_only)
        return fn
    return mark


class Context:
    """State of this worker's one session. The module-level C is the only instance."""

    def __init__(self):
        self.name = ""
        self.kind = "private"        # private | owner
        self.app: Any = None         # dynamic COM object of the pinned Inventor
        self.inv: Any = None         # InventorConnection on that object
        self.pid = 0
        self.born = 0
        self.unlocked = False
        self.dir = ""                # working copies and detail files of this session
        self.ns: dict = {}           # variables of execute_python
        self.copies: dict[str, str] = {}   # working copy -> original
        self.depth = 0               # > 0 while an outer operation holds the transaction
        self.guard: dict = safety.parse_guard("")
        self.notes: list[str] = []   # short remarks added to the answer
        self.emit: Callable[[str], None] = lambda text: None

    def doc(self):
        d = self.app.ActiveDocument if self.app is not None else None
        if d is None:
            raise ToolError("no_document", "No document is open in this session. Use create_part or open_document.")
        return d

    def comp(self):
        return self.doc().ComponentDefinition

    def path(self, *parts: str) -> str:
        p = os.path.join(self.dir, *parts)
        os.makedirs(os.path.dirname(p), exist_ok=True)
        return p

    def detail(self, name: str, data) -> str:
        """Write a detail file and return its path."""
        p = self.path("out", f"{name}_{time.strftime('%H%M%S')}.json")
        with open(p, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=0, default=str)
        return p


C = Context()


def pieces(body) -> int:
    """Separate lumps of a body. Inventor joins a loose lump into the same body, so the body count alone misses it."""
    sh = body.FaceShells
    return sum(not sh.Item(i).IsVoid for i in range(1, sh.Count + 1))


def state(doc=None) -> dict | None:
    """{volume mm3, bodies (separate pieces), bad: {feature: status}} of a part; None for other documents or when it cannot be read."""
    try:
        doc = doc or C.app.ActiveDocument
        if doc is None or doc.DocumentType != 12290:
            return None
        comp = doc.ComponentDefinition
        bodies = comp.SurfaceBodies
        n, vol = 0, 0.0
        for i in range(1, bodies.Count + 1):
            b = bodies.Item(i)
            n += pieces(b)
            if b.IsSolid:
                vol += b.Volume(0.0001) * 1000
        bad = {}
        fs = comp.Features
        for i in range(1, fs.Count + 1):
            f = fs.Item(i)
            h = f.HealthStatus
            if h not in safety.HEALTHY:
                bad[f.Name] = h
        return {"volume": vol, "bodies": n, "bad": bad}
    except ToolError:
        raise
    except Exception as e:
        if is_gone(e):
            raise
        return None


# RPC errors that mean the Inventor process is no longer there
_GONE = {-2147023174, -2147417848, -2147023170, -2147023169, -2147220995}
_BUSY = {-2147418111, -2147417846}


def is_gone(e: BaseException) -> bool:
    return getattr(e, "hresult", None) in _GONE


def is_busy(e: BaseException) -> bool:
    return getattr(e, "hresult", None) in _BUSY


def describe(e: BaseException) -> str:
    """One line for a COM error: Inventor's own text when there is one."""
    info = getattr(e, "excepinfo", None)
    if hasattr(e, "hresult"):
        text = (info[2] if info and len(info) > 2 and info[2] else "") or getattr(e, "strerror", "") or ""
        return f"Inventor refused the call: {text.strip() or 'no text'} (0x{e.hresult & 0xFFFFFFFF:08X})"
    return f"{type(e).__name__}: {e}"


@dataclass
class _Txn:
    before: dict | None = None
    txn: Any = None
    ok: bool = field(default=False)


def _abort(t) -> bool:
    try:
        t.Abort()
        return True
    except Exception as e:
        if is_gone(e):
            raise
        return False


def guarded_call(label: str, fn: Callable, guard: dict, transact: bool = True):
    """Run fn; roll everything back when it fails or leaves a bad model (see safety.guard_reasons).

    transact=False (code that opens, saves or closes documents) only reports the reasons as notes.
    """
    app = C.app
    doc = app.ActiveDocument
    before = state(doc) if doc is not None else None
    txn = None
    if transact and doc is not None and doc.DocumentType in (12290, 12291):
        txn = app.TransactionManager.StartTransaction(doc, f"MCP {label}")
    try:
        result = fn()
    except BaseException as e:
        if txn is not None and not is_gone(e):
            rolled = _abort(txn)
            try:
                e.add_note("changes rolled back" if rolled else "ROLL BACK FAILED: check the model")
            except Exception:
                pass
        raise
    after = state(doc) if before is not None else None
    why = safety.guard_reasons(before, after, guard)
    if why and txn is not None:
        if not _abort(txn):
            raise ToolError("rollback_failed", "; ".join(why) + ". The roll back failed too: check the model.")
        shown = str(result).strip().splitlines()
        raise ToolError("rolled_back", "; ".join(why) + ". All changes of this call were undone."
                        + (f" Output was: {' / '.join(shown[-3:])[:300]}" if shown else ""))
    if txn is not None:
        txn.End()
    elif why:
        C.notes.append("WARNING, not rolled back: " + "; ".join(why))
    return result


def bind(o: Op, args: dict) -> dict:
    sig = _inspect.signature(o.fn)
    unknown = set(args) - set(sig.parameters)
    if unknown:
        raise ToolError("bad_input", f"{o.name} has no argument {sorted(unknown)}. It takes: {', '.join(sig.parameters)}")
    missing = [n for n, p in sig.parameters.items() if p.default is p.empty and n not in args]
    if missing:
        raise ToolError("bad_input", f"{o.name} needs {missing}")
    return args


def run_op(name: str, args: dict, guard: str = "", unlock: bool = False):
    """Run one operation under the session's rules."""
    o = OPS.get(name)
    if o is None:
        raise ToolError("bad_input", f"no operation '{name}'. Known: {', '.join(sorted(OPS))}")
    bind(o, args)
    if C.kind == "owner":
        if o.private_only:
            raise ToolError("read_only", f"{name} makes temporary documents and never runs in the owner's Inventor. "
                            "Open a copy in a private session.")
        if (o.write(args) if callable(o.write) else o.write) and not (unlock or C.unlocked):
            raise ToolError("read_only", f"{name} would change the owner's Inventor. {safety.UNLOCK_HINT}")
    if not o.guarded:
        return o.fn(**args)
    g = safety.parse_guard(guard)
    if args.get("operation") == "new":
        g["allow"].add("bodies")
    if g["off"] or C.depth:
        return o.fn(**args)
    C.depth += 1
    try:
        return guarded_call(name, lambda: o.fn(**args), g)
    finally:
        C.depth -= 1
