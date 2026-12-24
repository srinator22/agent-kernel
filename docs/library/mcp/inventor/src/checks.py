"""Check my model: geometry quality, straight pull, wall thickness, version compare, clash and clearance.

The answer is short; every finding goes to a JSON file whose path is given. Findings are kept in memory
(FLAGS) so that picture(mark="last") can show them. Nothing here changes a document of the user.
"""

import contextlib
import json
import os
import shutil
from collections import Counter

import numpy as np

from . import extract, geom, safety
from .core import C, is_gone, op, pieces
from .safety import ToolError

# last findings: [{"label": str, "p": [x, y, z], "box": [...]}]
FLAGS: list[dict] = []


def _r(v, n=3):
    return [round(float(x), n) for x in v]


def _centre(box):
    return [(box[k] + box[k + 3]) / 2 for k in range(3)]


def face_id(f: dict) -> str:
    return f"{f['body']}:{f['i']}" if f["body"] > 1 else str(f["i"])


def face_line(f: dict, extra: str = "") -> str:
    return f"face {face_id(f)} {f['type']} of {f['feature']}{extra} at {tuple(_r(_centre(f['box']), 2))}"


@contextlib.contextmanager
def part_from(ref: str):
    """The active document (''), an open document by name, or a file (opened hidden as a copy, closed after use)."""
    if not ref:
        yield C.doc()
        return
    docs = C.app.Documents
    low = ref.lower()
    hit = [d for d in (docs.Item(i) for i in range(1, docs.Count + 1)) if low in (d.DisplayName.lower(), d.FullFileName.lower())]
    if hit:
        yield hit[0]
        return
    if not os.path.isfile(ref):
        raise ToolError("not_found", f"'{ref}' is neither an open document nor a file")
    if C.kind == "owner":
        raise ToolError("read_only", "files are opened only in a private session, not in the owner's Inventor")
    k = 1
    while os.path.exists(box := os.path.join(C.dir, "tmp", str(k))):
        k += 1
    os.makedirs(box)
    tmp = os.path.join(box, os.path.basename(ref))
    shutil.copyfile(ref, tmp)
    active = C.app.ActiveDocument
    d = _open_hidden(tmp)
    try:
        yield d
    finally:
        with contextlib.suppress(Exception):
            d.Close(True)
        if active is not None:
            with contextlib.suppress(Exception):
                active.Activate()
        shutil.rmtree(box, ignore_errors=True)


def _open_hidden(path: str):
    """Open without a window. STEP goes through its translator: Documents.Open leaves an import that Close does not end."""
    app = C.app
    if not path.lower().endswith((".stp", ".step", ".ste")):
        return app.Documents.Open(path, False)
    to = app.TransientObjects
    add = app.ApplicationAddIns.ItemById("{90AF7F40-0C01-11D5-8E83-0010B541CD80}")
    ctx, med, o = to.CreateTranslationContext(), to.CreateDataMedium(), to.CreateNameValueMap()
    ctx.Type, med.FileName = 13059, path
    add.HasOpenOptions(med, ctx, o)
    ob = o._oleobj_
    for k in ("ImportGraphicalPMI", "ImportWire", "ImportPoint", "ImportMeshes"):
        ob.Invoke(ob.GetIDsOfNames(0, "Value"), 0, 4, False, k, False)
    before = {app.Documents.Item(i).InternalName for i in range(1, app.Documents.Count + 1)}
    add.Open(med, ctx, o)
    new = [d for d in (app.Documents.Item(i) for i in range(1, app.Documents.Count + 1)) if d.InternalName not in before]
    if not new:
        raise ToolError("failed", f"Inventor read nothing from {path}")
    return new[-1]


def feature_states(doc) -> tuple[int, dict, list]:
    fs = doc.ComponentDefinition.Features
    bad, sup, n = {}, [], fs.Count
    for i in range(1, n + 1):
        f = fs.Item(i)
        h = f.HealthStatus
        if h == 11784:
            sup.append(f.Name)
        elif h not in safety.HEALTHY:
            bad[f.Name] = h
    return n, bad, sup


def basics(doc) -> dict:
    comp = doc.ComponentDefinition
    bs = [comp.SurfaceBodies.Item(i) for i in range(1, comp.SurfaceBodies.Count + 1)]
    solids = [b for b in bs if b.IsSolid]
    n, bad, sup = feature_states(doc)
    out = {"features": n, "unhealthy": bad, "suppressed": sup, "solids": len(solids), "pieces": sum(map(pieces, solids)), "surfaces": len(bs) - len(solids),
           "volume_mm3": round(sum(b.Volume(1e-4) for b in solids) * 1000, 4)}
    fl = extract.faces(doc)
    if fl:
        b = np.array([f["box"] for f in fl])
        out["box_mm"] = _r([*b[:, :3].min(axis=0), *b[:, 3:].max(axis=0)])
    out["faces"] = len(fl)
    return out


def _in(box, region) -> bool:
    c = _centre(box)
    return region is None or all(region[k] - 1e-6 <= c[k] <= region[k + 3] + 1e-6 for k in range(3))


@op(long=True)
def check_model(checks: str = "quality", pull: str = "", part: str = "", region: list[float] | None = None, min_area: float = 0.05,
                min_width: float = 0.2, min_edge: float = 0.05, min_draft: float = 0.5, wall_min: float = 0, wall_max: float = 0,
                spacing: float = 0, top: int = 5) -> dict:
    """Check a part in one call: short answer, all findings in a file (that file also works as base of compare_models).

    checks: "quality" (features, solids, volume, box, small faces, thin strips, short edges, sharp inside edges, creases
      of 1-20 deg, radii), "pull" (draft and undercuts to a tool direction), "wall" (thickness by largest inside ball),
      "basic", "all", or several separated by commas.
    pull: tool direction such as "+z" or "0,1,0"; needed for the pull check. A point is drawable if it can leave along
      + or - pull. The ray test is first proven on a known free and a known blocked shape.
    part: empty = active document, or an open document or file. region: [x0,y0,z0,x1,y1,z1] limits what is reported.
    min_area mm2, min_width mm (2 x area / perimeter), min_edge mm, min_draft deg. wall_min, wall_max: limits in mm.
    spacing: sample distance in mm (0 = from the size). top: findings shown per kind.
    """
    want = {c.strip() for c in checks.split(",") if c.strip()}
    if "all" in want:
        want = {"quality", "wall"} | ({"pull"} if pull else set())
    if pull:
        want.add("pull")
    bad = want - {"quality", "basic", "pull", "wall"}
    if bad:
        raise ToolError("bad_input", f"checks {sorted(bad)} not known. Use quality, basic, pull, wall, all")
    if "pull" in want and not pull:
        raise ToolError("bad_input", "the pull check needs pull='+z' or similar")
    with part_from(part) as doc:
        extract.part_doc(doc)
        res = basics(doc)
        fl = extract.faces(doc)
        found: dict[str, list] = {}
        if not fl:
            raise ToolError("no_body", "the part has no body")
        if "quality" in want:
            _quality(doc, fl, found, res, region, min_area, min_width, min_edge)
        if want & {"pull", "wall"}:
            box = np.array(res["box_mm"])
            diag = float(np.linalg.norm(box[3:] - box[:3]))
            sp = spacing or max(diag / 150, 0.15)
            m = extract.mesh(doc, tol=min(0.05, max(0.005, diag / 5000)))
            if "pull" in want:
                _pull(m, fl, found, res, region, pull, min_draft, sp)
            if "wall" in want:
                _walls(m, fl, found, res, region, wall_min, wall_max, sp)
        name = doc.DisplayName
        hist = extract.faces(doc)
    FLAGS[:] = [{"label": f"{k[:1].upper()}{n + 1}", "kind": k, "p": q["p"], "text": q["text"]} for k, v in found.items() for n, q in enumerate(v)]
    path = C.detail("check", {"document": name, "summary": res, "findings": found, "faces": hist})
    res["findings"] = {k: len(v) for k, v in found.items()}
    res["show"] = {k: [q["text"] for q in v[:top]] for k, v in found.items() if v}
    hard = {"small_faces", "thin_strips", "short_edges", "undercut", "thin_wall", "thick_wall"}
    res["ok"] = not res["unhealthy"] and res["solids"] >= 1 and not any(found.get(k) for k in hard)
    res["detail"] = path
    res["ok"] = res["ok"] and res["pieces"] == res["solids"]  # a loose lump inside one body
    for k in ("unhealthy", "suppressed", "surfaces"):
        if not res[k]:
            del res[k]
    return res


def _quality(doc, fl, found, res, region, min_area, min_width, min_edge) -> None:
    ed = extract.edges(doc)
    res["edges"] = len(ed)
    small, strip, short, sharp, crease = [], [], [], [], []
    for f in fl:
        if not _in(f["box"], region):
            continue
        w = 2 * f["area"] / f["perimeter"] if f["perimeter"] > 1e-9 else 1e9
        q = {"face": face_id(f), "p": _r(_centre(f["box"])), "area": f["area"], "width": w, "feature": f["feature"]}
        if f["area"] < min_area:
            small.append({**q, "text": face_line(f, f" A={f['area']:.4f} w={w:.3f}")})
        elif w < min_width:
            strip.append({**q, "text": face_line(f, f" w={w:.3f} A={f['area']:.3f}")})
    for e in ed:
        if not _in([*e["mid"], *e["mid"]], region):
            continue
        who = "/".join(dict.fromkeys(fl[n]["feature"] for n in e["faces"]))
        base = {"edge": f"{e['body']}:{e['i']}" if e["body"] > 1 else str(e["i"]), "p": _r(e["mid"]), "len": e["len"], "angle": e["angle"], "feature": who}
        t = f"edge {base['edge']} L={e['len']:.3f} {{}}of {who} at {tuple(_r(e['mid'], 2))}"
        if e["len"] < min_edge:
            short.append({**base, "text": t.format("")})
        a = e["angle"]
        if a is None or a < 1:
            continue
        if a <= 20:
            crease.append({**base, "text": t.format(f"{a:.1f} deg ")})
        elif e["convex"] is False:
            sharp.append({**base, "text": t.format(f"{a:.0f} deg ")})
    small.sort(key=lambda q: q["area"])
    strip.sort(key=lambda q: q["width"])
    short.sort(key=lambda q: q["len"])
    sharp.sort(key=lambda q: -q["len"])
    crease.sort(key=lambda q: -q["len"])
    found.update(small_faces=small, thin_strips=strip, short_edges=short, sharp_inside=sharp, creases=crease)
    rad = Counter((f["type"], round(f["r"], 3)) for f in fl if f["r"] and _in(f["box"], region))
    res["radii"] = {f"{t} {r:g}": n for (t, r), n in sorted(rad.items(), key=lambda q: q[0][1])[:20]}


def _pull(m, fl, found, res, region, pull, min_draft, sp) -> None:
    d = geom.direction(pull)
    err = geom.pull_control(d)
    if err:
        raise ToolError("control_failed", f"{err}. The pull check is not to be trusted and was stopped.")
    C.emit("pull check")
    r = geom.pull_check(m, d, sp)
    low, under = [], []
    for n, q in r["faces"].items():
        f = fl[n]
        if q["blocked"]:
            box = q["box"]
            if _in(box, region):
                under.append({"face": face_id(f), "p": _r(_centre(box)), "box": box, "blocked_area": q["blocked_area"], "feature": f["feature"],
                              "text": f"face {face_id(f)} {f['type']} of {f['feature']}: {q['blocked_area']:.2f} of {q['area']:.2f} mm2 blocked, around {tuple(_r(_centre(box), 2))}"})
        if q["min_draft"] < min_draft and _in(f["box"], region):
            low.append({"face": face_id(f), "p": _r(_centre(f["box"])), "draft": q["min_draft"], "area": f["area"], "feature": f["feature"],
                        "text": face_line(f, f" draft {q['min_draft']:.2f} deg A={f['area']:.2f}")})
    under.sort(key=lambda q: -q["blocked_area"])
    low.sort(key=lambda q: -q["area"])
    found.update(undercut=under, low_draft=low)
    res["pull"] = {"direction": pull, "control": "passed", "sample_mm": round(r["spacing"], 3),
                   "undercut_mm2": round(sum(q["blocked_area"] for q in under), 3), "low_draft_mm2": round(sum(q["area"] for q in low), 3)}


def _walls(m, fl, found, res, region, wmin, wmax, sp) -> None:
    C.emit("wall thickness")
    b = geom.balls(m, sp)
    keep = np.ones(len(b["P"]), bool)
    if region is not None:
        keep = np.all((b["c"] >= np.array(region[:3])) & (b["c"] <= np.array(region[3:])), axis=1)
    P, c, d, opp = b["P"][keep], b["c"][keep], b["d"][keep], b["opposed"][keep]
    f1, f2 = b["f"][keep], b["hit_f"][keep]
    if not len(d):
        res["wall"] = "no sample in the region"
        return
    k = int(np.argmax(d))
    out = {"thickest_mm": round(float(d[k]), 3), "thickest_at": _r(c[k], 2), "sample_mm": round(b["spacing"], 3)}
    if opp.any():
        w = np.where(opp, d, np.inf)
        j = int(np.argmin(w))
        out.update(thinnest_mm=round(float(d[j]), 3), thinnest_at=_r(c[j], 2), typical_mm=round(float(np.median(d[opp])), 3))
    res["wall"] = out

    def spots(sel, order):
        """One finding per pair of faces, the worst one."""
        got, lst = set(), []
        for i in order:
            if not sel[i]:
                break
            key = tuple(sorted((int(f1[i]), int(f2[i]))))
            if key in got or any(np.linalg.norm(c[i] - q["c"]) < d[i] / 2 for q in lst):
                continue  # the same spot again
            got.add(key)
            A, B = fl[key[0]], fl[key[1]]
            lst.append({"p": _r(c[i]), "c": c[i], "d": float(d[i]), "faces": [face_id(A), face_id(B)],
                        "text": f"{d[i]:.3f} mm between face {face_id(A)} ({A['feature']}) and {face_id(B)} ({B['feature']}) at {tuple(_r(c[i], 2))}"})
        for q in lst:
            del q["c"]
        return lst

    if wmin:
        sel = opp & (d < wmin)
        found["thin_wall"] = spots(sel, np.argsort(np.where(opp, d, np.inf)))
    if wmax:
        found["thick_wall"] = spots(d > wmax, np.argsort(-d))


def _faces_of(ref: str) -> tuple[list[dict], dict]:
    if ref.lower().endswith(".json"):
        with open(ref, encoding="utf-8") as f:
            j = json.load(f)
        return j["faces"], j["summary"]
    with part_from(ref) as d:
        extract.part_doc(d)
        return extract.faces(d), basics(d)


@op(long=True)
def compare_models(base: str, new: str = "", tol: float = 0.02, top: int = 12) -> dict:
    """Changed faces between two versions, with their feature names.

    base, new: a file (ipt, stp ...), an open document, or the detail file of an earlier check_model; new empty = active part.
    A face is unchanged when type, box and root of the area agree within tol (mm).
    """
    a, sa = _faces_of(base)
    b, sb = _faces_of(new)
    ch, gone = geom.match_faces(a, b, tol)
    FLAGS[:] = [{"label": f"C{n + 1}", "kind": "changed", "p": _r(_centre(b[j]["box"])), "text": face_line(b[j])} for n, j in enumerate(ch)]
    path = C.detail("compare", {"changed_or_new": [b[j] for j in ch], "removed": [a[i] for i in gone]})
    out = {"faces": [len(a), len(b)], "changed_or_new": len(ch), "removed": len(gone),
           "volume_mm3": [sa["volume_mm3"], sb["volume_mm3"], round(sb["volume_mm3"] - sa["volume_mm3"], 4)],
           "by_feature": dict(Counter(b[j]["feature"] for j in ch).most_common(15)),
           "removed_by_feature": dict(Counter(a[i]["feature"] for i in gone).most_common(15)),
           "show": [face_line(b[j], f" A={b[j]['area']:.3f}") for j in ch[:top]], "detail": path}
    if ch:
        bx = np.array([b[j]["box"] for j in ch])
        out["changed_box"] = _r([*bx[:, :3].min(axis=0), *bx[:, 3:].max(axis=0)], 2)
    return out


def _bodies(ref: str, stack) -> list:
    """Transient copies of the solid bodies of an occurrence of the active assembly, or of a part (see part_from)."""
    tb = C.app.TransientBRep
    act = C.app.ActiveDocument
    if act is not None and act.DocumentType == 12291:
        occ = act.ComponentDefinition.Occurrences
        for i in range(1, occ.Count + 1):
            o = occ.Item(i)
            if o.Name.lower() == ref.lower():
                out = []
                for k in range(1, o.Definition.SurfaceBodies.Count + 1):
                    b = o.Definition.SurfaceBodies.Item(k)
                    if b.IsSolid:
                        t = tb.Copy(b)
                        tb.Transform(t, o.Transformation)
                        out.append(t)
                return out
    d = stack.enter_context(part_from(ref))
    bs = extract.part_doc(d).ComponentDefinition.SurfaceBodies
    return [tb.Copy(bs.Item(k)) for k in range(1, bs.Count + 1) if bs.Item(k).IsSolid]


@op(long=True)
def clash(a: str, b: str, move: list[float] | None = None, rotate: list[float] | None = None, slide: list[float] | None = None,
          steps: int = 10, min_clearance: float = 0) -> dict:
    """Overlap volume and smallest gap between two parts, on the exact solids, also along a slide path.

    a, b: occurrence names in the active assembly, or files or open parts in their own coordinates ("" = active part).
    move: [x,y,z] mm shift of b. rotate: [ax,ay,az,deg] turn of b about an axis through the origin, before the shift.
    slide: [x,y,z] mm travel of b after that, checked at steps + 1 positions. min_clearance: smaller gaps are flagged.
    """
    tg, tb = C.app.TransientGeometry, C.app.TransientBRep
    mv, sl = np.array(move or [0, 0, 0], float), np.array(slide or [0, 0, 0], float)
    n = max(1, int(steps)) if slide else 0
    rows = []
    with contextlib.ExitStack() as st:
        A, B = _bodies(a, st), _bodies(b, st)
        if not A or not B:
            raise ToolError("no_body", f"no solid body in {'a' if not A else 'b'}")
        if rotate:
            m = tg.CreateMatrix()
            m.SetToRotation(np.radians(rotate[3]).item(), tg.CreateVector(*map(float, rotate[:3])), tg.CreatePoint(0, 0, 0))
            for q in B:
                tb.Transform(q, m)
        for k in range(n + 1):
            t = mv + sl * (k / n if n else 0)
            m = tg.CreateMatrix()
            m.SetTranslation(tg.CreateVector(*(t / 10).tolist()))
            vol, where, gap = 0.0, [], None
            for q in B:
                p = tb.Copy(q)
                tb.Transform(p, m)
                for r in A:
                    dist = C.app.MeasureTools.GetMinimumDistance(r, p)
                    dist = (dist[0] if isinstance(dist, tuple) else dist) * 10
                    gap = dist if gap is None else min(gap, dist)
                    if dist > 1e-6:
                        continue
                    x = tb.Copy(r)
                    try:
                        tb.DoBoolean(x, p, 74243)
                        v = x.Volume(1e-4) * 1000
                    except Exception as e:
                        if is_gone(e):
                            raise
                        v = 0.0  # Inventor refuses an intersection that is empty (touching parts)
                    if v > 1e-6:
                        vol += v
                        bx = x.RangeBox
                        where.append(_r([10 * getattr(pt, c) for pt in (bx.MinPoint, bx.MaxPoint) for c in "XYZ"], 2))
            rows.append({"shift": _r(t), "overlap_mm3": round(vol, 5), "gap_mm": round(gap, 5), **({"where": where} if where else {})})
            C.emit(f"position {k + 1} of {n + 1}")
    FLAGS[:] = [{"label": f"X{i + 1}", "kind": "clash", "p": _r(_centre(w)), "text": f"overlap at shift {q['shift']}"}
                for i, (q, w) in enumerate((q, w) for q in rows for w in q.get("where", []))]
    worst = max(rows, key=lambda q: q["overlap_mm3"])
    near = min(rows, key=lambda q: q["gap_mm"])
    hit = [q for q in rows if q["overlap_mm3"] > 0]
    out = {"clash": bool(hit), "positions": len(rows), "worst": worst, "smallest_gap": {"shift": near["shift"], "gap_mm": near["gap_mm"]}}
    if len(rows) > 1:
        out["clash_at"] = [q["shift"] for q in hit][:20]
        out["table"] = [[*(_r(q["shift"], 2)), q["overlap_mm3"], q["gap_mm"]] for q in rows][:30]
    if min_clearance:
        out["ok"] = not hit and near["gap_mm"] >= min_clearance
    if len(rows) > 30:
        out["detail"] = C.detail("clash", rows)
    return out
