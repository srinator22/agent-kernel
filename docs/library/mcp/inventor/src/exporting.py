"""Checked export: chosen tolerance, name with the version, never overwrite, read back and compare with the model."""

import os
import re

import numpy as np

from . import checks, extract
from .core import C, op
from .safety import ToolError

ADDINS = {"stp": "{90AF7F40-0C01-11D5-8E83-0010B541CD80}", "stl": "{533E9A98-FC3B-11D4-8E7E-0010B541CD80}",
          "pdf": "{0AC6FD96-2F4D-42CE-8BE0-8AEA580399E4}", "dxf": "{C24E3AC4-122E-11D5-8E91-0010B541CD80}",
          "dwg": "{C24E3AC2-122E-11D5-8E91-0010B541CD80}"}
DRAWING = 12292


def read_stl(path: str) -> dict:
    """Triangles, volume and box of a binary STL, and whether every edge is shared by exactly two triangles."""
    with open(path, "rb") as f:
        head = f.read(84)
        n = int(np.frombuffer(head[80:84], "<u4")[0])
        raw = f.read()
    if len(raw) != n * 50:
        raise ToolError("bad_export", f"{path} is not a complete binary STL")
    t = np.frombuffer(raw, dtype=np.dtype([("n", "<f4", 3), ("v", "<f4", (3, 3)), ("a", "<u2")]))["v"].astype(float)
    vol = float(np.einsum("ij,ij->i", t[:, 0], np.cross(t[:, 1], t[:, 2])).sum() / 6)
    _, ids = np.unique(t.reshape(-1, 3), axis=0, return_inverse=True)
    ids = ids.reshape(-1, 3)
    e = np.sort(np.concatenate([ids[:, [0, 1]], ids[:, [1, 2]], ids[:, [2, 0]]]), axis=1)
    cnt = np.unique(e, axis=0, return_counts=True)[1]
    return {"triangles": n, "volume_mm3": vol, "box_mm": [*t.min(axis=(0, 1)).tolist(), *t.max(axis=(0, 1)).tolist()],
            "closed": bool((cnt % 2 == 0).all())}


def _written(path: str) -> list[str]:
    """The file, or for DWG and DXF of a drawing with several sheets one file per sheet (<name>_Sheet_1.dwg)."""
    import glob
    stem, ext = os.path.splitext(path)
    return sorted(q for q in [path, *glob.glob(f"{glob.escape(stem)}_*{ext}")] if os.path.isfile(q) and os.path.getsize(q))


def write_stl(doc, path: str, dev: float) -> None:
    """Binary STL in mm from Inventor's own facets. The translator takes its accuracy in size-dependent units; a facet
    tolerance is a length, so the stated deviation is the one used."""
    parts = []
    for b in extract.bodies(doc):
        if not extract.g(b, "SurfaceBody.IsSolid"):
            continue
        _, _, v, _, t = extract.outs(b, "SurfaceBody.CalculateFacets", extract.FACETS, dev / 10)
        parts.append(np.asarray(v, float).reshape(-1, 3)[np.asarray(t, int).reshape(-1, 3) - 1] * 10)
    if not parts:
        raise ToolError("no_body", "no solid body to export")
    X = np.concatenate(parts)
    n = np.cross(X[:, 1] - X[:, 0], X[:, 2] - X[:, 0])
    n /= np.maximum(np.linalg.norm(n, axis=1), 1e-30)[:, None]
    a = np.zeros(len(X), dtype=np.dtype([("n", "<f4", 3), ("v", "<f4", (3, 3)), ("a", "<u2")]))
    a["n"], a["v"] = n, X
    with open(path, "wb") as f:
        f.write(b"binary STL, mm".ljust(80) + np.uint32(len(X)).tobytes() + a.tobytes())


def _save(doc, ext: str, path: str, opts: dict) -> dict:
    app = C.app
    add = app.ApplicationAddIns.ItemById(ADDINS[ext])
    if not add.Activated:
        add.Activate()
    to = app.TransientObjects
    ctx, o, med = to.CreateTranslationContext(), to.CreateNameValueMap(), to.CreateDataMedium()
    ctx.Type = 13059
    names = []
    if add.HasSaveCopyAsOptions(doc, ctx, o):
        names = [o.Name(i) for i in range(1, o.Count + 1)]
    for k, v in opts.items():
        if k == "Export_Acad_IniFile" and k not in names:
            o.Add(k, v)
            continue
        if names and k not in names:
            raise ToolError("bad_export", f"this Inventor has no {ext} option {k}: {names}")
        # Value(name) = v needs a property put with an argument
        ob = o._oleobj_
        ob.Invoke(ob.GetIDsOfNames(0, "Value"), 0, 4, False, k, v)
    med.FileName = path
    was = app.SilentOperation
    app.SilentOperation = True
    try:
        add.SaveCopyAs(doc, ctx, o, med)  # never SaveAs: for DWG and DXF that opens an options window
    finally:
        app.SilentOperation = was
    if not _written(path):
        raise ToolError("bad_export", f"Inventor wrote no file {path}")
    return {k: o.Value(k) for k in opts} if names else {}


def _ini(ext: str) -> str:
    """A session copy of Inventor's own DWG or DXF settings, with the zip packing off so that the file has its own name.
    Without a settings file the translator refuses a drawing, and SaveAs would open an options window."""
    import glob
    found = sorted(glob.glob(rf"C:\Users\Public\Documents\Autodesk\Inventor 20*\Design Data\DWG-DXF\export{ext}.ini"))
    if not found:
        raise ToolError("not_found", f"export{ext}.ini not found, so {ext} cannot be exported without a window. Use pdf.")
    with open(found[-1], "rb") as f:
        data = f.read()
    enc = "utf-16" if data[:2] in (b"\xff\xfe", b"\xfe\xff") else "mbcs"
    text = re.sub(r"(?m)^USE TRANSMITTAL=\w+", "USE TRANSMITTAL=No", data.decode(enc))
    p = C.path("tmp_ini", f"export{ext}.ini")
    with open(p, "wb") as f:
        f.write(text.encode(enc))
    return p


def read_pdf(path: str) -> dict:
    """Pages and number of drawn lines, curves and rectangles in a PDF written by Inventor."""
    import zlib
    with open(path, "rb") as f:
        b = f.read()
    if b[:5] != b"%PDF-" or b"%%EOF" not in b[-64:]:
        raise ToolError("bad_export", f"{path} is not a complete PDF")
    parts = [b]
    for m in re.finditer(rb"stream\r?\n(.*?)endstream", b, re.S):
        try:
            parts.append(zlib.decompressobj().decompress(m[1]))
        except zlib.error:
            pass
    pages = sum(len(re.findall(rb"/Type\s*/Page(?![a-zA-Z])", q)) for q in parts)
    lines = sum(len(re.findall(rb"(?<=[\d.])\s+(?:l|c|v|y|re)(?=\s)", q)) for q in parts[1:])
    return {"pages": pages, "lines": lines}


def _check_drawing(files: list[str], ext: str, doc) -> dict:
    if ext == "pdf" and doc.DocumentType == DRAWING:
        sheets = [doc.Sheets.Item(i) for i in range(1, doc.Sheets.Count + 1)]
        sheets = [q for q in sheets if not q.ExcludeFromPrinting]
        got = read_pdf(files[0])
        views = sum(q.DrawingViews.Count for q in sheets)
        return {"ok": got["pages"] == len(sheets) and (got["lines"] > 0 or not views), "pages": [len(sheets), got["pages"]],
                "views": views, "lines_drawn": got["lines"]}
    ok = True
    for q in files:
        with open(q, "rb") as f:
            head = f.read(64)
        ok = ok and {"dwg": head[:4] == b"AC10", "dxf": b"SECTION" in head, "pdf": head[:5] == b"%PDF-"}[ext]
    if ext in ("dwg", "dxf"):
        ok = ok and len(files) in (1, doc.Sheets.Count)
    return {"ok": ok, "files": len(files), "note": "only the file type was checked, not the content"}


def _name(doc, name: str, version: str) -> str:
    stem = name or os.path.splitext(os.path.basename(doc.FullFileName or doc.DisplayName))[0]
    if version:
        v = str(version).strip().lstrip("vV")
        if not re.fullmatch(r"\d+", v):
            raise ToolError("bad_input", f"version '{version}' must be a number, as in Vault")
        stem = f"{re.sub(r' v[0-9]+$', '', stem)} v{v}"
    if re.search(r'[\\/:*?"<>|]', stem):
        raise ToolError("bad_input", f"'{stem}' has characters that a file name cannot hold")
    return stem


@op(long=True)
def export_checked(folder: str, formats: str = "stp", name: str = "", version: str = "", tolerance: float = 0.001, stl_deviation: float = 0.01,
                   protocol: str = "AP214", part: str = "") -> dict:
    """Export and read back. File: "<name> v<version>.stp" in folder; name empty = document name. Never overwrites.

    formats: stp, stl (parts); pdf, dxf, dwg (open drawing), several with commas. version: number given by the caller,
    for example the Vault version. tolerance: STEP fit tolerance in mm. stl_deviation: largest gap in mm between
    the STL mesh and the true surface.
    The answer compares solids, faces, volume and box with the model; ok=false means do not use the file.
    """
    folder = os.path.abspath(folder)
    fm = [f.strip().lower().replace("step", "stp") for f in formats.split(",")]
    if bad := [f for f in fm if f not in ADDINS]:
        raise ToolError("bad_input", f"formats {bad} not known. Use {', '.join(ADDINS)}")
    out: dict = {"ok": True, "files": {}}
    with checks.part_from(part) as doc:
        draw = doc.DocumentType == DRAWING
        for f in fm:
            if (f in ("pdf", "dxf", "dwg")) != draw and f != "pdf":
                raise ToolError("bad_input", f"{f} does not fit this document type")
        stem = _name(doc, name, version)
        paths = {f: os.path.join(folder, f"{stem}.{f}") for f in fm}
        if there := [q for f, p in paths.items() for q in (_written(p) if draw else [p]) if os.path.exists(q)]:
            raise ToolError("exists", f"{there} exist. An export is never overwritten: pass the next version.")
        os.makedirs(folder, exist_ok=True)
        ref = None
        if doc.DocumentType == 12290:
            ref = checks.basics(doc)
            ref["n"] = len(extract.faces(doc))
        for f, p in paths.items():
            C.emit(f"export {f}")
            opts: dict = {}
            if f == "stp":
                opts = {"ApplicationProtocolType": {"AP203": 2, "AP214": 3, "AP242": 5}[protocol.upper()], "export_fit_tolerance": tolerance, "IncludeSketches": False}
            elif f == "pdf" and draw:
                opts = {"Sheet_Range": 14082, "Launch_Viewer": 0}  # Inventor's default is the current sheet only
            elif f in ("dwg", "dxf"):
                opts = {"Export_Acad_IniFile": _ini(f)}
            if f == "stl":
                write_stl(doc, p, stl_deviation)
                used = {"deviation_mm": stl_deviation}
            else:
                used = _save(doc, f, p, opts)
            files = _written(p) if draw else [p]
            r: dict = {"path": files[0] if len(files) == 1 else files, "bytes": sum(map(os.path.getsize, files)), "options": used}
            if f == "stp" and ref:
                r.update(_check_step(p, ref, tolerance))
            elif f == "stl" and ref:
                r.update(_check_stl(p, ref, stl_deviation))
            else:
                r.update(_check_drawing(files, f, doc))
            out["files"][f] = r
            out["ok"] = out["ok"] and r["ok"]
    return out


def _boxdiff(a, b) -> float:
    return float(np.abs(np.subtract(a, b)).max())


def _check_step(path, ref, tol) -> dict:
    with checks.part_from(path) as d:
        if d.DocumentType != 12290:
            return {"ok": False, "note": "reads back as an assembly, not a part"}
        got = checks.basics(d)
    dv, db = got["volume_mm3"] - ref["volume_mm3"], _boxdiff(got["box_mm"], ref["box_mm"])
    ok = got["pieces"] == ref["pieces"] and abs(dv) <= max(1e-6 * abs(ref["volume_mm3"]), 0.001) and db <= max(tol, 0.001) * 2
    # a STEP writer may split or join closed faces, so the face count alone is reported, not judged
    return {"ok": ok, "pieces": [ref["pieces"], got["pieces"]], "faces": [ref["n"], got["faces"]], "volume_diff_mm3": round(dv, 5), "box_diff_mm": round(db, 5)}


def _check_stl(path, ref, dev) -> dict:
    s = read_stl(path)
    dv, db = s["volume_mm3"] - ref["volume_mm3"], _boxdiff(s["box_mm"], ref["box_mm"])
    ok = s["closed"] and abs(dv) <= 0.005 * abs(ref["volume_mm3"]) and db <= max(2 * dev, 0.02)
    return {"ok": ok, "closed": s["closed"], "triangles": s["triangles"], "volume_diff_mm3": round(dv, 4), "box_diff_mm": round(db, 5)}
