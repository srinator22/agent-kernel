"""A small stand-in for Inventor. Its process is a real sleeping Python process, so pid checks and ending are real."""

import subprocess
import sys

import pywintypes

from src import winproc


class Coll:
    def __init__(self, items=()):
        self.items = list(items)

    @property
    def Count(self):
        return len(self.items)

    def Item(self, i):
        if isinstance(i, str):
            return next(x for x in self.items if x.Name == i)
        return self.items[i - 1]

    def __iter__(self):
        return iter(self.items)


class Feature:
    def __init__(self, name, health=11778):
        self.Name, self.HealthStatus, self.Suppressed, self.Type = name, health, False, 1


class Shell:
    IsVoid = False


class Body:
    IsSolid = True

    def __init__(self, vol_mm3):
        self.v = vol_mm3
        self.Faces, self.Edges, self.FaceShells = Coll(), Coll(), Coll([Shell()])

    def Volume(self, tol):
        return self.v / 1000


class Comp:
    def __init__(self):
        self.SurfaceBodies, self.Features, self.Sketches = Coll(), Coll(), Coll()


class Doc:
    DocumentType = 12290

    def __init__(self, name, path=""):
        self.DisplayName, self.FullFileName, self.Dirty = name, path, False
        self.ComponentDefinition = Comp()

    def Activate(self):
        self.app.ActiveDocument = self

    def Close(self, skip):
        self.app.Documents.items.remove(self)
        self.app.ActiveDocument = None

    def SaveAs(self, path, copy):
        with open(path, "w") as f:
            f.write("part")


class Txn:
    def __init__(self, mgr, doc):
        self.mgr, self.doc = mgr, doc
        c = doc.ComponentDefinition
        self.keep = [list(x.items) for x in (c.SurfaceBodies, c.Features)] + [[b.v for b in c.SurfaceBodies]]

    def End(self):
        self.mgr.log.append("end")

    def Abort(self):
        c = self.doc.ComponentDefinition
        c.SurfaceBodies.items, c.Features.items = self.keep[0], self.keep[1]
        for b, v in zip(self.keep[0], self.keep[2]):
            b.v = v
        self.mgr.log.append("abort")


class TxnMgr:
    def __init__(self):
        self.log = []

    def StartTransaction(self, doc, name):
        return Txn(self, doc)


class Docs(Coll):
    def Open(self, path, vis):
        return self.app.new(path.replace("\\", "/").split("/")[-1], path)

    def CloseAll(self, unref):
        self.items.clear()


class App:
    class SoftwareVersion:
        DisplayVersion = "fake"

    shown: list = []
    TransientGeometry = object()

    def dialog(self):
        """A call that opens an options window and waits for the user, as DWG SaveAs did on 2026-12-22."""
        import time
        App.shown = ["DWG Drawing File Export Options"]
        time.sleep(60)

    Ready = True

    def __init__(self, proc):
        self.proc = proc
        self.Visible, self.SilentOperation, self.ActiveDocument = True, False, None
        self.Documents = Docs()
        self.Documents.app = self
        self.TransactionManager = TxnMgr()

    def new(self, name, path=""):
        d = Doc(name, path)
        d.app = self
        self.Documents.items.append(d)
        self.ActiveDocument = d
        return d

    def Quit(self):
        self.proc.kill()

    def crash(self):
        self.proc.kill()
        self.proc.wait()
        raise pywintypes.com_error(-2147023174, "The RPC server is unavailable.", None, None)


def _spawn():
    # the base interpreter, so that the pid is the sleeping process itself
    return subprocess.Popen([getattr(sys, "_base_executable", sys.executable), "-c", "import time; time.sleep(300)"],
                            creationflags=subprocess.CREATE_NO_WINDOW)


class FakeCom:
    """Private instances start; no owner is running."""

    def start(self):
        p = _spawn()
        assert winproc.created(p.pid)
        return App(p), p.pid

    def leave_vault(self, app):
        pass

    def windows(self, pid):
        """Titles of windows the fake instance shows; each is seen once, like one that gets hidden."""
        w, App.shown = App.shown, []
        return w

    def running(self):
        return []

    def on_screen(self):
        return set()


class FakeOwner(FakeCom):
    """One visible Inventor and one hidden one of somebody else."""

    def running(self):
        a, b = _spawn(), _spawn()
        app = App(a)
        d = app.new("owner.ipt", "C:/x/owner.ipt")
        d.ComponentDefinition.SurfaceBodies.items.append(Body(1000))
        return [(app, a.pid, True), (App(b), b.pid, False)]


class FakeHiddenFirst(FakeCom):
    """The owner's Inventor (pid 77) is on screen, but Windows hands out a hidden one."""

    def running(self):
        b = _spawn()
        return [(App(b), b.pid, False)]

    def on_screen(self):
        return {77}
