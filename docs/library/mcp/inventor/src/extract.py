"""Reads a part's faces, edges and surface mesh from Inventor into plain data (mm), fast and cached.

Raw IDispatch calls are used here: about 0.2 ms each against 1.5 ms through pywin32's dynamic objects.
The cache key is the document plus ComponentDefinition.ModelGeometryVersion, which changes with the geometry.
Nothing in this file changes a document.
"""

from collections import OrderedDict

import numpy as np

from .core import C, is_gone
from .safety import ToolError
from .inventor_api import SURFACE_NAMES

_GET = 3  # property get or method
_ids: dict = {}
_CURVES = {5122: "line", 5123: "line", 5124: "circle", 5125: "arc", 5126: "ellipse", 5127: "ellipse arc", 5128: "spline"}

_LONG_OUT, _DBL_OUT = (16387, 2), (16389, 2)
_DARR_OUT, _LARR_OUT, _DARR_IO = (24581, 2), (24579, 2), (24581, 3)

FACETS = ((5, 1), _LONG_OUT, _LONG_OUT, _DARR_OUT, _DARR_OUT, _LARR_OUT)


def raw(o):
    return getattr(o, "_oleobj_", o)


def g(o, name, *args):
    """Member of a raw object. name is "Type.Member": the type only keys the id cache, since asking Inventor for the
    id costs as much as the call itself and the same name has other ids in other types."""
    i = _ids.get(name)
    if i is None:
        i = _ids[name] = o.GetIDsOfNames(0, name.split(".")[1])
    return o.Invoke(i, 0, _GET, True, *args)


def outs(o, name, types, *args):
    """Method with out arguments; types as (vartype, flags) for every argument."""
    i = _ids.get(name)
    if i is None:
        i = _ids[name] = o.GetIDsOfNames(0, name.split(".")[1])
    return o.InvokeTypes(i, 0, 1, (24, 0), types, *args)


def items(coll, kind):
    return [g(coll, kind + ".Item", i) for i in range(1, g(coll, kind + ".Count") + 1)]


def bodies(doc):
    return items(raw(doc.ComponentDefinition.SurfaceBodies), "SurfaceBodies")


def _box(ev) -> list[float]:
    lo, hi = outs(g(ev, "SurfaceEvaluator.RangeBox"), "Box.GetBoxData", (_DARR_IO, _DARR_IO), (0.0,) * 3, (0.0,) * 3)
    return [v * 10 for v in (*lo, *hi)]


def _radius(face, stype) -> float | None:
    kind = {5891: "Cylinder.Radius", 5896: "Sphere.Radius", 5895: "Torus.MinorRadius"}.get(stype)  # a negative torus radius marks a self-touching (lemon) form
    try:
        return abs(g(g(face, "Face.Geometry"), kind)) * 10 if kind else None
    except Exception:
        return None


_cache: "OrderedDict[tuple, dict]" = OrderedDict()


def _slot(doc) -> dict:
    comp = doc.ComponentDefinition
    key = (doc.InternalName, doc.FullFileName, comp.ModelGeometryVersion)
    if key not in _cache:
        _cache[key] = {}
        while len(_cache) > 6:
            _cache.popitem(last=False)
    _cache.move_to_end(key)
    return _cache[key]


def part_doc(doc=None):
    doc = doc or C.doc()
    if doc.DocumentType != 12290:
        raise ToolError("bad_input", f"{doc.DisplayName} is not a part")
    return doc


def faces(doc=None) -> list[dict]:
    """[{i (1-based index over all bodies), body, key, type, area, box, r, feature}]"""
    doc = part_doc(doc)
    slot = _slot(doc)
    if "faces" in slot:
        return slot["faces"]
    out = []
    for bi, b in enumerate(bodies(doc), 1):
        for fi, f in enumerate(items(g(b, "SurfaceBody.Faces"), "Faces"), 1):
            ev = g(f, "Face.Evaluator")
            st = g(f, "Face.SurfaceType")
            try:
                # feature types differ, so the id of Name is not cached over them
                cf = g(f, "Face.CreatedByFeature")
                feat = cf.Invoke(cf.GetIDsOfNames(0, "Name"), 0, _GET, True)
            except Exception:
                feat = "?"
            out.append({"i": fi, "body": bi, "key": g(f, "Face.TransientKey"), "type": SURFACE_NAMES.get(st, str(st)),
                        "area": g(ev, "SurfaceEvaluator.Area") * 100, "box": _box(ev), "r": _radius(f, st), "feature": feat})
            if len(out) % 500 == 0:
                C.emit(f"read {len(out)} faces")
    slot["faces"] = out
    return out


def _normals(ev, pts) -> np.ndarray:
    """Outward normals of a face at several points (cm), in one call."""
    flat = tuple(float(c) for p in pts for c in p)
    r = outs(ev, "SurfaceEvaluator.GetNormalAtPoint", (_DARR_IO, _DARR_IO), flat, (0.0,) * len(flat))
    return np.array(r[-1]).reshape(-1, 3)


def edges(doc=None) -> list[dict]:
    """[{i, body, key, len, mid, box, kind, r, faces: [face list positions], angle deg between the face normals,
    convex: True | False | None (smooth)}]. Positions point into faces(doc)."""
    doc = part_doc(doc)
    slot = _slot(doc)
    if "edges" in slot:
        return slot["edges"]
    fl = faces(doc)
    pos = {(f["body"], f["key"]): n for n, f in enumerate(fl)}
    out = []
    for bi, b in enumerate(bodies(doc), 1):
        fev = {g(f, "Face.TransientKey"): g(f, "Face.Evaluator") for f in items(g(b, "SurfaceBody.Faces"), "Faces")}
        concave = {g(e, "Edge.TransientKey") for e in items(g(b, "SurfaceBody.ConcaveEdges"), "Edges")}
        convex = {g(e, "Edge.TransientKey") for e in items(g(b, "SurfaceBody.ConvexEdges"), "Edges")}
        at_face: dict = {}
        first = len(out)
        for ei, e in enumerate(items(g(b, "SurfaceBody.Edges"), "Edges"), 1):
            key = g(e, "Edge.TransientKey")
            ev = g(e, "Edge.Evaluator")
            a, z = outs(ev, "CurveEvaluator.GetParamExtents", (_DBL_OUT, _DBL_OUT))
            length = outs(ev, "CurveEvaluator.GetLengthAtParam", ((5, 1), (5, 1), _DBL_OUT), a, z) * 10
            r = outs(ev, "CurveEvaluator.GetPointAtParam", (_DARR_IO, _DARR_IO), (a, (a + z) / 2, z), (0.0,) * 9)[-1]
            ks = [g(f, "Face.TransientKey") for f in items(g(e, "Edge.Faces"), "Faces")]
            if len(ks) == 2:
                for k in ks:
                    at_face.setdefault(k, []).append((len(out), r[3:6]))
            kind = g(e, "Edge.GeometryType")
            rad = g(g(e, "Edge.Geometry"), f"Curve{kind}.Radius") * 10 if kind in (5124, 5125) else None
            out.append({"i": ei, "body": bi, "key": key, "len": length, "mid": [c * 10 for c in r[3:6]],
                        "ends": [[c * 10 for c in r[:3]], [c * 10 for c in r[6:]]], "kind": _CURVES.get(kind, "curve"), "r": rad,
                        "faces": [pos[(bi, k)] for k in ks if (bi, k) in pos], "angle": None,
                        "convex": False if key in concave else True if key in convex else None})
            if ei % 500 == 0:
                C.emit(f"read {ei} edges")
        ns: dict = {}
        for k, lst in at_face.items():
            try:
                for (n, _), v in zip(lst, _normals(fev[k], [q for _, q in lst])):
                    ns.setdefault(n, []).append(v)
            except Exception as err:
                if is_gone(err):
                    raise
        for n in range(first, len(out)):
            if len(ns.get(n, [])) == 2:
                n1, n2 = ns[n]
                out[n]["angle"] = float(np.degrees(np.arctan2(np.linalg.norm(np.cross(n1, n2)), n1 @ n2)))
    per = [0.0] * len(fl)
    for e in out:
        for n in e["faces"]:
            per[n] += e["len"]
        if len(e["faces"]) == 1:  # a seam lies twice in the boundary of its face
            per[e["faces"][0]] += e["len"]
    for f, p in zip(fl, per):
        f["perimeter"] = p
    slot["edges"] = out
    return out


def mesh(doc=None, tol: float = 0.02) -> dict:
    """{V (n,3), N (n,3) outward surface normals at the vertices, T (m,3), F (m,) positions in faces(doc)}. tol in mm."""
    doc = part_doc(doc)
    slot = _slot(doc)
    k = f"mesh{tol:g}"
    if k in slot:
        return slot[k]
    fl = faces(doc)
    V, N, T, F = [], [], [], []
    n0 = at = 0
    for b in bodies(doc):
        for f in items(g(b, "SurfaceBody.Faces"), "Faces"):
            r = outs(f, "Face.CalculateFacets", FACETS, tol / 10)
            nv, nt, v, n, t = r
            v = np.asarray(v, float).reshape(-1, 3)
            V.append(v * 10)
            N.append(np.asarray(n, float).reshape(-1, 3))
            T.append(np.asarray(t, int).reshape(-1, 3) - 1 + n0)
            F.append(np.full(len(T[-1]), at))
            n0 += len(v)
            at += 1
    if at != len(fl):
        raise ToolError("failed", "the model changed while it was read")
    if not V:
        raise ToolError("no_body", "the part has no body")
    m = {"V": np.vstack(V), "N": np.vstack(N), "T": np.vstack(T), "F": np.concatenate(F)}
    slot[k] = m
    return m
