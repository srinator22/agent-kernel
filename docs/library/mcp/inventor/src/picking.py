"""Edges and faces by meaning: feature, shape, position, neighbours, or a stored name that survives later edits.

Names are attributes on the face or edge (set "mcp"), so they are saved with the part and follow the geometry.
"""

import numpy as np

from . import extract, geom
from .core import C, op
from .safety import ToolError

SET = "mcp"


def _row_id(q) -> str:
    return f"{q['body']}:{q['i']}" if q["body"] > 1 else str(q["i"])


def _tagged(doc, tag: str) -> set:
    """(is face, body, transient key) of everything that carries the name."""
    got = doc.AttributeManager.FindObjects(SET, tag)
    out = set()
    for i in range(1, got.Count + 1):
        o = got.Item(i)
        try:
            bodies = doc.ComponentDefinition.SurfaceBodies
            b = next(k for k in range(1, bodies.Count + 1) if bodies.Item(k).Name == o.Parent.Name)
        except Exception:
            b = 1
        out.add((o.Type == 67119408, b, o.TransientKey))
    return out


def _entity(doc, kind, q):
    b = doc.ComponentDefinition.SurfaceBodies.Item(q["body"])
    return (b.Faces if kind == "face" else b.Edges).Item(q["i"])


def rows(kind: str, doc=None) -> list[dict]:
    doc = extract.part_doc(doc)
    return extract.faces(doc) if kind == "face" else extract.edges(doc)


def parse_ids(text: str) -> list[tuple[int, int]]:
    """'3,2:5' to [(1, 3), (2, 5)] (body, index)."""
    out = []
    for t in text.split(","):
        b, _, i = t.strip().rpartition(":")
        try:
            out.append((int(b or 1), int(i)))
        except ValueError:
            raise ToolError("bad_input", f"'{t}' is not an index, body:index or tag:name") from None
    return out


def resolve(kind: str, text: str, doc=None) -> list[tuple[int, int]]:
    """Indices, or 'tag:name', to (body, index)."""
    if text.startswith("tag:"):
        doc = extract.part_doc(doc)
        keys = {(b, k) for f, b, k in _tagged(doc, text[4:]) if f == (kind == "face")}
        got = [(q["body"], q["i"]) for q in rows(kind, doc) if (q["body"], q["key"]) in keys]
        if not got:
            raise ToolError("not_found", f"no {kind} carries the name '{text[4:]}'")
        return got
    return parse_ids(text)


def _axis_ok(q, kind, d, doc) -> bool:
    """Edge lines along d; plane faces with outward normal d; cylinders with axis along d."""
    if kind == "edge":
        if q["kind"] != "line":
            return False
        v = np.subtract(q["ends"][1], q["ends"][0])
        return np.linalg.norm(v) > 0 and abs(geom.unit(v) @ d) > 0.9999
    o = extract.raw(_entity(doc, "face", q))
    if q["type"] == "Plane":
        p = extract.outs(extract.g(o, "Face.PointOnFace"), "Point.GetPointData", (extract._DARR_IO,), (0.0,) * 3)
        n = extract._normals(extract.g(o, "Face.Evaluator"), [p if len(p) == 3 else p[-1]])[0]
        return n @ d > 0.9999
    if q["type"] == "Cyl":
        a = _entity(doc, "face", q).Geometry.AxisVector
        return abs(np.array([a.X, a.Y, a.Z]) @ d) > 0.9999
    return False


@op()
def select(kind: str = "edge", feature: str = "", convex: str = "", type: str = "", radius: float = 0, direction: str = "",
           window: list[float] | None = None, min_size: float = 0, max_size: float = 0, neighbour: str = "", tag: str = "",
           expect: int = -1, top: int = 8) -> dict:
    """Find edges or faces by meaning. All given conditions must hold. The ids work in fillet, chamfer, flange, create_sketch.

    feature: name of the creating feature (for an edge: of a face beside it; "A&B" = between faces of A and B).
    convex: edges "convex", "concave" or "smooth". type: line, circle, arc / Plane, Cyl, Cone, Torus, Sphere, Spline.
    radius: mm. direction: "+z" etc.: straight edges along it, planes facing it, cylinders with that axis.
    window: [x0,y0,z0,x1,y1,z1] that contains the item. min_size, max_size: length (mm) or area (mm2).
    neighbour: ids or "tag:name" of faces: the edges around them, or the faces beside them.
    tag: name stored earlier with name_items. expect: fail unless exactly this many match.
    """
    if kind not in ("edge", "face"):
        raise ToolError("bad_input", "kind must be edge or face")
    doc = extract.part_doc()
    q = list(rows(kind, doc))
    fl = extract.faces(doc)
    if tag:
        keys = {(b, k) for f, b, k in _tagged(doc, tag) if f == (kind == "face")}
        q = [e for e in q if (e["body"], e["key"]) in keys]
    if feature:
        want = [w.strip().lower() for w in feature.split("&")]
        known = {f["feature"].lower() for f in fl}
        miss = [w for w in want if w not in known]
        if miss:
            raise ToolError("not_found", f"no face is made by {miss}. Features with faces: {sorted({f['feature'] for f in fl})[:40]}")
        if kind == "face":
            q = [f for f in q if f["feature"].lower() in want]
        else:
            q = [e for e in q if set(want) <= {fl[n]["feature"].lower() for n in e["faces"]}]
    if convex:
        if kind != "edge" or convex not in ("convex", "concave", "smooth"):
            raise ToolError("bad_input", "convex is for edges: convex, concave or smooth")
        q = [e for e in q if e["convex"] is {"convex": True, "concave": False, "smooth": None}[convex]]
    if type:
        q = [e for e in q if e["kind" if kind == "edge" else "type"].lower() == type.lower()]
    if radius:
        q = [e for e in q if e["r"] and abs(e["r"] - radius) < 1e-3]
    if window:
        w = np.array(window, float)
        box = (lambda e: np.array([np.min([*e["ends"], e["mid"]], axis=0), np.max([*e["ends"], e["mid"]], axis=0)])) if kind == "edge" \
            else (lambda f: np.array(f["box"]).reshape(2, 3))
        q = [e for e in q if (box(e)[0] >= w[:3] - 1e-4).all() and (box(e)[1] <= w[3:] + 1e-4).all()]
    size = "len" if kind == "edge" else "area"
    if min_size:
        q = [e for e in q if e[size] >= min_size]
    if max_size:
        q = [e for e in q if e[size] <= max_size]
    if neighbour:
        at = {(f["body"], f["i"]): n for n, f in enumerate(fl)}
        own = {at[k] for k in resolve("face", neighbour, doc) if k in at}
        ed = extract.edges(doc)
        if kind == "edge":
            q = [e for e in q if own & set(e["faces"])]
        else:
            near = {n for e in ed if own & set(e["faces"]) for n in e["faces"]} - own
            q = [f for n, f in enumerate(fl) if n in near and f in q]
    if direction:
        d = geom.direction(direction)
        q = [e for e in q if _axis_ok(e, kind, d, doc)]
    if 0 <= expect != len(q):
        raise ToolError("wrong_count", f"{len(q)} {kind}s match, expected {expect}. " + "; ".join(_say(e, kind, fl) for e in q[:top]))
    return {"count": len(q), "ids": ",".join(_row_id(e) for e in q), "show": [_say(e, kind, fl) for e in q[:top]]}


def _say(e, kind, fl) -> str:
    if kind == "face":
        c = [(e["box"][k] + e["box"][k + 3]) / 2 for k in range(3)]
        return f"{_row_id(e)} {e['type']}" + (f" R{e['r']:g}" if e["r"] else "") + f" A={e['area']:.2f} at {tuple(round(v, 2) for v in c)} {e['feature']}"
    c = {True: "convex", False: "concave", None: "smooth"}[e["convex"]]
    who = "/".join(dict.fromkeys(fl[n]["feature"] for n in e["faces"]))
    return f"{_row_id(e)} {e['kind']}" + (f" R{e['r']:g}" if e["r"] else "") + f" {c} L={e['len']:.2f} at {tuple(round(v, 2) for v in e['mid'])} {who}"


@op(write=True)
def name_items(name: str, ids: str = "", kind: str = "face", remove: bool = False) -> str:
    """Store a name on faces or edges, saved in the part and kept through later edits. Use it later as "tag:name".
    Prefer faces: an edge that is filleted is gone, a face stays. remove=true takes the name off everything."""
    if not name.replace("_", "").isalnum():
        raise ToolError("bad_input", "a name has letters, digits and _ only")
    doc = extract.part_doc()
    if remove:
        got = doc.AttributeManager.FindAttributes(SET, name)
        n = got.Count
        for i in range(n, 0, -1):
            got.Item(i).Delete()
        return f"name '{name}' removed from {n} items"
    todo = resolve(kind, ids, doc)
    for b, i in todo:
        e = _entity(doc, kind, {"body": b, "i": i})
        sets = e.AttributeSets
        s = sets.Item(SET) if sets.NameIsUsed(SET) else sets.Add(SET)
        if not s.NameIsUsed(name):
            s.Add(name, 14595, "1")
    return f"'{name}' stored on {len(todo)} {kind}(s)"
