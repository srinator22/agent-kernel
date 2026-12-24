"""Rules that need no process: block list, read-only view, guard."""

import pytest

from src import safety
from src.safety import ReadOnly, ToolError

BL = [{"name": "AddVariableRadiusEdgeSet", "reason": "crashes Inventor"}]


@pytest.mark.parametrize("code", [
    "fd.AddVariableRadiusEdgeSet(ec, 1, 2)",
    "fd.addvariableradiusedgeset(ec, 1, 2)",
    "getattr(fd, 'AddVariableRadiusEdgeSet')(ec, 1, 2)",
    "exec('fd.AddVariableRadiusEdgeSet(1)')",
    "f = fd.AddVariableRadiusEdgeSet",
])
def test_blocked_code(code):
    with pytest.raises(ToolError) as e:
        safety.check_code(code, BL)
    assert e.value.kind == "blocked" and "crashes" in str(e.value)


@pytest.mark.parametrize("code", ["fd.AddConstantRadiusEdgeSet(ec, 1)", "x = 'AddVariableRadiusEdgeSets'", "bad syntax ("])
def test_free_code(code):
    safety.check_code(code, BL)


@pytest.mark.parametrize("code", ["d.SaveAs('C:/a.dwg', True)", "d.SaveAs(t + '.dxf', True)", "a.ShowSaveCopyAsOptions(m, c, o)"])
def test_calls_that_open_a_window(code):
    with pytest.raises(ToolError) as e:
        safety.check_code(code)
    assert e.value.kind == "blocked" and "window" in str(e.value)
    safety.check_code("d.SaveAs('C:/a.ipt', True)")


def test_shipped_list_has_the_crash_entry():
    e = safety.blocked("AddVariableRadiusEdgeSet", safety.load_blocklist())
    assert "2026-12-22" in e["reason"]


def test_add_block(tmp_path, monkeypatch):
    monkeypatch.setenv("INVENTOR_MCP_HOME", str(tmp_path))
    with pytest.raises(ToolError):
        safety.add_block("Bad", "x")
    safety.add_block("DoCrash", "it crashed Inventor")
    with pytest.raises(ToolError):
        safety.check_code("a.DoCrash()")


def test_runtime_guard_stops_dynamic_names():
    from win32com.client import dynamic
    safety.install_runtime_guard()
    obj = dynamic.CDispatch.__new__(dynamic.CDispatch)  # no COM server behind it: the guard acts before any call
    with pytest.raises(ToolError) as e:
        getattr(obj, "AddVariable" + "RadiusEdgeSet")
    assert e.value.kind == "blocked"


class Com:
    _oleobj_ = 1

    def __init__(self):
        self.Name, self.saved = "a", False

    def Item(self, i):
        return Com()

    def Save(self):
        self.saved = True

    def Frobnicate(self):
        self.saved = True

    @property
    def TransientGeometry(self):
        return Com()

    def Volume(self, t):
        return 2


def test_readonly_view():
    c = Com()
    r = ReadOnly(c)
    assert r.Name == "a" and isinstance(r.Item(1), ReadOnly) and r.Volume(1) == 2
    for bad in (lambda: r.Save, lambda: r.Frobnicate(), lambda: setattr(r, "Name", "b")):
        with pytest.raises(ToolError) as e:
            bad()
        assert e.value.kind == "read_only"
    assert c.Name == "a" and not c.saved
    r.TransientGeometry.Frobnicate()  # objects outside documents are free


@pytest.mark.parametrize("code", ["import win32com.client", "from pythoncom import x", "app._oleobj_", "app._ro_target"])
def test_readonly_code(code):
    with pytest.raises(ToolError):
        safety.check_readonly_code(code)


def st(v=100.0, n=1, **bad):
    return {"volume": v, "bodies": n, "bad": bad}


@pytest.mark.parametrize("g,b,a,bad", [
    ("", st(), st(150), 0),
    ("max_dv=40", st(), st(150), 1),
    ("max_dv=60", st(), st(150), 0),
    ("", st(), st(n=2), 1),
    ("allow=bodies", st(), st(n=2), 0),
    ("", st(0, 0), st(), 0),
    ("", st(), st(F1=11781), 1),
    ("", st(F1=11781), st(F1=11781), 0),
    ("allow=unhealthy", st(), st(F1=11781), 0),
])
def test_guard(g, b, a, bad):
    assert len(safety.guard_reasons(b, a, safety.parse_guard(g))) == bad


def test_guard_text_errors():
    for t in ("dv=3", "allow=everything"):
        with pytest.raises(ToolError):
            safety.parse_guard(t)
