"""Sessions with real worker processes and a fake Inventor (a sleeping process)."""

import os
import subprocess
import time

import pytest

from src import winproc
from src.manager import Manager
from src.safety import ToolError


@pytest.fixture()
def make(tmp_path, monkeypatch):
    monkeypatch.setenv("INVENTOR_MCP_HOME", str(tmp_path))
    ms = []

    def go(cls="FakeCom", **lim):
        m = Manager(f"tests.fake_inventor:{cls}", {"timeout": 20, "start": 30, "idle": 600, "exit_wait": 4, **lim})
        ms.append(m)
        return m
    yield go
    for m in ms:
        m.close_all()


def kind(fn, *a, **k):
    with pytest.raises(ToolError) as e:
        fn(*a, **k)
    return e.value.kind


def py(m, code, s="", **k):
    args = {"code": code, **{n: k.pop(n) for n in ("guard", "unlock") if n in k}}
    return m.call(s, "execute_python", args, **k)


BOX = "from tests.fake_inventor import Body, Feature\nd=app.new('a.ipt')\nd.ComponentDefinition.SurfaceBodies.items.append(Body(1000))"


def gone(pid, born, wait=10):
    end = time.time() + wait
    while winproc.alive(pid, born) and time.time() < end:
        time.sleep(0.1)
    return not winproc.alive(pid, born)


def test_private_session_life(make):
    m = make()
    assert kind(m.call, "", "status", {}) == "no_session"
    s = m.open("a")
    assert winproc.alive(s.pid, s.born) and [i["pid"] for i in m._reg()] == [s.pid]
    assert "no document" in m.call("", "status", {})
    assert py(m, "x = 41") == "(ok, no output)"
    assert py(m, "print(x + 1)") == "42"
    out = m.close("a")
    assert "ended" in out and gone(s.pid, s.born) and m._reg() == []


def test_name_needed_with_two_sessions(make):
    m = make(max_private=2)
    m.open("a"), m.open("b")
    assert kind(m.call, "", "status", {}) == "ambiguous"
    py(m, "x = 1", "a")
    assert kind(py, m, "print(x)", "b") == "python_error"
    assert kind(m.open, "c") == "limit"
    assert kind(m.open, "a") == "exists"


def test_guard_rolls_back(make):
    m = make()
    m.open()
    py(m, BOX)
    add = "comp.SurfaceBodies.items.append(Body(5)); print('made')"
    with pytest.raises(ToolError) as e:
        py(m, add)
    assert e.value.kind == "rolled_back" and "1 -> 2" in str(e.value) and "made" in str(e.value)
    assert py(m, "print(comp.SurfaceBodies.Count, app.TransactionManager.log[-1])") == "1 abort"
    assert kind(py, m, "comp.Features.items.append(Feature('F1', 11781))") == "rolled_back"
    assert kind(py, m, "body.v += 500", guard="max_dv=400") == "rolled_back"
    assert py(m, "print(body.v)") == "1000"
    py(m, "body.v += 300", guard="max_dv=400")
    py(m, add, guard="allow=bodies")
    assert py(m, "print(comp.SurfaceBodies.Count, body.v)") == "2 1300"
    with pytest.raises(ToolError) as e:
        py(m, "body.v = 7\nraise ValueError('no')")
    assert "line 2" in str(e.value) and "rolled back" in str(e.value)
    assert py(m, "print(body.v)") == "1300"


def test_block_list_stops_code_first(make):
    m = make()
    m.open()
    with pytest.raises(ToolError) as e:
        py(m, "print('ran')\nx.AddVariableRadiusEdgeSet(1, 2, 3)")
    assert e.value.kind == "blocked" and "Nothing was run" in str(e.value)


def test_timeout_then_late_answer(make):
    m = make()
    m.open()
    with pytest.raises(ToolError) as e:
        py(m, "import time\ntime.sleep(2.5); print('late')", timeout=1)
    assert e.value.kind == "timeout" and "<mcp>:2" in str(e.value)
    assert kind(m.call, "", "status", {}) == "busy"
    assert m.wait("", 10) == "late"
    assert "no document" in m.call("", "status", {})


def test_hang_then_restart(make):
    m = make()
    s = m.open("a")
    assert kind(py, m, "import time; time.sleep(60)", timeout=1) == "timeout"
    n = m.restart("a")
    assert gone(s.pid, s.born) and n.pid != s.pid
    assert "no document" in m.call("a", "status", {})


def test_crash_is_reported_and_restart_works(make):
    m = make()
    s = m.open("a")
    with pytest.raises(ToolError) as e:
        py(m, "app.crash()")
    assert e.value.kind == "inventor_gone" and "restart" in str(e.value)
    assert kind(m.call, "a", "status", {}) == "session_dead"
    assert m.restart("a").pid != s.pid


def test_killed_inventor_is_noticed(make):
    m = make()
    s = m.open("a")
    winproc.terminate(s.pid, s.born)
    assert kind(m.call, "", "status", {}) == "inventor_gone"


def test_idle_close_keeps_unsaved_work(make):
    m = make(idle=2)
    s = m.open("a")
    py(m, "app.new('b.ipt').Dirty = True", guard="off")
    assert gone(s.pid, s.born, 15)
    end = time.time() + 5
    while s.state != "closed" and time.time() < end:
        time.sleep(0.1)
    assert "idle" in s.why and "recovered" in s.why
    assert kind(m.call, "a", "status", {}) == "session_closed"


def test_server_exit_quits_instances(make):
    m = make()
    s = m.open("a")
    m.close_all()
    assert gone(s.pid, s.born) and m._reg() == []


def test_reap_only_registered_orphans(make):
    m = make()
    exe = getattr(__import__("sys"), "_base_executable")
    a, b = (subprocess.Popen([exe, "-c", "import time; time.sleep(60)"]) for _ in range(2))
    try:
        ba, bb = winproc.created(a.pid), winproc.created(b.pid)
        rec = {"pid": a.pid, "born": ba, "server": 4, "server_born": 1, "session": "x"}
        live = {"pid": b.pid, "born": bb, "server": os.getpid(), "server_born": m.born, "session": "y"}
        m._reg(lambda _: [rec, live])
        assert m.reap() == [a.pid]
        assert not winproc.alive(a.pid, ba) and winproc.alive(b.pid, bb)
        assert not winproc.terminate(b.pid, bb + 1)  # a reused pid is never ended
    finally:
        a.kill(), b.kill()
        m._reg(lambda _: [])


def test_owner_attach_rules(make):
    m = make("FakeCom")
    with pytest.raises(ToolError) as e:
        m.open("owner", "owner")
    assert e.value.kind == "not_found" and "Nothing was started" in str(e.value)


def test_owner_out_of_reach_is_said_and_no_other_is_taken(make):
    with pytest.raises(ToolError) as e:
        make("FakeHiddenFirst").open("owner", "owner")
    assert e.value.kind == "not_reachable" and "77" in str(e.value)


def test_owner_is_read_only(make):
    m = make("FakeOwner")
    s = m.open("owner", "owner")
    assert kind(m.call, "", "extrude", {}) == "read_only"
    assert kind(m.call, "", "open_document", {"path": "C:/x"}) == "read_only"
    assert "owner.ipt" in m.call("", "document", {})
    assert kind(m.call, "", "document", {"action": "close"}) == "read_only"
    assert kind(py, m, "import win32com") == "read_only"
    m.call("", "_unlock", {"on": True})
    assert py(m, "body.v += 1; print(body.v)") == "1001"
    m.call("", "_unlock", {"on": False})
    assert kind(m.call, "", "extrude", {}) == "read_only"
    out = m.close("owner")
    assert "keeps running" in out and winproc.alive(s.pid, s.born)
    winproc.terminate(s.pid, s.born)


def test_copy_is_opened_not_the_original(make, tmp_path):
    m = make()
    m.open()
    p = tmp_path / "part.ipt"
    p.write_text("x")
    assert "working copy" in m.call("", "open_document", {"path": str(p)})
    d = m.listing()[0]["documents"][0]
    assert d["copy_of"] == str(p) and d["path"] != str(p)
    m.call("", "open_document", {"path": str(p)})
    m.call("", "open_document", {"path": str(p), "original": True})
    paths = [d["path"] for d in m.listing()[0]["documents"]]
    assert len(set(paths)) == 3 and paths[2] == str(p)


def test_jobs(make):
    m = make()
    m.open("a")
    j = m.job_start("", "execute_python", {"code": "import time; time.sleep(1.5); print('done')"})
    assert m.job_view(j["id"])["state"] == "running"
    assert kind(m.call, "", "status", {}) == "busy"
    assert m.job_view(j["id"], 10)["state"] == "done" and m.jobs[j["id"]]["result"] == "done"
    j = m.job_start("", "execute_python", {"code": "1/0"})
    assert m.job_view(j["id"], 10)["state"] == "failed"
    assert "no document" in m.call("", "status", {})


def test_bad_arguments(make):
    m = make()
    m.open()
    assert kind(m.call, "", "extrude", {"dist": 3}) == "bad_input"
    assert kind(m.call, "", "nothing", {}) == "bad_input"


def test_heavy_imports_do_not_hang(make):
    # numpy looked at stdin while the reader thread waited on it: the worker hung for good (found live, 2026-12-22)
    m = make()
    m.open()
    code = "import numpy, scipy.spatial, subprocess, sys; subprocess.run([sys.executable, '-c', 'input']); print('ok')"
    assert py(m, code, timeout=60) == "ok"


def test_private_inventor_dies_with_its_worker(make):
    """A killed server tree (task manager, client stop) must not leave a hidden Inventor behind."""
    m = make()
    s = m.open("a")
    s.proc.kill()
    assert gone(s.pid, s.born)
    assert kind(m.call, "a", "status", {}) == "session_dead"


def test_a_dialog_is_reported_as_blocked(make):
    m = make()
    s = m.open("a")
    t = time.time()
    with pytest.raises(ToolError) as e:
        py(m, "app.dialog()", timeout=15)
    assert e.value.kind == "dialog" and "DWG Drawing File Export Options" in str(e.value) and "BLOCKED" in str(e.value)
    assert time.time() - t < 10  # said at once, not only at the time limit
    assert kind(m.call, "a", "status", {}) == "dialog" and kind(m.wait, "a", 1) == "dialog"
    assert m.listing()[0]["blocked_by_window"]
    assert m.restart("a").pid != s.pid and "no document" in m.call("a", "status", {})


def test_a_job_ends_when_a_dialog_blocks_it(make):
    m = make()
    m.open("a")
    j = m.job_start("", "execute_python", {"code": "app.dialog()"})
    v = m.job_view(j["id"], 10)
    assert v["state"] == "failed" and "BLOCKED" in m.jobs[j["id"]]["result"]


def test_only_dialogs_count_as_windows():
    """Real windows of this process, placed off the screen."""
    import win32gui
    wc = win32gui.WNDCLASS()
    wc.lpszClassName, wc.lpfnWndProc = "McpTestWindow", {}
    win32gui.RegisterClass(wc)
    vis, cap = 0x10000000, 0x00C00000
    d = win32gui.CreateWindow("McpTestWindow", "Options", vis | cap, -30000, -30000, 200, 100, 0, 0, 0, None)
    h = win32gui.CreateWindow("McpTestWindow", "", vis | 0x80000000, -30000, -30000, 200, 100, 0, 0, 0, None)  # untitled helper
    w = winproc.DialogWatch(os.getpid(), modal_s=4, any_s=30)
    try:
        assert w.tick(0) == []  # hidden at once, not yet called blocking
        assert not win32gui.IsWindowVisible(d) and win32gui.IsWindowVisible(h)
        win32gui.SetWindowText(d, "50% Updating")
        assert w.tick(29) == []  # a progress window changes its title: the time starts again
        assert w.tick(50) == [] and w.tick(60) == ["50% Updating"]
        assert w.tick(70) == []  # said once
    finally:
        win32gui.DestroyWindow(d), win32gui.DestroyWindow(h)
