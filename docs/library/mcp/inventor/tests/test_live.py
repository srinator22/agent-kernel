"""Live tests on small blocks in ONE hidden Inventor that the test starts itself. Run: pytest -m live

They never attach to a running Inventor and never open files that they did not make.
"""

import json
import os

import pytest

from src import winproc
from src.manager import Manager
from src.safety import ToolError

pytestmark = pytest.mark.live

BLOCK = {"params": {"w": 80, "h": "w/2", "t": 20}, "steps": [
    {"sketch": {"plane": "XY", "items": [["rect", 0, 0, "=w", "=h"]]}, "extrude": {"distance": "=t"}, "name": "Base"},
    {"sketch": {"plane": "XY", "offset": "=t", "items": [["circle", 0, 0, 20]]},
     "extrude": {"distance": "=t/2", "direction": "negative", "operation": "cut"}, "name": "Pocket"}]}


@pytest.fixture(scope="module")
def m(tmp_path_factory):
    os.environ["INVENTOR_MCP_HOME"] = str(tmp_path_factory.mktemp("home"))
    man = Manager("", {"timeout": 90, "start": 180, "idle": 600, "cores": 2})
    others = winproc.inventor_pids()
    s = man.open("live")
    assert s.pid not in others
    yield man
    man.close_all()
    assert not winproc.alive(s.pid, s.born)
    os.environ.pop("INVENTOR_MCP_HOME")


@pytest.fixture()
def block(m):
    r = m.call("", "build", {"spec": BLOCK})
    yield r
    m.call("", "document", {"action": "close", "discard": True})


def err(m, op, args, **k):
    with pytest.raises(ToolError) as e:
        m.call("", op, args, **k)
    return e.value


def test_build_and_check(m, block):
    assert block["solids"] == 1 and block["volume_mm3"] == pytest.approx(80 * 40 * 20 - 3.14159265 * 1000, abs=.01)
    r = m.call("", "check_model", {"checks": "all", "pull": "+z", "wall_min": 11})
    assert r["pull"]["control"] == "passed" and r["pull"]["undercut_mm2"] == 0
    assert r["wall"]["thinnest_mm"] == pytest.approx(10, abs=1e-3) and r["findings"]["sharp_inside"] == 1
    r = m.call("", "check_model", {"pull": "+x"})
    assert r["pull"]["undercut_mm2"] == pytest.approx(3.14159 * (20 * 10 + 100), rel=.01)  # neither the pocket wall nor its floor can leave sideways


def test_guard_undoes_a_second_body(m, block):
    steps = [{"op": "create_sketch", "args": {"plane": "XY"}}, {"op": "draw_rectangle", "args": {"x": 200, "width": 10, "height": 10}}]
    m.call("", "batch", {"steps": steps})
    e = err(m, "extrude", {"distance": 5, "operation": "join"})
    assert e.kind == "rolled_back" and "1 -> 2" in str(e)  # Inventor puts the loose lump into the same body
    assert m.call("", "summary", {})["solids"] == 1
    m.call("", "extrude", {"distance": 5, "operation": "new"})
    assert m.call("", "summary", {})["solids"] == 2


def test_volume_limit(m, block):
    e = err(m, "fillet", {"radius": 5, "edge_indices": "4"}, guard="max_dv=10")
    assert e.kind == "rolled_back" and "volume" in str(e)
    assert m.call("", "summary", {})["volume_mm3"] == block["volume_mm3"]


def test_batch_is_atomic(m, block):
    good = {"op": "select", "args": {"direction": "+z", "expect": 4}, "as": "e"}
    e = err(m, "batch", {"steps": [good, {"op": "fillet", "args": {"radius": 3, "edge_indices": "$e.ids"}}, {"op": "fillet", "args": {"radius": 500, "edge_indices": "1"}}]})
    assert "step 3" in str(e)
    s = m.call("", "summary", {})
    assert s["features"] == 2 and s["volume_mm3"] == block["volume_mm3"]
    r = m.call("", "batch", {"steps": [good, {"op": "fillet", "args": {"radius": "=r", "edge_indices": "$e.ids"}}], "params": {"r": 3}})
    assert r["ok"] and r["undo"] == "one step"
    assert m.call("", "summary", {"known": s["stamp"]}) != "unchanged"
    s = m.call("", "summary", {})
    assert s["features"] == 3 and m.call("", "summary", {"known": s["stamp"]}) == "unchanged"


def test_names_survive_edits(m, block):
    f = m.call("", "select", {"kind": "face", "direction": "+z", "window": [-50, -50, 19, 50, 50, 21], "expect": 1})
    m.call("", "name_items", {"name": "top", "ids": f["ids"]})
    e = m.call("", "select", {"neighbour": "tag:top", "feature": "Pocket", "expect": 1})
    m.call("", "chamfer", {"distance": 1, "edge_indices": e["ids"]})
    t = m.call("", "select", {"kind": "face", "tag": "top", "expect": 1})
    assert "(0.0, 0.0, 20.0)" in t["show"][0]


def test_compare_clash_picture_export(m, block, tmp_path):
    base = m.call("", "check_model", {})["detail"]
    m.call("", "fillet", {"radius": 2, "edge_indices": m.call("", "select", {"feature": "Pocket", "convex": "concave", "expect": 1})["ids"]})
    r = m.call("", "compare_models", {"base": base})
    assert r["changed_or_new"] == 3 and r["by_feature"]["Fillet1"] == 1
    r = m.call("", "clash", {"a": "", "b": "", "move": [83, 0, 0], "slide": [-4, 0, 0], "steps": 2})
    assert [q[4] for q in r["table"]] == [3, 1, 0] and r["table"][2][3] == pytest.approx(1 * 40 * 20, rel=1e-6)
    p = m.call("", "picture", {"section": "y=0", "mark": "[[0,0,20]]", "image": True, "path": str(tmp_path / "a.png")})
    assert os.path.getsize(p["path"]) > 5000 and os.path.exists(p["_image"])
    a = {"folder": str(tmp_path), "formats": "stp,stl", "name": "part", "version": "2"}
    r = m.call("", "export_checked", a, 90)
    assert r["ok"] and os.path.basename(r["files"]["stp"]["path"]) == "part v2.stp" and r["files"]["stl"]["closed"]
    assert err(m, "export_checked", a).kind == "exists"
    docs = m.listing()[0]["documents"]
    assert len(docs) == 1  # every helper document is closed again


def test_copy_leaves_the_original_alone(m, block, tmp_path):
    p = str(tmp_path / "o.ipt")
    m.call("", "save_document", {"path": p})
    m.call("", "document", {"action": "close"})
    before = open(p, "rb").read()
    m.call("", "open_document", {"path": p})
    m.call("", "fillet", {"radius": 2, "edge_indices": "1"})
    m.call("", "save_document", {})
    assert open(p, "rb").read() == before


def test_sweep_as_job(m, tmp_path):
    f = tmp_path / "b.json"
    f.write_text(json.dumps(BLOCK))
    j = m.job_start("", "sweep", {"spec": str(f), "values": {"w": [60, 80], "t": [10, 20]}})
    v = m.job_view(j["id"], 120)
    assert v["state"] == "done", m.jobs[j["id"]]["result"]
    r = m.jobs[j["id"]]["result"]
    assert r["ok"] == 4 and os.path.exists(r["picture"])
    assert r["variants"][3]["volume_mm3"] == pytest.approx(80 * 40 * 20 - 3141.59, abs=.1)


def test_python_error_shows_signatures(m, block):
    e = err(m, "execute_python", {"code": "x = 1\ncomp.Features.ExtrudeFeatures.AddByDistanceExtentt(1)"})
    assert "line 2" in str(e) and "AddByDistanceExtent" in str(e)
    e = err(m, "execute_python", {"code": "getattr(app, 'AddVariable' + 'RadiusEdgeSet')"})  # stopped before any call
    assert e.kind == "blocked"


def test_old_tools_still_work(m, tmp_path):
    def do(op, k="", **a):
        return m.call("", op, a, guard=k)
    do("create_part")
    do("create_sketch", plane="XY")
    do("draw_closed_profile", points="[[0,0],[30,0],[30,8],[15,60],[0,60]]")
    assert "Revolve" in do("revolve", axis="Y")
    do("add_parameter", name="wid", expression="12")
    assert "wid" in do("set_parameter", name="wid", expression="14 mm") and '"wid"' in do("get_parameters")
    do("document", action="close", discard=True)
    do("create_part")
    do("create_sketch"), do("draw_circle", diameter=100), do("extrude", distance=10)
    assert "Hole" in do("hole", x=30, diameter=8)
    n = len(json.loads(do("list_features")))
    assert "6x" in do("circular_pattern", feature_index=n, count=6)
    v = m.call("", "summary", {})["volume_mm3"]
    assert v == pytest.approx(3.14159265 * (2500 - 6 * 16) * 10, rel=1e-5)
    do("suppress_feature", indices=str(n + 1))
    assert m.call("", "summary", {})["volume_mm3"] > v
    do("suppress_feature", indices=str(n + 1), suppressed=False)
    do("delete_feature", indices=str(n + 1))
    do("transaction", action="begin"), do("create_sketch"), do("draw_polygon", radius=10), do("extrude", distance=30)
    assert "rolled back" in do("transaction", action="abort")
    assert len(json.loads(do("list_features"))) == n
    p = str(tmp_path / "x.stp")
    assert "Exported" in do("export_document", path=p) and os.path.exists(p)
    assert err(m, "export_document", {"path": p}).kind == "exists"
    assert "faces" in do("inspect") and "[1]" in do("list_faces") and "[" in do("list_edges")
    do("document", action="close", discard=True)
    do("create_part")
    do("create_sketch"), do("draw_rectangle", width=60, height=40), do("extrude", distance=20)
    assert "M5" in do("hole_linear", face_axis="z", face_value=20, ref1_axis="x", ref1_value=-30, dist1=8, ref2_axis="y", ref2_value=-20, dist2=8,
                      diameter=5, tapped=True, depth=10)
    do("document", action="close", discard=True)
    do("create_part", template="sheet_metal")
    do("set_sheet_metal_thickness", thickness=1)
    do("create_sketch"), do("draw_rectangle", width=60, height=40), do("sheet_metal_face")
    e = m.call("", "select", {"direction": "+x", "min_size": 50, "top": 1})
    assert "Flange 15" in do("flange", edge_indices=e["ids"].split(",")[0], distance=15)
    do("document", action="close", discard=True)


def test_drawing_export(m, block, tmp_path):
    p = str(tmp_path / "part.ipt")
    m.call("", "save_document", {"path": p})
    code = ("part = doc\nd = app.Documents.Add(12292, app.FileManager.GetTemplateFile(12292), True)\n"
            "d.ActiveSheet.DrawingViews.AddBaseView(part, tg.CreatePoint2d(15, 15), 1, 10764, 32258)\nd.Sheets.Add()\nprint(d.DocumentType)")
    assert m.call("", "execute_python", {"code": code}) == "12292"
    try:
        for f in ("pdf", "dwg", "dxf"):
            r = m.call("", "export_checked", {"folder": str(tmp_path), "formats": f, "name": "draw", "version": "1"})
            assert r["ok"], r
            if f == "dwg":
                assert r["files"]["dwg"]["files"] == 2  # one per sheet
            assert err(m, "export_checked", {"folder": str(tmp_path), "formats": f, "name": "draw", "version": "1"}).kind == "exists"
            assert not m.sessions["live"].dialog, f
            if f == "pdf":
                q = r["files"]["pdf"]
                assert q["pages"] == [2, 2] and q["views"] == 1 and q["lines_drawn"] >= 4
    finally:
        if m.sessions["live"].dialog:
            m.restart("live")
    m.call("", "document", {"action": "close", "discard": True})
