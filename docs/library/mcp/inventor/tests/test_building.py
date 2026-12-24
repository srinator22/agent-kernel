"""Expressions, variables and the short feature form: no Inventor needed."""

import pytest

from src import registry
from src.building import evaluate, expand, fill, solve_params, variants
from src.exporting import _name, read_stl
from src.picking import parse_ids
from src.safety import ToolError

registry.load()


def test_evaluate():
    assert evaluate("w/2 + max(1, 3)", {"w": 10}) == 8
    assert evaluate("1 if w > 5 else 2", {"w": 10}) == 1
    for bad in ("__import__('os')", "w.x", "q", "1/0", "[1]", "w("):
        with pytest.raises(ToolError):
            evaluate(bad, {"w": 1})


def test_params_in_any_order():
    assert solve_params({"a": "b*2", "b": "=c+1", "c": 3}) == {"c": 3, "b": 4, "a": 8}
    assert solve_params({"a": "b*2", "b": 1}, {"b": 5})["a"] == 10
    with pytest.raises(ToolError, match="circle"):
        solve_params({"a": "b", "b": "a"})
    with pytest.raises(ToolError, match="unknown"):
        solve_params({"a": 1}, {"z": 2})


def test_fill():
    env = {"e": {"ids": "1,2", "show": ["x", {"y": 5}]}}
    assert fill({"a": "$e.ids", "b": ["=w*2", "n ${e.ids}"], "c": "$e.show.1.y"}, env, {"w": 3}) == {"a": "1,2", "b": [6, "n 1,2"], "c": 5}
    for bad in ("$q", "$e.nope", "$e.show.9"):
        with pytest.raises(ToolError):
            fill(bad, env, {})


def test_expand():
    s = expand([{"sketch": {"plane": "XY", "items": [["rect", 0, 0, 5, 6], ["profile", [[0, 0], [1, 0], [0, 1]]]]},
                 "extrude": {"distance": 3}, "name": "Base"}, {"op": "fillet", "args": {}}])
    assert [q["op"] for q in s] == ["create_sketch", "draw_rectangle", "_profile", "extrude", "_rename_last", "fillet"]
    assert s[1]["args"] == {"x": 0, "y": 0, "width": 5, "height": 6}
    for bad in ({"sketch": {}}, {"extrude": {}}, {"sketch": {"items": [["blob"]]}, "extrude": {}}):
        with pytest.raises(ToolError):
            expand([bad])


def test_variants():
    assert variants({"a": [1, 2], "b": 3}) == [{"a": 1, "b": 3}, {"a": 2, "b": 3}]


def test_ids():
    assert parse_ids("3, 2:5") == [(1, 3), (2, 5)]
    with pytest.raises(ToolError):
        parse_ids("a")


class D:
    DisplayName, FullFileName = "Part1", "C:/x/100-01 Bracket (A) v3.ipt"


def test_export_name():
    assert _name(D, "", "14") == "100-01 Bracket (A) v14"
    assert _name(D, "", "") == "100-01 Bracket (A) v3"
    assert _name(D, "b", "v2") == "b v2"
    for n, v in (("a/b", "1"), ("a", "x")):
        with pytest.raises(ToolError):
            _name(D, n, v)


def test_stl_reader_refuses_half_a_file(tmp_path):
    p = tmp_path / "a.stl"
    p.write_bytes(b" " * 80 + (5).to_bytes(4, "little") + b"\0" * 60)
    with pytest.raises(ToolError, match="complete"):
        read_stl(str(p))


def test_every_tool_has_shared_arguments():
    from src import server
    tools = server.mcp._tool_manager._tools
    for n in ("extrude", "fillet", "set_parameter", "batch"):
        assert {"session", "unlock"} <= set(tools[n].parameters["properties"])
    assert "guard" in tools["extrude"].parameters["properties"] and "unlock" not in tools["list_faces"].parameters["properties"]
    old = """execute_python reload_api inspect list_edges list_faces transaction connect status create_part save_document export_document
      create_sketch draw_rectangle draw_circle draw_line draw_polygon draw_closed_profile extrude revolve fillet chamfer hole hole_linear
      circular_pattern get_parameters set_parameter add_parameter set_sheet_metal_thickness sheet_metal_face flange sheet_metal_cut
      find_edge find_face list_features delete_feature suppress_feature""".split()
    assert not set(old) - set(tools)


def test_pdf_reader(tmp_path):
    import zlib
    from src.exporting import read_pdf
    p = tmp_path / "a.pdf"
    z = zlib.compress(b"q 0 0 m 10 0 l 10 5 l 0 0 5 5 re S Q")
    p.write_bytes(b"%PDF-1.6\n<< /Type /Pages >> << /Type /Page /Parent 3 0 R >> stream\n" + z + b"\nendstream\n%%EOF\n")
    assert read_pdf(str(p)) == {"pages": 1, "lines": 3}
    p.write_bytes(b"%PDF-1.6 half")
    with pytest.raises(ToolError):
        read_pdf(str(p))
