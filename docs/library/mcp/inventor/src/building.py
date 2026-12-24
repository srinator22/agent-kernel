"""Fewer round trips: batch, declarative build, parameter sweep, cached model summary.

batch, build and sweep all run the same steps: {"op": tool name, "args": {...}, "as": variable, "guard": ...}.
Values: "$var" or "$var.key" takes an earlier result, "${var.key}" inserts it in text, "=expression" is computed from
the parameters. Every step keeps its own transaction inside the outer one, so the failing step is named.
"""

import ast
import contextlib
import itertools
import json
import math
import operator
import os
import re

from . import checks, extract, safety
from .core import C, OPS, describe, guarded_call, is_gone, op, run_op
from .safety import ToolError

_BIN = {ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul, ast.Div: operator.truediv, ast.Pow: operator.pow,
        ast.Mod: operator.mod, ast.FloorDiv: operator.floordiv}
_CMP = {ast.Lt: operator.lt, ast.Gt: operator.gt, ast.LtE: operator.le, ast.GtE: operator.ge, ast.Eq: operator.eq, ast.NotEq: operator.ne}
_FN = {k: getattr(math, k) for k in ("sin", "cos", "tan", "asin", "acos", "atan", "atan2", "sqrt", "radians", "degrees", "floor", "ceil", "hypot")}
_FN |= {"min": min, "max": max, "abs": abs, "round": round, "int": int}


def evaluate(text: str, names: dict):
    """Arithmetic on the parameters: + - * / ** % //, comparisons, a if b else c, and the usual math functions."""
    def go(n):
        if isinstance(n, ast.Constant) and isinstance(n.value, (int, float)):
            return n.value
        if isinstance(n, ast.Name):
            if n.id == "pi":
                return math.pi
            if n.id in names:
                return names[n.id]
            raise ToolError("bad_input", f"'{text}': unknown name {n.id}. Known: {', '.join(names)}")
        if isinstance(n, ast.BinOp) and type(n.op) in _BIN:
            return _BIN[type(n.op)](go(n.left), go(n.right))
        if isinstance(n, ast.UnaryOp) and isinstance(n.op, (ast.USub, ast.UAdd)):
            return -go(n.operand) if isinstance(n.op, ast.USub) else go(n.operand)
        if isinstance(n, ast.Compare) and len(n.ops) == 1 and type(n.ops[0]) in _CMP:
            return _CMP[type(n.ops[0])](go(n.left), go(n.comparators[0]))
        if isinstance(n, ast.IfExp):
            return go(n.body) if go(n.test) else go(n.orelse)
        if isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id in _FN and not n.keywords:
            return _FN[n.func.id](*map(go, n.args))
        raise ToolError("bad_input", f"'{text}' is not plain arithmetic")
    try:
        return go(ast.parse(text.strip(), mode="eval").body)
    except (SyntaxError, ZeroDivisionError, TypeError, ValueError) as e:
        raise ToolError("bad_input", f"'{text}': {e}") from None


def solve_params(params: dict, new: dict | None = None) -> dict:
    """Numbers, and texts that refer to other parameters in any order, to numbers."""
    p = {**params, **(new or {})}
    if extra := set(new or {}) - set(params):
        raise ToolError("bad_input", f"unknown parameters {sorted(extra)}. The build has: {', '.join(params)}")
    out = {k: v for k, v in p.items() if isinstance(v, (int, float))}
    left = {k: str(v).lstrip("=") for k, v in p.items() if k not in out}
    while left:
        done = []
        for k, t in left.items():
            need = {n.id for n in ast.walk(ast.parse(t, mode="eval")) if isinstance(n, ast.Name)}
            if not need & set(left):
                out[k] = evaluate(t, out)
                done.append(k)
        if not done:
            raise ToolError("bad_input", f"parameters {sorted(left)} refer to each other in a circle")
        for k in done:
            del left[k]
    return out


def _look(ref: str, env: dict):
    head, *rest = ref.split(".")
    if head not in env:
        raise ToolError("bad_input", f"no variable '{head}'. Known: {', '.join(env) or 'none'}")
    v = env[head]
    for r in rest:
        try:
            v = v[int(r)] if isinstance(v, (list, tuple)) else v[r]
        except (KeyError, IndexError, TypeError, ValueError):
            raise ToolError("bad_input", f"'{ref}': no '{r}' in {str(v)[:120]}") from None
    return v


def fill(v, env: dict, params: dict):
    if isinstance(v, dict):
        return {k: fill(x, env, params) for k, x in v.items()}
    if isinstance(v, list):
        return [fill(x, env, params) for x in v]
    if isinstance(v, str):
        if re.fullmatch(r"\$[A-Za-z_][\w.]*", v):
            return _look(v[1:], env)
        if v.startswith("="):
            return evaluate(v[1:], params)
        return re.sub(r"\$\{([\w.]+)\}", lambda m: str(_look(m[1], env)), v)
    return v


def _say(r, limit: int):
    t = r if isinstance(r, str) else json.dumps(r, separators=(",", ":"), default=str)
    return t if len(t) <= limit else t[:limit] + "..."


def _result(r):
    """Old tools answer JSON as text; variables should reach into it."""
    if isinstance(r, str) and r[:1] in "[{":
        with contextlib.suppress(ValueError):
            return json.loads(r)
    return r


def run_steps(steps: list[dict], params: dict, stop: bool = True, limit: int = 160) -> tuple[list, dict, int]:
    env: dict = {}
    log, failed = [], 0
    for n, s in enumerate(steps, 1):
        if extra := set(s) - {"op", "args", "as", "guard"}:
            raise ToolError("bad_input", f"step {n}: unknown keys {sorted(extra)}")
        name = s.get("op", "")
        try:
            if name in ("batch", "build", "sweep") or name not in OPS:
                raise ToolError("bad_input", f"'{name}' cannot be a step")
            args = fill(s.get("args") or {}, env, params)
            if OPS[name].name == "execute_python" and s.get("guard"):
                args.setdefault("guard", s["guard"])
            old, C.depth = C.depth, 0
            try:
                r = _result(run_op(name, args, s.get("guard", ""), True))
            finally:
                C.depth = old
            if s.get("as"):
                env[s["as"]] = r
            log.append(f"{n} {name}: {_say(r, limit)}")
        except Exception as e:
            if is_gone(e):
                raise
            failed += 1
            kind = e.kind if isinstance(e, ToolError) else "failed"
            text = str(e) if isinstance(e, ToolError) else describe(e)
            log.append(f"{n} {name}: [{kind}] {text}")
            if stop:
                raise ToolError(kind, f"step {n} of {len(steps)} ({name}): {text}") from None
        C.emit(f"step {n} of {len(steps)}")
    return log, env, failed


def _one_transaction(steps) -> bool:
    """Steps that open, save or close documents cannot sit inside one transaction."""
    if C.app.ActiveDocument is None:
        return False
    for s in steps:
        o = OPS.get(s.get("op", ""))
        if o and o.write and not o.guarded:
            return False
        if o and o.name in ("execute_python", "picture", "compare_models", "export_checked", "export_document", "clash"):
            return False
    return True


def _writes(args: dict) -> bool:
    names = [s.get("op", "") for s in args.get("steps", [])]
    return any(n not in OPS or OPS[n].write for n in names)


@op(write=_writes, guarded=False, long=True)
def batch(steps: list[dict], params: dict | None = None, stop_on_error: bool = True, atomic: bool = True, detail: int = 160) -> dict:
    """Run many tools in one call. steps: [{"op":"select","args":{...},"as":"e"},{"op":"fillet","args":{"radius":"=r","edge_indices":"$e.ids"}}].

    "as" stores a result; "$e.ids" uses it, "${e.count}" inserts it in text, "=w/2" computes from params.
    Each step can have its own "guard". atomic: when a step fails, all steps are undone (not possible with steps that
    open, save, close, picture or run Python: then only the failing step is undone). detail: characters shown per step.
    """
    whole = atomic and stop_on_error and _one_transaction(steps)

    def go():
        return run_steps(steps, solve_params(params or {}), stop_on_error, detail)

    if whole:
        C.depth += 1
        try:
            log, _, failed = guarded_call("batch", go, safety.parse_guard("allow=bodies,unhealthy"))  # the steps judge themselves
        finally:
            C.depth -= 1
    else:
        log, _, failed = go()
    return {"ok": not failed, "steps": log, "undo": "one step" if whole else "step by step"}


# ---------- Declarative build ----------

def _spec(spec: dict | str) -> dict:
    if isinstance(spec, str):
        if not os.path.isfile(spec):
            raise ToolError("not_found", f"no build file {spec}")
        with open(spec, encoding="utf-8") as f:
            spec = json.load(f)
    if extra := set(spec) - {"template", "params", "steps", "name", "units"}:
        raise ToolError("bad_input", f"unknown keys {sorted(extra)} in the build. It has: name, template, params, steps")
    if not spec.get("steps"):
        raise ToolError("bad_input", "the build has no steps")
    return spec


_ITEMS = {"rect": ("draw_rectangle", ("x", "y", "width", "height")), "circle": ("draw_circle", ("x", "y", "diameter")),
          "polygon": ("draw_polygon", ("x", "y", "radius", "sides"))}


def expand(steps: list[dict]) -> list[dict]:
    """Short feature form to tool steps (see build)."""
    out = []
    for n, s in enumerate(steps, 1):
        if "op" in s:
            out.append(s)
            continue
        sk = s.get("sketch")
        feat = [k for k in ("extrude", "revolve") if k in s]
        if not sk or len(feat) != 1 or set(s) - {"sketch", "extrude", "revolve", "name", "guard"}:
            raise ToolError("bad_input", f"step {n} needs 'op', or 'sketch' with one of 'extrude' or 'revolve'")
        out.append({"op": "create_sketch", "args": {k: v for k, v in sk.items() if k != "items"}})
        for it in sk.get("items", []):
            if it[0] == "profile":
                out.append({"op": "_profile", "args": {"points": it[1]}})
            elif it[0] in _ITEMS:
                tool, names = _ITEMS[it[0]]
                out.append({"op": tool, "args": dict(zip(names, it[1:]))})
            else:
                raise ToolError("bad_input", f"step {n}: sketch item '{it[0]}' not known. Use rect, circle, polygon, profile")
        out.append({"op": feat[0], "args": s[feat[0]], **({"guard": s["guard"]} if "guard" in s else {})})
        if s.get("name"):
            out.append({"op": "_rename_last", "args": {"name": s["name"]}})
    return out


@op(write=True, public=False)
def _profile(points: list) -> str:
    return C.inv.draw_closed_profile(points)


@op(write=True, public=False)
def _rename_last(name: str) -> str:
    fs = C.comp().Features
    fs.Item(fs.Count).Name = name
    return name


def _build(spec: dict, params: dict | None) -> tuple[dict, dict]:
    p = solve_params(spec.get("params", {}), params)
    C.inv.create_part(spec.get("name"), spec.get("template", "metric"))
    up = C.comp().Parameters.UserParameters
    for k, v in p.items():
        with contextlib.suppress(Exception):  # names such as "d" that Inventor keeps for itself are only not recorded
            up.AddByExpression(k, f"{v:.10g}", "ul")
    log, env, _ = run_steps(expand(spec["steps"]), p)
    return p, env


@op(write=True, guarded=False, long=True, private_only=True)
def build(spec: dict | str, params: dict | None = None, save: str = "", check: bool = True, image: bool = False) -> dict:
    """Build a new part from a declarative description, again and again with new params.

    spec: a dict, or the path of a JSON file with it (then a re-run costs only the params):
    {"params":{"w":80,"h":"w/2"}, "steps":[
      {"sketch":{"plane":"XY","offset":0,"items":[["rect",0,0,"=w","=h"],["circle",0,0,10]]},
       "extrude":{"distance":"=h/4","operation":"join"},"name":"Base"},
      {"op":"select","args":{"kind":"edge","feature":"Base","direction":"+z","expect":4},"as":"e"},
      {"op":"fillet","args":{"radius":2,"edge_indices":"$e.ids"}}]}
    Items: rect x y w h, circle x y d, polygon x y R sides, profile [[x,y],...]. "op" steps may use any tool.
    The parameters are also stored in the part. save: new ipt path. check: run the quality check. On an error the
    unfinished part is closed.
    """
    spec = _spec(spec)
    before = C.app.Documents.Count
    try:
        p, _ = _build(spec, params)
    except Exception as e:
        if not is_gone(e) and C.app.Documents.Count > before:
            C.doc().Close(True)
        raise
    out: dict = {"params": p}
    if check:
        r = checks.check_model()
        out.update({k: r[k] for k in ("ok", "features", "solids", "volume_mm3", "box_mm", "faces", "findings", "detail")})
    if save:
        out["saved"] = C.inv.save_document(save)
    if image:
        from . import pictures
        out.update({k: v for k, v in pictures.picture(image=True).items() if k in ("path", "_image")})
    return out


def variants(v: dict | list) -> list[dict]:
    """A list of parameter sets, or {"w":[60,80],"h":[10,20]} for all combinations."""
    if isinstance(v, dict):
        ks = list(v)
        return [dict(zip(ks, c)) for c in itertools.product(*(x if isinstance(x, list) else [x] for x in v.values()))]
    return v


@op(write=True, guarded=False, long=True, private_only=True)
def sweep(spec: dict | str, values: dict | list, check: dict | None = None, view: str = "iso", save_folder: str = "", image: bool = False) -> dict:
    """Build, check and picture several variants of a build. Best run with job(action="start", op="sweep").

    spec: as in build. values: {"w":[60,80],"h":[10,20]} = all combinations, or a list of parameter sets (max 60).
    check: arguments for check_model, e.g. {"pull":"+z"}. view: one view for the sheet, "" = no pictures.
    save_folder: keep each part as variant_<n>.ipt; otherwise the parts are closed unsaved.
    """
    from . import pictures
    spec = _spec(spec)
    vs = variants(values)
    if not 0 < len(vs) <= 60:
        raise ToolError("bad_input", f"{len(vs)} variants; 1 to 60 are allowed")
    rows, pics = [], []
    for n, v in enumerate(vs, 1):
        C.emit(f"variant {n} of {len(vs)}")
        row: dict = {"n": n, **v}
        count = C.app.Documents.Count
        try:
            _build(spec, v)
            r = checks.check_model(**(check or {}))
            bad = {k: c for k, c in r["findings"].items() if c}
            row.update(ok=r["ok"], volume_mm3=round(r["volume_mm3"], 2), **({"findings": bad} if bad else {}))
            for k in ("wall", "pull"):
                if k in r:
                    row[k] = {a: b for a, b in r[k].items() if a in ("thinnest_mm", "thickest_mm", "undercut_mm2")}
            if view:
                pics.append((n, v, pictures.picture(view=view, size=600)["path"]))
            if save_folder:
                C.inv.save_document(os.path.join(save_folder, f"variant_{n}.ipt"))
        except Exception as e:
            if is_gone(e):
                raise
            row.update(ok=False, error=str(e) if isinstance(e, ToolError) else describe(e))
        while C.app.Documents.Count > count:
            C.app.ActiveDocument.Close(True)
        rows.append(row)
    out: dict = {"ok": sum(r["ok"] for r in rows), "of": len(rows), "variants": rows}
    if len(rows) > 20:
        out["detail"] = C.detail("sweep", rows)
        out["variants"] = [{k: r[k] for k in r if k in ("n", "ok", "volume_mm3", "error")} for r in rows]
    if pics:
        from PIL import Image, ImageDraw
        ims = []
        for n, v, p in pics:
            with Image.open(p) as im:
                im = im.convert("RGB")
            ImageDraw.Draw(im).text((8, 6), f"{n}: " + " ".join(f"{k}={x:g}" if isinstance(x, (int, float)) else f"{k}={x}" for k, x in v.items()),
                                    fill="black", font=pictures._font(20))
            ims.append(im)
            os.remove(p)
        sheet = pictures._sheet(ims, min(4, max(1, math.ceil(math.sqrt(len(ims))))))
        path = C.path("out", f"sweep_{os.path.basename(C.detail('sweep', rows))[6:-5]}.png")
        sheet.save(path)
        out["picture"] = path
        if image:
            sheet.thumbnail((900, 900))
            out["_image"] = path[:-4] + "_small.jpg"
            sheet.save(out["_image"], quality=80)
    return out


# ---------- Summary ----------

_sum: dict = {}



def _stamp(doc) -> str:
    """Changes when the geometry, a saved revision or the features change."""
    import hashlib
    comp = doc.ComponentDefinition
    fs = comp.Features
    names = "|".join(fs.Item(i).Name for i in range(1, fs.Count + 1)) if doc.DocumentType == 12290 else ""
    t = f"{doc.InternalName}{doc.FullFileName}{comp.ModelGeometryVersion}{doc.DatabaseRevisionId}{names}"
    return hashlib.sha1(t.encode()).hexdigest()[:10]


@op()
def summary(detail: str = "short", known: str = "") -> dict | str:
    """Overview of the active part, cached until it changes. detail: "short", or "tree" for every feature with its
    parameters and all user parameters (compact text, long trees go to a file).
    known: the stamp of an earlier answer; if nothing changed the answer is just "unchanged"."""
    doc = extract.part_doc()
    st = _stamp(doc)
    if known and known == st:
        return "unchanged"
    if (hit := _sum.get((st, detail))) is not None:
        return hit
    out = {"stamp": st, "document": doc.DisplayName, "path": doc.FullFileName, **checks.basics(doc)}
    pr = doc.ComponentDefinition.Parameters
    ups = pr.UserParameters
    out["user_params"] = {ups.Item(i).Name: ups.Item(i).Expression for i in range(1, ups.Count + 1)}
    if detail == "tree":
        fs = doc.ComponentDefinition.Features
        lines = []
        for i in range(1, fs.Count + 1):
            f = fs.Item(i)
            ps = []
            with contextlib.suppress(Exception):
                q = f.Parameters
                ps = [f"{q.Item(k).Name}={q.Item(k).Expression}" for k in range(1, q.Count + 1)]
            h = f.HealthStatus
            mark = "" if h == 11778 else " (suppressed)" if h == 11784 else f" (health {h})"
            lines.append(f"{i} {f.Name}{mark}" + (f" [{', '.join(ps)}]" if ps else ""))
        if len(lines) > 60:
            p = C.path("out", f"tree_{st}.txt")
            with open(p, "w", encoding="utf-8") as fh:
                fh.write("\n".join(lines))
            out["tree_file"] = p
            lines = lines[:60] + ["..."]
        out["tree"] = lines
    while len(_sum) > 20:
        _sum.pop(next(iter(_sum)))
    _sum[(st, detail)] = out
    return out
