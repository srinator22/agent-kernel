"""Safety rules that need no Inventor: block list, read-only view of COM objects, change guard.

Inputs: Python source, COM members by name, before and after states of a part. Outputs: errors with a
kind the AI can act on. These rules stop mistakes, not a determined attacker: execute_python runs with the
rights of this user.
"""

import ast
import json
import os
import re
from collections import deque

CONFIG = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "config", "blocklist.json")


class ToolError(Exception):
    """An error with a short machine-readable kind."""

    def __init__(self, kind: str, message: str):
        super().__init__(message)
        self.kind = kind


# ---------- Block list ----------

def _user_blocklist() -> str:
    return os.path.join(home(), "blocklist.json")


def home() -> str:
    """Folder for working copies, detail files, instance register and caches."""
    p = os.environ.get("INVENTOR_MCP_HOME") or os.path.join(
        os.environ.get("LOCALAPPDATA", os.path.expanduser("~")), "inventor-mcp")
    os.makedirs(p, exist_ok=True)
    return p


def load_blocklist() -> list[dict]:
    out = []
    for path in (CONFIG, _user_blocklist()):
        if os.path.exists(path):
            with open(path, encoding="utf-8") as f:
                out += json.load(f)
    return out


def add_block(name: str, reason: str, instead: str = "", since: str = "") -> dict:
    """Add an entry to the user's own block list. Entries are removed only by editing the file."""
    if not re.fullmatch(r"[A-Za-z_]\w{3,}", name):
        raise ToolError("bad_input", f"'{name}' is not an API member name")
    if len(reason) < 10:
        raise ToolError("bad_input", "give a reason of at least 10 characters")
    path = _user_blocklist()
    items = []
    if os.path.exists(path):
        with open(path, encoding="utf-8") as f:
            items = json.load(f)
    entry = {"name": name, "reason": reason, "instead": instead, "since": since}
    items = [i for i in items if i["name"].lower() != name.lower()] + [entry]
    with open(path, "w", encoding="utf-8") as f:
        json.dump(items, f, indent=1)
    return entry


def blocked(name: str, entries: list[dict]) -> dict | None:
    # COM member names are not case sensitive
    n = name.lower()
    return next((e for e in entries if e["name"].lower() == n), None)


def _refuse(e: dict, where: str) -> ToolError:
    tip = f" Use instead: {e['instead']}" if e.get("instead") else ""
    return ToolError("blocked", f"{e['name']} is on the block list ({where}): {e['reason']}{tip} Nothing was run.")


def check_code(code: str, entries: list[dict] | None = None) -> None:
    """Refuse code that names a blocked member as attribute, name or text. Syntax errors are left to the run."""
    entries = load_blocklist() if entries is None else entries
    try:
        tree = ast.parse(code)
    except SyntaxError:
        return
    for node in ast.walk(tree):
        names = []
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr.lower() == "saveas" and node.args:
            text = " ".join(str(c.value).lower() for c in ast.walk(node.args[0]) if isinstance(c, ast.Constant))
            if ".dwg" in text or ".dxf" in text:
                raise ToolError("blocked", f"line {node.lineno}: SaveAs to DWG or DXF opened an options window that blocked Inventor on 2026-12-22. "
                                "Use export_checked. Nothing was run.")
        if isinstance(node, ast.Attribute):
            names = [node.attr]
        elif isinstance(node, ast.Name):
            names = [node.id]
        elif isinstance(node, ast.alias):
            names = node.name.split(".") + [node.asname or ""]
        elif isinstance(node, ast.Constant) and isinstance(node.value, str):
            # whole-word search, so getattr(x, "Name") and exec("x.Name()") are caught
            low = node.value.lower()
            names = [e["name"] for e in entries if re.search(rf"\b{re.escape(e['name'].lower())}\b", low)]
        for n in names:
            hit = blocked(n, entries)
            if hit:
                raise _refuse(hit, f"line {getattr(node, 'lineno', '?')}")


_READONLY_IMPORTS = {"win32com", "pythoncom", "comtypes", "ctypes", "win32api", "subprocess", "pywintypes"}


def check_readonly_code(code: str) -> None:
    """In a read-only session, refuse imports that would go round the read-only view."""
    try:
        tree = ast.parse(code)
    except SyntaxError:
        return
    for node in ast.walk(tree):
        mods = []
        if isinstance(node, ast.Import):
            mods = [a.name for a in node.names]
        elif isinstance(node, ast.ImportFrom):
            mods = [node.module or ""]
        elif isinstance(node, ast.Attribute) and node.attr in ("_oleobj_", "_obj_", "_ro_target"):
            raise ToolError("read_only", f"line {node.lineno}: {node.attr} goes round the read-only view. {UNLOCK_HINT}")
        for m in mods:
            if m.split(".")[0] in _READONLY_IMPORTS:
                raise ToolError("read_only", f"line {node.lineno}: import {m} is refused in a read-only session. {UNLOCK_HINT}")


# ---------- Runtime guard on dynamic COM calls ----------

recent: deque = deque(maxlen=12)  # last COM member names, named in the report when Inventor dies


def install_runtime_guard() -> None:
    """Check every dynamic COM member name against the block list just before it is used.

    Catches names built at run time and names in files the code imports, which the source check cannot see.
    """
    from win32com.client import dynamic

    if getattr(dynamic.CDispatch, "_mcp_guard", False):
        return
    entries = load_blocklist()
    bad = {e["name"].lower(): e for e in entries}
    original = dynamic.CDispatch.__getattr__

    def guarded(self, attr):
        if attr[:1] != "_":
            recent.append(attr)
            hit = bad.get(attr.lower())
            if hit:
                raise _refuse(hit, "at run time")
        return original(self, attr)

    dynamic.CDispatch.__getattr__ = guarded
    dynamic.CDispatch._mcp_guard = True


# ---------- Read-only view ----------

UNLOCK_HINT = "Pass unlock=true for one call, or session(action='unlock') for the session, only if the owner agreed."

_WRITER = re.compile(
    r"^(Add|Delete|Set[A-Z]|Save|Close|Quit|Update|Rebuild|Remove|Move|Suppress|Unsuppress|Replace|Edit|ExitEdit|Undo|Redo|"
    r"StartTransaction|StartGlobal|Commit|Abort|End$|Open|Activate|Import|Export|Promote|Demote|Reorder|Break|Unlink|Execute|"
    r"Put|Copy[A-Z]|Paste|Cut$|Convert|Migrate|Publish|Insert|Clear|Combine|Merge|Solve|Rename|Lock|Unlock|CheckOut|CheckIn|"
    r"ReplaceReference|LoadAddIn|Deactivate|Terminate|WriteText|SendKeys|Post)")
_READER = re.compile(
    r"^(Item$|ItemBy|Get|Is|Has|Find|Locate|Calculate|Measure|Count|Create|Contains|Evaluate|_NewEnum|ModelToSketch|"
    r"SketchToModel|ModelToSheet|SheetToModel|SaveAsBitmap$|ApplyWithoutTransition$|Volume$|Area$|Type$|Convert.*Units|"
    r"DistanceTo|AngleTo|DotProduct|CrossProduct|VectorTo|TranslateBy|TransformBy|Copy$|AsVector|AsUnitVector|Intersect|"
    r"IsEqual|Thickness$|Range|Closest|Length|AllReferencedDocuments)")
# objects that live outside any document: every member is harmless
_FREE = {"TransientGeometry", "TransientBRep", "TransientObjects", "MeasureTools", "UnitsOfMeasure"}


def _is_com(v) -> bool:
    return hasattr(v, "_oleobj_")


class ReadOnly:
    """View of a COM object that refuses property writes and any method not known to only read."""

    __slots__ = ("_ro_target", "_ro_free")

    def __init__(self, target, free: bool = False):
        object.__setattr__(self, "_ro_target", target)
        object.__setattr__(self, "_ro_free", free)

    def _wrap(self, v, free: bool):
        if _is_com(v):
            return ReadOnly(v, free)
        if isinstance(v, tuple):
            return tuple(self._wrap(x, free) for x in v)
        return v

    def __getattr__(self, name):
        if name.startswith("_") and name != "_NewEnum":
            raise AttributeError(name)
        free = self._ro_free or name in _FREE
        if not free and _WRITER.match(name) and not _READER.match(name):
            raise ToolError("read_only", f"{name} can change the owner's session. {UNLOCK_HINT}")
        v = getattr(self._ro_target, name)
        if callable(v) and not _is_com(v):
            if not free and not _READER.match(name):
                raise ToolError("read_only", f"{name} is not on the list of reading methods. {UNLOCK_HINT}")

            def call(*a, **k):
                a = [x._ro_target if isinstance(x, ReadOnly) else x for x in a]
                k = {n: x._ro_target if isinstance(x, ReadOnly) else x for n, x in k.items()}
                return self._wrap(v(*a, **k), free)

            return call
        return self._wrap(v, free)

    def __setattr__(self, name, value):
        if self._ro_free:
            setattr(self._ro_target, name, value)
            return
        raise ToolError("read_only", f"setting {name} would change the owner's session. {UNLOCK_HINT}")

    def __iter__(self):
        for v in self._ro_target:
            yield self._wrap(v, self._ro_free)

    def __len__(self):
        return len(self._ro_target)

    def __call__(self, *a):
        a = [x._ro_target if isinstance(x, ReadOnly) else x for x in a]
        return self._wrap(self._ro_target(*a), self._ro_free)

    def __bool__(self):
        return True

    def __repr__(self):
        return f"<read-only {self._ro_target!r}>"


# ---------- Change guard ----------

HEALTHY = {11778, 11784, 11785}  # up to date, suppressed, beyond the stop node


def parse_guard(text: str) -> dict:
    """'max_dv=500 allow=bodies,unhealthy' or 'off'. max_dv in mm3."""
    g = {"off": False, "max_dv": None, "allow": set()}
    for part in (text or "").replace(";", " ").split():
        k, _, v = part.partition("=")
        if k == "off":
            g["off"] = True
        elif k == "max_dv":
            g["max_dv"] = float(v)
        elif k == "allow":
            g["allow"] |= {x for x in v.split(",") if x}
        else:
            raise ToolError("bad_input", f"guard '{part}' not understood. Use 'max_dv=500 allow=bodies,unhealthy' or 'off'")
    extra = g["allow"] - {"bodies", "unhealthy"}
    if extra:
        raise ToolError("bad_input", f"guard allow={sorted(extra)} not understood. Use bodies, unhealthy")
    return g


def guard_reasons(before: dict | None, after: dict | None, g: dict) -> list[str]:
    """Why a change must be rolled back; empty when it is fine. States: {volume, bodies, bad: {name: status}}."""
    if before is None or after is None:
        return []
    why = []
    new_bad = {n: s for n, s in after["bad"].items() if n not in before["bad"]}
    if new_bad and "unhealthy" not in g["allow"]:
        why.append(f"features turned unhealthy: {', '.join(list(new_bad)[:5])}")
    b, a = before["bodies"], after["bodies"]
    # the first body of an empty part is always wanted
    if a != b and b > 0 and "bodies" not in g["allow"]:
        why.append(f"separate pieces {b} -> {a} (allow=bodies to accept)")
    dv = after["volume"] - before["volume"]
    if g["max_dv"] is not None and abs(dv) > g["max_dv"]:
        why.append(f"volume changed {dv:+.3f} mm3, limit {g['max_dv']:g}")
    return why
