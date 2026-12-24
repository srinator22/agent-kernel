"""Pictures of a part: named views, close-ups of findings, before and after at one camera, cut views.

The camera is a transient object, so the view on screen never moves. Cuts and coloured faces are made on a copy of the
body in a temporary hidden part that is closed at once; the model itself is not touched.
"""

import contextlib
import os
import time

import numpy as np

from . import checks, extract, geom
from .core import C, op
from .safety import ToolError

VIEWS = {  # eye direction for z up: (right, back, up)
    "iso": (1, -1, 0.8), "iso_left": (-1, -1, 0.8), "iso_back": (-1, 1, 0.8), "iso_under": (1, -1, -0.8), "top": (0, 0, 1), "bottom": (0, 0, -1),
    "front": (0, -1, 0), "back": (0, 1, 0), "right": (1, 0, 0), "left": (-1, 0, 0),
}
BASIS = {  # up axis -> model axes of (right, back, up)
    "z": np.array([[1, 0, 0], [0, 1, 0], [0, 0, 1]], float), "y": np.array([[1, 0, 0], [0, 0, -1], [0, 1, 0]], float),
    "x": np.array([[0, 1, 0], [0, 0, 1], [1, 0, 0]], float),
}


def frame(view: str, up: str):
    """(direction to the eye, up vector) in model axes, for a named view or 'x,y,z' eye direction."""
    if up not in BASIS:
        raise ToolError("bad_input", "up must be x, y or z")
    B = BASIS[up]
    if view in VIEWS:
        e = np.array(VIEWS[view], float) @ B
    else:
        try:
            e = geom.direction(view)
        except ValueError:
            raise ToolError("bad_input", f"view '{view}' is not known. Use {', '.join(VIEWS)} or an eye direction 'x,y,z'") from None
    e = geom.unit(e)
    u = B[2] if abs(e @ B[2]) < 0.99 else B[1] * (1 if e @ B[2] > 0 else -1)
    r = geom.unit(np.cross(u, e))
    return e, np.cross(e, r), r


class Cam:
    """An orthographic camera in mm that also tells where a model point lands in the picture."""

    def __init__(self, view, up, box=None, at=None, width=0.0, size=(1200, 900)):
        self.e, self.u, self.r = frame(view, up)
        self.size = size
        asp = size[1] / size[0]
        if at is None:
            c = np.array([[box[i], box[j + 1], box[k + 2]] for i in (0, 3) for j in (0, 3) for k in (0, 3)])
            x, y = c @ self.r, c @ self.u
            self.t = np.mean([c.min(axis=0), c.max(axis=0)], axis=0)
            w = max(np.ptp(x), np.ptp(y) / asp) * 1.12
        else:
            self.t, w = np.array(at, float), width
        self.w = width or max(w, 1e-3)
        self.h = self.w * asp

    def pixel(self, p):
        d = np.asarray(p, float) - self.t
        return (self.size[0] * (0.5 + d @ self.r / self.w), self.size[1] * (0.5 - d @ self.u / self.h))

    def shoot(self, comp, path):
        app, to = C.app, C.app.TransientObjects
        tg = app.TransientGeometry
        c = to.CreateCamera()
        c.SceneObject = comp
        c.Perspective = False
        far = self.t + self.e * max(self.w, 50) * 10
        c.Eye = tg.CreatePoint(*(far / 10).tolist())
        c.Target = tg.CreatePoint(*(self.t / 10).tolist())
        c.UpVector = tg.CreateUnitVector(*self.u.tolist())
        c.SetExtents(self.w / 10, self.h / 10)
        c.ApplyWithoutTransition()
        white = to.CreateColor(255, 255, 255)
        c.SaveAsBitmap(path, self.size[0], self.size[1], white, white)


def _plane(section: str):
    """'x=12.5' or 'y=0,-' : (axis, value, side that is removed)."""
    try:
        head, _, side = section.replace(" ", "").partition(",")
        ax, v = head.split("=")
        return "xyz".index(ax.lower()), float(v), side or ""
    except ValueError:
        raise ToolError("bad_input", f"section '{section}' must look like 'x=12.5' or 'x=12.5,-' (side to remove)") from None


@contextlib.contextmanager
def _copy_with(doc, eye, section: str, hot: list[dict]):
    """ComponentDefinition of a temporary part: the solids of doc, cut, with the cut faces and the `hot` faces coloured."""
    app = C.app
    tb, tg, to = app.TransientBRep, app.TransientGeometry, app.TransientObjects
    active = app.ActiveDocument
    tmp = app.Documents.Add(12290, app.FileManager.GetTemplateFile(12290), False)
    try:
        comp = tmp.ComponentDefinition
        ax = None
        if section:
            ax, val, side = _plane(section)
            sign = {"+": 1, "-": -1}.get(side) or (1 if eye[ax] >= 0 else -1)
            box = np.array(checks.basics(doc)["box_mm"])
            lo, hi = box[:3] - 10, box[3:] + 10
            if not lo[ax] + 10 < val < hi[ax] - 10:
                raise ToolError("bad_input", f"section {section} is outside the part ({box[ax]:g} to {box[ax + 3]:g})")
            (lo if sign > 0 else hi)[ax] = val
        bs = doc.ComponentDefinition.SurfaceBodies
        for i in range(1, bs.Count + 1):
            b = bs.Item(i)
            if not b.IsSolid:
                continue
            t = tb.Copy(b)
            if ax is not None:
                bx = tg.CreateBox()
                bx.MinPoint, bx.MaxPoint = tg.CreatePoint(*(lo / 10).tolist()), tg.CreatePoint(*(hi / 10).tolist())
                try:
                    tb.DoBoolean(t, tb.CreateSolidBlock(bx), 74241)
                except Exception as e:
                    if checks.is_gone(e):
                        raise
                    continue  # this body lies fully in the removed half
            comp.Features.NonParametricBaseFeatures.Add(t)

        def paint(name, rgb):
            a = tmp.Assets.Add(99073, "Generic", name, name)
            a.Item("generic_diffuse").Value = to.CreateColor(*rgb)
            return a

        cap = paint("mcp_cap", (235, 120, 40)) if ax is not None else None
        red = paint("mcp_hot", (220, 40, 40)) if hot else None
        want = [(np.array(f["box"]), f["type"]) for f in hot]
        rows = extract.faces(tmp)
        n = 0
        for i in range(1, comp.SurfaceBodies.Count + 1):
            for f in comp.SurfaceBodies.Item(i).Faces:
                r = rows[n]
                n += 1
                q = np.array(r["box"])
                if cap is not None and abs(q[ax] - val) < 1e-4 and abs(q[ax + 3] - val) < 1e-4:
                    f.Appearance = cap
                elif red is not None and any(t == r["type"] and np.abs(b - q).max() < 0.02 for b, t in want):
                    f.Appearance = red
        yield comp
    finally:
        with contextlib.suppress(Exception):
            tmp.Close(True)
        if active is not None:
            with contextlib.suppress(Exception):
                active.Activate()


def _font(px):
    from PIL import ImageFont
    try:
        return ImageFont.truetype("arial.ttf", px)
    except OSError:
        return ImageFont.load_default(px)


def _annotate(path, cam, marks, title=""):
    from PIL import Image, ImageDraw
    im = Image.open(path).convert("RGB")
    d = ImageDraw.Draw(im)
    R = max(9, im.width // 90)
    ft = _font(max(14, im.width // 55))
    for m in marks:
        x, y = cam.pixel(m["p"])
        if not (0 <= x < im.width and 0 <= y < im.height):
            continue
        d.ellipse([x - R, y - R, x + R, y + R], outline=(220, 0, 0), width=3)
        d.text((x + R + 3, y - R - 6), m["label"], fill=(200, 0, 0), font=ft, stroke_width=3, stroke_fill="white")
    if title:
        d.text((10, 8), title, fill="black", font=ft, stroke_width=3, stroke_fill="white")
    im.save(path)
    return im


def _sheet(ims, cols):
    from PIL import Image
    w, h = ims[0].size
    rows = (len(ims) + cols - 1) // cols
    s = Image.new("RGB", (cols * w + (cols - 1) * 6, rows * h + (rows - 1) * 6), (90, 90, 90))
    for i, m in enumerate(ims):
        s.paste(m, ((i % cols) * (w + 6), (i // cols) * (h + 6)))
    return s


def _marks(mark: str) -> list[dict]:
    if not mark:
        return []
    if mark == "last":
        if not checks.FLAGS:
            raise ToolError("not_found", "no findings to mark: run check_model, compare_models or clash first")
        return checks.FLAGS
    if mark[0] == "[":
        import json
        pts = json.loads(mark)
        pts = pts if isinstance(pts[0], list) else [pts]
        return [{"label": str(i + 1), "p": p, "text": ""} for i, p in enumerate(pts)]
    hit = [f for f in checks.FLAGS if f["kind"] == mark or f["label"] == mark]
    if not hit:
        raise ToolError("not_found", f"no finding '{mark}'. Kinds: {sorted({f['kind'] for f in checks.FLAGS})}")
    return hit


@op(long=True)
def picture(view: str = "iso", up: str = "z", part: str = "", at: list[float] | None = None, width: float = 0, mark: str = "",
            closeups: int = 0, section: str = "", before: str = "", image: bool = False, size: int = 1000, path: str = "") -> dict:
    """Picture of a part; returns the file path, and a small image when image=true.

    view: iso, iso_left, iso_back, iso_under, top, bottom, front, back, left, right, or an eye direction "x,y,z";
      several with commas and names only give one sheet. up: vertical axis of the model (z, y or x).
    at + width: close-up of width mm around a point.   section: "x=12.5" cuts there (cut faces orange); "x=12.5,-" removes
      the lower side instead of the side near the eye.
    mark: "last" marks the findings of the last check, compare or clash; or one kind such as "sharp_inside", a label
      such as "S1", or points "[[x,y,z],...]". closeups=N: a sheet of close-ups of the first N marked places.
    before: file or open part of the earlier version: both at the same camera side by side, changed faces red.
    """
    marks = _marks(mark)
    W = int(min(max(size, 200), 3000))
    sz = (W, W * 3 // 4)
    out = os.path.abspath(path) if path else C.path("out", f"pic_{time.strftime('%H%M%S')}_{time.time_ns() // 1000000 % 1000:03d}.png")
    if os.path.exists(out):
        raise ToolError("exists", f"{out} exists. Choose a new name.")
    os.makedirs(os.path.dirname(out), exist_ok=True)
    if C.kind == "owner" and (section or before):
        raise ToolError("read_only", "cut views and before/after need temporary parts: open a copy in a private session")
    info: dict = {"path": out}
    names = [v.strip() for v in view.split(",")] if all(v.strip() in VIEWS for v in view.split(",")) else [view]
    with checks.part_from(part) as doc:
        if doc.DocumentType == 12290:
            box = checks.basics(doc).get("box_mm")
        else:
            rb = doc.ComponentDefinition.RangeBox
            box = [getattr(p, c) * 10 for p in (rb.MinPoint, rb.MaxPoint) for c in "XYZ"]
        if not box:
            raise ToolError("no_body", "nothing to show: the part has no body")
        if before:
            with checks.part_from(before) as old:
                fo, fn = extract.faces(old), extract.faces(doc)
                ch, gone = geom.match_faces(fo, fn)
                bo = checks.basics(old)["box_mm"]
                full = [min(a, b) for a, b in zip(box[:3], bo[:3])] + [max(a, b) for a, b in zip(box[3:], bo[3:])]
                ims = []
                for v in names:
                    cam = Cam(v, up, full, at, width, sz)
                    for d, hot, t in ((old, [fo[i] for i in gone], "before"), (doc, [fn[j] for j in ch], "after")):
                        with _copy_with(d, cam.e, section, hot) as comp:
                            cam.shoot(comp, out)
                        ims.append(_annotate(out, cam, marks if t == "after" else [], f"{t} {v}".strip()))
                im = _sheet(ims, 2)
                info["changed_faces"], info["removed_faces"] = len(ch), len(gone)
        else:
            jobs = []
            if closeups:
                if not marks:
                    raise ToolError("bad_input", "closeups needs mark='last' or points")
                diag = float(np.linalg.norm(np.array(box[3:]) - np.array(box[:3])))
                w = width or max(diag / 12, 2)
                sz = (sz[0] // 2, sz[1] // 2)
                jobs = [(Cam(names[0], up, None, m["p"], w, sz), [m], m["label"]) for m in marks[:min(closeups, 12)]]
            else:
                jobs = [(Cam(v, up, box, at, width, sz), marks, v if len(names) > 1 else "") for v in names]
            ctx = _copy_with(doc, jobs[0][0].e, section, []) if section else contextlib.nullcontext(doc.ComponentDefinition)
            ims = []
            with ctx as comp:
                for cam, ms, t in jobs:
                    cam.shoot(comp, out)
                    ims.append(_annotate(out, cam, ms, t))
            im = ims[0] if len(ims) == 1 else _sheet(ims, 2 if len(ims) < 5 else 3)
    im.save(out)
    if marks:
        info["marks"] = {m["label"]: m.get("text", "") for m in (marks[:closeups] if closeups else marks[:8])}
        if len(marks) > 8 and not closeups:
            info["more_marks"] = len(marks) - 8
    if image:
        small = im.copy()
        small.thumbnail((640, 640))
        p = os.path.splitext(out)[0] + "_small.jpg"
        small.save(p, quality=80)
        info["_image"] = p
    return info
