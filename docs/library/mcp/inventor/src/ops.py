"""Operations offered as MCP tools and as steps of batch, build and sweep. All lengths in millimeters.

Runs inside a session's worker process. C.inv is the high-level wrapper, C.app the pinned Inventor.
The docstrings are the tool descriptions the AI reads: keep them short.
"""

import json
import os
import re
import shutil

from . import safety
from .core import C, OPS, guarded_call, op, state  # noqa: F401
from .safety import ToolError


# ---------- Power tools (token savers) ----------

# code with these calls cannot run inside one transaction
_DOC_CALLS = re.compile(r"\.(Save\w*|Open\w*|Close\w*|StartTransaction|StartGlobalTransaction)\s*\(|Documents\.Add|transaction\(|create_part\(")


def _edges(text: str) -> list:
    """Edge ids for the wrapper: numbers on body 1, (body, index) on others."""
    from . import picking
    return [i if b == 1 else (b, i) for b, i in picking.resolve("edge", text)]


def _exec_ctx(readonly: bool) -> dict:
    import math
    app = safety.ReadOnly(C.app) if readonly else C.app
    inv = C.inv
    if readonly:
        inv = type(C.inv)()
        inv._app = app
    ctx = {"inv": inv, "math": math, "app": app, "tg": app.TransientGeometry, "doc": None, "comp": None, "body": None}
    try:
        ctx["doc"] = app.ActiveDocument
        if ctx["doc"] is not None:
            ctx["comp"] = ctx["doc"].ComponentDefinition
            ctx["body"] = ctx["comp"].SurfaceBodies.Item(1)
    except ToolError:
        raise
    except Exception:
        pass
    return ctx


@op(write=False, long=True)
def execute_python(code: str = "", path: str = "", guard: str = "", unlock: bool = False) -> str:
    """Run Python against the session's live Inventor. Give code, or path of a .py file (saves tokens on re-runs).

    Pre-bound objects (re-resolved on every call):
      inv  - wrapper with all high-level methods (mm)   app - Inventor.Application
      doc  - active document   comp - its ComponentDefinition   body - body 1 or None
      tg   - TransientGeometry   math - math module
      ops  - every tool of this server as a function, e.g. ops.select(kind="edge", feature="Fillet1")
    Variables persist between calls (one namespace per session). COM lengths are CENTIMETERS: divide mm by 10.
    Returns printed output, or the error with API signatures of the failing line.
    Checked against the block list before it runs. Changes roll back on an error or a bad result (see guard).
    Without unlock the owner session gets a read-only view.
    """
    import contextlib
    import io
    import sys
    import traceback

    if path:
        with open(path, encoding="utf-8") as f:
            code = f.read()
    if not code.strip():
        raise ToolError("bad_input", "give code or path")
    safety.check_code(code)
    readonly = C.kind == "owner" and not (unlock or C.unlocked)
    if readonly:
        safety.check_readonly_code(code)
    C.ns.update(_exec_ctx(readonly))
    if readonly:
        C.ns.pop("ops", None)
    else:
        C.ns["ops"] = _OpsProxy()
    fname = path or "<mcp>"
    buf = io.StringIO()

    def go():
        with contextlib.redirect_stdout(buf):
            exec(compile(code, fname, "exec"), C.ns)

    g = safety.parse_guard(guard)
    try:
        if readonly or g["off"] or C.depth:
            go()
        else:
            transact = not _DOC_CALLS.search(code)
            C.depth += 1
            try:
                guarded_call("execute_python", go, g, transact)
            finally:
                C.depth -= 1
    except ToolError as e:
        out = buf.getvalue().strip()
        if out and e.kind == "rolled_back":
            raise ToolError(e.kind, f"{e} Output was: {_short(out, 1500)}") from None
        raise
    except Exception as e:
        from .core import describe, is_gone
        if is_gone(e):
            raise
        partial = _short(buf.getvalue().strip(), 1500)
        raise ToolError("python_error", _explain(e, code, fname, sys.exc_info()[2], describe(e), traceback)
                        + (f"\nOutput before the error:\n{partial}" if partial else "")) from None
    return _short(buf.getvalue().strip(), 6000) or "(ok, no output)"


def _short(text: str, limit: int) -> str:
    """Cut long output, keep all of it in a file."""
    if len(text) <= limit:
        return text
    p = C.path("out", "python_output.txt")
    with open(p, "w", encoding="utf-8") as f:
        f.write(text)
    return text[:limit] + f"\n... ({len(text)} characters; all of it in {p})"


def _explain(e, code, fname, tb, text, traceback) -> str:
    """The failing lines of the user's code, plus real API signatures for the members named there."""
    lines = code.splitlines()
    out = [text]
    if isinstance(e, SyntaxError):
        return f"SyntaxError line {e.lineno}: {e.msg}: {(e.text or '').strip()}"
    last = ""
    for fr in traceback.extract_tb(tb):
        if fr.filename == fname and fr.lineno and fr.lineno <= len(lines):
            last = lines[fr.lineno - 1].strip()
            out.append(f"  line {fr.lineno}: {last}")
    out += getattr(e, "__notes__", [])
    if last:
        try:
            from . import apidocs
            out += ["  API: " + h for h in apidocs.hints(last)]
        except Exception:
            pass
    return "\n".join(out)


class _OpsProxy:
    """ops.<tool>(...) inside execute_python."""

    def __getattr__(self, name):
        if name not in OPS:
            raise AttributeError(f"no operation '{name}'. Known: {', '.join(sorted(OPS))}")
        return OPS[name].fn


# ---------- Documents ----------

@op()
def status() -> str:
    """Session state and active document in one line of JSON."""
    d = C.app.ActiveDocument
    if d is None:
        return f"Connected to Inventor {C.pid} ({C.kind}), no document is open."
    info = C.inv.get_document_info()
    info["session"], info["pid"] = C.name or C.kind, C.pid
    return json.dumps(info, ensure_ascii=False)


@op(write=True, guarded=False)
def open_document(path: str, original: bool = False) -> str:
    """Open a part, assembly or drawing. A private session opens a working copy, never the original.

    original=true opens the file itself (only when the owner asked for changes in place).
    Parts used by a copied assembly are still the original files: saving them is refused.
    """
    path = os.path.abspath(path)
    if not os.path.isfile(path):
        raise ToolError("not_found", f"no file {path}")
    target = path
    if C.kind == "private" and not original:
        stem, ext = os.path.splitext(os.path.basename(path))
        target = C.path("copies", stem + ext)
        k = 2
        while os.path.exists(target):
            target = C.path("copies", f"{stem} ({k}){ext}")
            k += 1
        shutil.copyfile(path, target)
        C.copies[target] = path
    doc = C.app.Documents.Open(target, True)
    doc.Activate()
    note = f"working copy {target} of {path}" if target != path else f"ORIGINAL {path}"
    return f"Opened {doc.DisplayName}: {note}"


@op(write=lambda a: a.get("action", "list") != "list", guarded=False)
def document(action: str = "list", name: str = "", discard: bool = False) -> str:
    """Handle open documents: list, activate, close. name = display name or path (part of it is enough).

    close refuses unsaved changes unless discard=true.
    """
    docs = [C.app.Documents.Item(i) for i in range(1, C.app.Documents.Count + 1)]
    if action == "list":
        return "\n".join(f"{d.DisplayName} | {d.FullFileName or 'not saved'}{' | unsaved changes' if d.Dirty else ''}" for d in docs) or "none open"
    hit = [d for d in docs if name.lower() in d.DisplayName.lower() or (name and name.lower() in d.FullFileName.lower())]
    exact = [d for d in hit if name.lower() in (d.DisplayName.lower(), d.FullFileName.lower())]
    hit = exact or hit
    if not name and action == "close" and C.app.ActiveDocument is not None:
        hit = [C.app.ActiveDocument]
    if len(hit) != 1:
        raise ToolError("not_found", f"'{name}' matches {len(hit)} open documents: {[d.DisplayName for d in docs]}")
    d = hit[0]
    label = d.DisplayName
    if action == "activate":
        d.Activate()
        return f"Active: {label}"
    if action == "close":
        if d.Dirty and not discard:
            raise ToolError("unsaved", f"{label} has unsaved changes. Save it, or pass discard=true.")
        d.Close(True)
        return f"Closed {label}"
    raise ToolError("bad_input", "action must be list, activate or close")


@op()
def inspect() -> str:
    """Compact snapshot of the active part: volume, bbox, faces/edges count,
    feature tree with names, sketches, sheet metal thickness. One call instead
    of several diagnostic queries."""
    return json.dumps(C.inv.inspect(), indent=1, ensure_ascii=False)


@op()
def list_edges(min_length: float = 0, max_count: int = 60) -> str:
    """Compact edge table of body 1: '[i] L=200.0 mid=(0.0,-225.0,0.8)' per line.
    Use to locate edges for flange/fillet/chamfer. min_length filters small edges (mm)."""
    return C.inv.list_edges(min_length=min_length, max_count=max_count)


@op()
def list_faces(min_area: float = 0, max_count: int = 60) -> str:
    """Compact face table of body 1: '[i] Plane A=90000 c=(0.0,225.0,12.5)' per line.
    Use to locate faces for sketching/cuts. min_area filters small faces (mm²)."""
    return C.inv.list_faces(min_area=min_area, max_count=max_count)


@op(write=True, guarded=False)
def transaction(action: str = "begin", name: str = "MCP batch") -> str:
    """Wrap multiple operations in one undo unit with rollback.

    Args:
        action: "begin" before a risky multi-step build, then "commit" on success
                or "abort" to roll back EVERYTHING since begin in one step.
        name: label shown in Inventor's undo list.
    """
    return C.inv.transaction(action, name)


@op(write=True, guarded=False)
def create_part(name: str = "", template: str = "metric") -> str:
    """Create a new empty part document.

    Args:
        name: Display name for the part (optional).
        template: Template type - "metric" (mm, default), "english" (inches), or full path to .ipt file.
    """
    return C.inv.create_part(name or None, template)


@op(write=True, guarded=False)
def save_document(path: str = "") -> str:
    """Save the active document.

    Args:
        path: Full file path to save as (e.g. "D:/parts/flange.ipt"). If empty, saves in place.
    """
    return C.inv.save_document(path or None)


@op(guarded=False)
def export_document(path: str, format: str = "STEP") -> str:
    """Export active document to another format.

    Args:
        path: Output file path (e.g. "D:/export/part.step").
        format: Export format - STEP, STL, SAT, or IGES.
    """
    return C.inv.export_document(path, format)


# ---------- Sketches ----------


@op(write=True)
def create_sketch(plane: str = "XY", face_index: int = 0, offset: float = 0) -> str:
    """Create a new sketch on a work plane, a body face, or an offset work plane.

    Args:
        plane: Work plane - XY, XZ, or YZ. Ignored if face_index > 0.
        face_index: Index of body face to sketch on (1-based). 0 = use work plane. Use list_faces() to locate.
        offset: mm - sketch on a hidden work plane parallel to 'plane' at this distance
                (positive = along plane normal: XY→+Z, XZ→+Y, YZ→+X). For ribs/bosses at a height.
    """
    fi = face_index if face_index > 0 else None
    return C.inv.create_sketch(plane, fi, offset)


@op(write=True)
def draw_rectangle(
    x: float = 0, y: float = 0,
    width: float = 100, height: float = 50,
    sketch_index: int = 0,
) -> str:
    """Draw a centered rectangle in a sketch. Dimensions in mm.

    Args:
        x: Center X coordinate in mm.
        y: Center Y coordinate in mm.
        width: Width in mm.
        height: Height in mm.
        sketch_index: Sketch number (0 = latest sketch).
    """
    idx = sketch_index if sketch_index > 0 else None
    return C.inv.draw_rectangle(x, y, width, height, idx)


@op(write=True)
def draw_circle(
    x: float = 0, y: float = 0,
    diameter: float = 50,
    sketch_index: int = 0,
    construction: bool = False,
) -> str:
    """Draw a circle in a sketch with an automatic diameter dimension. Dimensions in mm.

    Args:
        x: Center X coordinate in mm.
        y: Center Y coordinate in mm.
        diameter: Diameter in mm. A diameter constraint is added automatically.
        sketch_index: Sketch number (0 = latest sketch).
        construction: If True, draws a reference (construction) circle - not part of profile.
                      Useful for showing bolt PCD (pitch circle diameter) without cutting.
    """
    idx = sketch_index if sketch_index > 0 else None
    return C.inv.draw_circle(x, y, diameter, idx, construction)


@op(write=True)
def draw_line(
    x1: float = 0, y1: float = 0,
    x2: float = 100, y2: float = 0,
    sketch_index: int = 0,
    construction: bool = False,
) -> str:
    """Draw a line in a sketch. Coordinates in mm.

    Args:
        x1: Start X in mm.
        y1: Start Y in mm.
        x2: End X in mm.
        y2: End Y in mm.
        sketch_index: Sketch number (0 = latest sketch).
        construction: If True, line becomes a construction line (used as revolve axis, not part of profile).
    """
    idx = sketch_index if sketch_index > 0 else None
    return C.inv.draw_line(x1, y1, x2, y2, idx, construction)


@op(write=True)
def draw_polygon(
    x: float = 0, y: float = 0,
    radius: float = 25,
    sides: int = 6,
    sketch_index: int = 0,
) -> str:
    """Draw a regular polygon in a sketch. Dimensions in mm.

    Args:
        x: Center X in mm.
        y: Center Y in mm.
        radius: Circumscribed radius in mm.
        sides: Number of sides (e.g. 6 for hexagon).
        sketch_index: Sketch number (0 = latest sketch).
    """
    idx = sketch_index if sketch_index > 0 else None
    return C.inv.draw_polygon(x, y, radius, sides, idx)


@op(write=True)
def draw_closed_profile(
    points: str,
    sketch_index: int = 0,
) -> str:
    """Draw a closed profile (polygon) from connected points. All coordinates in mm.
    Lines share endpoints so Inventor recognizes the closed loop for extrude/revolve.

    Args:
        points: JSON array of [x,y] pairs in mm. Example: "[[0,0],[50,0],[25,40]]" for a triangle.
        sketch_index: Sketch number (0 = latest sketch).
    """
    import json as _json
    pts = _json.loads(points)
    idx = sketch_index if sketch_index > 0 else None
    return C.inv.draw_closed_profile(pts, idx)


# ---------- Features ----------


@op(write=True)
def extrude(
    distance: float = 10,
    direction: str = "positive",
    operation: str = "join",
    sketch_index: int = 0,
    extent_type: str = "distance",
) -> str:
    """Extrude a sketch profile to create 3D geometry. Distance in mm.

    Args:
        distance: Extrusion distance in mm. Ignored when extent_type="all".
        direction: Direction - positive, negative, or symmetric.
        operation: Boolean operation - join, cut, intersect, surface, or new.
        sketch_index: Sketch number to extrude (0 = latest sketch).
        extent_type: Extent type - "distance" (fixed distance, default) or "all" (through entire body).
    """
    idx = sketch_index if sketch_index > 0 else None
    return C.inv.extrude(distance, direction, operation, idx, extent_type=extent_type)


@op(write=True)
def revolve(
    angle: float = 360,
    axis: str = "Y",
    sketch_index: int = 0,
    operation: str = "join",
) -> str:
    """Revolve a sketch profile around a work axis to create or cut 3D geometry.

    PREFERRED workflow - no construction line needed in sketch:
      1. create_sketch("XY")
      2. draw_closed_profile([[0,0],[30,0],[30,8],[15,60],[0,60]])  ← profile only
      3. revolve(axis="Y", operation="join")

    For a revolve CUT (e.g. groove):
      1. create_sketch("XY")
      2. draw_closed_profile([[8,26],[15,26],[15,34],[8,34]])  ← groove cross-section
      3. revolve(axis="Y", operation="cut")

    Profile must be on one side of the axis (all X ≥ 0 when axis="Y").

    Args:
        angle: Revolution angle in degrees (360 = full revolution, default).
        axis: Rotation axis - "X", "Y", or "Z". Default "Y" for lathe parts on XY plane.
        sketch_index: Sketch number (0 = latest sketch).
        operation: Boolean operation - join (add material), cut (remove), intersect, or new.
    """
    idx = sketch_index if sketch_index > 0 else None
    return C.inv.revolve(angle, idx, axis, operation)


@op(write=True)
def fillet(radius: float = 2, edge_indices: str = "1") -> str:
    """Add fillet (rounded edge) to edges of the solid body. Radius in mm.

    Args:
        radius: Fillet radius in mm.
        edge_indices: indices as given by select or list_edges ("1,2,2:5" = body:index), or "tag:name".
    """
    indices = _edges(edge_indices)
    return C.inv.fillet(radius, indices)


@op(write=True)
def chamfer(distance: float = 2, edge_indices: str = "1") -> str:
    """Add chamfer (angled edge) to edges of the solid body. Distance in mm.

    Args:
        distance: Chamfer distance in mm.
        edge_indices: indices as given by select or list_edges ("1,2,2:5" = body:index), or "tag:name".
    """
    indices = _edges(edge_indices)
    return C.inv.chamfer(distance, indices)


@op(write=True)
def hole(
    x: float = 0, y: float = 0,
    diameter: float = 10,
    depth: float = 0,
    tapped: bool = False,
    pitch: float = 0,
) -> str:
    """Create a native Inventor HoleFeature. Dimensions in mm.
    Creates a proper Hole feature (not extrude cut) - works with circular_pattern.
    Supports both plain drilled holes and tapped (threaded) metric holes.

    Args:
        x: Hole center X in mm.
        y: Hole center Y in mm.
        diameter: Hole diameter in mm. For tapped holes this is the nominal thread diameter (e.g. 16 for M16).
        depth: Hole depth in mm. 0 = through-all (default).
        tapped: True = create tapped (threaded) hole with ISO Metric profile (6H). False = plain drilled hole.
        pitch: Thread pitch in mm (e.g. 2.0 for M16x2). 0 = auto-select standard coarse pitch.
    """
    p = pitch if pitch > 0 else None
    return C.inv.hole(x, y, diameter, depth, tapped, p)


@op(write=True)
def hole_linear(
    face_axis: str, face_value: float,
    ref1_axis: str, ref1_value: float, dist1: float,
    ref2_axis: str, ref2_value: float, dist2: float,
    diameter: float = 5.5,
    depth: float = 0,
    tapped: bool = False,
    pitch: float = 0,
    cbore_diameter: float = 0,
    cbore_depth: float = 0,
) -> str:
    """Hole placed parametrically from two edges of a face (Linear placement).
    Survives part resizing - hole keeps its distance from the edges.
    Drill direction resolved automatically (volume check).

    Args:
        face_axis/face_value: planar face to drill into, e.g. ("z", 25) = top face at Z=25mm.
        ref1_axis/ref1_value/dist1: first edge of that face + distance from it, e.g. ("x", -34.5, 8).
        ref2_axis/ref2_value/dist2: second edge + distance.
        diameter: hole diameter mm (or thread nominal if tapped, e.g. 5 for M5).
        depth: 0 = through-all, otherwise depth in mm.
        tapped: True = ISO metric thread 6H (standard coarse pitch unless pitch given).
        pitch: thread pitch mm (0 = auto standard coarse).
        cbore_diameter/cbore_depth: >0 adds counterbore seat (M5 ISO 4762: 10 and 5.5).
    """
    p = pitch if pitch > 0 else None
    return C.inv.hole_linear(face_axis, face_value, ref1_axis, ref1_value, dist1,
                           ref2_axis, ref2_value, dist2, diameter, depth,
                           tapped, p, cbore_diameter, cbore_depth)


@op(write=True)
def circular_pattern(
    feature_index: int,
    count: int = 8,
    angle: float = 360,
    axis: str = "Z",
) -> str:
    """Create a circular (rotational) pattern of a feature around a work axis.
    Ideal for bolt holes around a flange - one hole + circular_pattern instead of 8 holes.

    Args:
        feature_index: Index of the feature to pattern (from list_features()).
        count: Number of instances (total including the original).
        angle: Total span angle in degrees (360 = full circle).
        axis: Rotation axis - X, Y, or Z (default Z for flanges).
    """
    return C.inv.circular_pattern(feature_index, count, angle, axis)


# ---------- Parameters ----------


@op()
def get_parameters() -> str:
    """Get all parameters of the active document. Returns JSON list."""
    params = C.inv.get_parameters()
    return json.dumps(params, indent=2, ensure_ascii=False)


@op(write=True)
def set_parameter(name: str, expression: str) -> str:
    """Set a parameter value by name.

    Args:
        name: Parameter name (e.g. "d0", "width").
        expression: New value or expression (e.g. "50 mm", "d0 * 2").
    """
    return C.inv.set_parameter(name, expression)


@op(write=True)
def add_parameter(name: str, expression: str, units: str = "mm") -> str:
    """Add a new user parameter.

    Args:
        name: Parameter name (e.g. "flange_diameter").
        expression: Value or expression (e.g. "100", "width * 2").
        units: Units - mm, cm, m, deg, etc.
    """
    return C.inv.add_parameter(name, expression, units)


# ---------- Sheet Metal ----------


@op(write=True)
def set_sheet_metal_thickness(thickness: float = 0.8) -> str:
    """Set the active sheet metal style's thickness. Use after create_part(template="sheet_metal")."""
    return C.inv.set_sheet_metal_thickness(thickness)


@op(write=True)
def sheet_metal_face(sketch_index: int = 0) -> str:
    """Create a base Sheet Metal Face from a closed sketch profile.
    The first flat panel in a sheet metal part. Uses style's Thickness automatically."""
    idx = sketch_index if sketch_index > 0 else None
    return C.inv.sheet_metal_face(idx)


@op(write=True)
def flange(edge_indices: str, distance: float = 25, angle: float = 90) -> str:
    """Add a Sheet Metal Flange (bent wall) to one or more edges.

    Real sheet-metal feature (vs Extrude) - supports Flat Pattern unfolding,
    has proper bend radius, depth ties to Thickness.

    Args:
        edge_indices: Comma-separated edge indices (use find_edge to locate).
        distance: Flange height in mm (default 25 = Inventor default).
        angle: Bend angle in degrees (default 90 = perpendicular).
    """
    idx_list = _edges(edge_indices)
    return C.inv.flange(idx_list, distance, angle)


@op(write=True)
def sheet_metal_cut(sketch_index: int = 0) -> str:
    """Cut through the panel - depth = Thickness automatically (parametric!).
    Sketch should be on the panel face (not a work plane) for correct behavior.
    One sketch with multiple closed shapes = one Cut feature with multiple holes.
    """
    idx = sketch_index if sketch_index > 0 else None
    return C.inv.sheet_metal_cut(idx)


@op()
def find_edge(x: float = 0, y: float = 0, z: float = 0,
              use_x: bool = False, use_y: bool = False, use_z: bool = False,
              tolerance: float = 0.1) -> str:
    """Find an edge by its midpoint coordinates (mm). Returns edge index (string).
    Useful for flange - locate the edge to bend without printing all edges.

    Args:
        x/y/z: Target midpoint coordinates (mm).
        use_x/y/z: Set True for each coord that should be matched (False = ignored).
        tolerance: How close midpoint must be (mm). Default 0.1.
    """
    kwargs = {}
    if use_x: kwargs['x'] = x
    if use_y: kwargs['y'] = y
    if use_z: kwargs['z'] = z
    idx = C.inv.find_edge(tolerance=tolerance, **kwargs)
    return f"Edge {idx}"


@op()
def find_face(x: float = 0, y: float = 0, z: float = 0,
              use_x: bool = False, use_y: bool = False, use_z: bool = False,
              min_area: float = 100, tolerance: float = 0.5) -> str:
    """Find a planar face by its centroid coordinates (mm). Returns face index (string).
    Useful for sheet metal Cut - locate the outer panel face to sketch on.

    Args:
        x/y/z: Target centroid coordinates (mm).
        use_x/y/z: Set True for each coord that should be matched.
        min_area: Minimum area in mm² (filters tiny edge faces). Default 100.
        tolerance: Centroid match tolerance (mm). Default 0.5.
    """
    kwargs = {}
    if use_x: kwargs['x'] = x
    if use_y: kwargs['y'] = y
    if use_z: kwargs['z'] = z
    idx = C.inv.find_face(min_area=min_area, tolerance=tolerance, **kwargs)
    return f"Face {idx}"


# ---------- Query ----------


@op()
def list_features() -> str:
    """List all features in the active part. Returns JSON list."""
    features = C.inv.list_features()
    return json.dumps(features, indent=2, ensure_ascii=False)


@op(write=True)
def delete_feature(indices: str) -> str:
    """Delete one or more features by index. Use list_features() to find indices.

    Args:
        indices: Comma-separated feature indices to delete (e.g. "3,4,5"). Deletes in reverse order automatically.
    """
    idx_list = [int(i.strip()) for i in indices.split(",")]
    return C.inv.delete_feature(idx_list)


@op(write=True)
def suppress_feature(indices: str, suppressed: bool = True) -> str:
    """Suppress or unsuppress features (hide without deleting). Use list_features() to find indices.

    Args:
        indices: Comma-separated feature indices (e.g. "3,4,5").
        suppressed: True to suppress (hide), False to unsuppress (show).
    """
    idx_list = [int(i.strip()) for i in indices.split(",")]
    return C.inv.suppress_feature(idx_list, suppressed)
