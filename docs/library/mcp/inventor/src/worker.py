"""Worker process of one session: owns the COM connection to exactly one Inventor.

Input: one JSON object per line on stdin, first the session settings, then {id, op, args, guard, unlock}.
Output: one JSON object per line on the original stdout: {event: ...} or {id, ok, result | error}.
The main thread does all COM work. A reader thread sees the end of stdin (the server is gone) even while a COM
call hangs, and then ends the private Inventor by its pid. An Inventor that this process did not start is never ended.
"""

import importlib
import json
import os
import queue
import sys
import threading
import time
import traceback

from . import core, registry, safety, winproc
from .core import C
from .safety import ToolError


class RealCom:
    """The real Inventor. Tests replace this class (see tests/fake_inventor.py)."""

    CLSID = "{B6B5DC40-96E3-11D2-B774-0060B0F159EF}"

    def __init__(self):
        import pythoncom
        import win32com
        import win32com.client

        # own cache folder: a typed gen_py cache made by other scripts breaks plain dynamic access
        gen = os.path.join(safety.home(), "gen_py", f"{sys.version_info[0]}.{sys.version_info[1]}")
        os.makedirs(gen, exist_ok=True)
        win32com.__gen_path__ = gen
        import win32com.gen_py
        win32com.gen_py.__path__ = [gen]
        pythoncom.CoInitialize()
        self.com, self.client = pythoncom, win32com.client

    def _dynamic(self, app):
        from win32com.client import dynamic
        return dynamic.Dispatch(getattr(app, "_oleobj_", app))

    def pid_of(self, app) -> int:
        import win32process
        return win32process.GetWindowThreadProcessId(app.MainFrameHWND)[1]

    def start(self):
        before = winproc.inventor_pids()
        app = self._dynamic(self.client.DispatchEx("Inventor.Application"))
        pid = self.pid_of(app)
        if pid in before:
            raise ToolError("not_private", f"Windows handed over Inventor {pid}, which was already running. It was left alone.")
        return app, pid

    def windows(self, pid: int) -> list[str]:
        """Titles of dialogs that now wait for an answer. All dialogs are taken off the screen."""
        if getattr(self, "_watch", None) is None:
            self._watch = winproc.DialogWatch(pid)
        return self._watch.tick(time.time())

    def leave_vault(self, app) -> None:
        """Unload the Vault add-in in this instance only: working copies need no Vault, and it shows progress windows on
        the owner's screen. The add-in's own start-up setting is not changed."""
        for i in range(1, app.ApplicationAddIns.Count + 1):
            a = app.ApplicationAddIns.Item(i)
            try:
                if "vault" in a.DisplayName.lower() and a.Activated:
                    a.Deactivate()
            except Exception as e:
                print(f"add-in {i} not unloaded: {e}", file=sys.stderr)

    def on_screen(self) -> set[int]:
        """Pids of Inventors with a visible main window, from the window list alone."""
        import win32gui
        import win32process
        inv, out = winproc.inventor_pids(), set()

        def see(h, _):
            if win32gui.IsWindowVisible(h) and win32gui.GetClassName(h).startswith("AfxMDIFrame"):
                p = win32process.GetWindowThreadProcessId(h)[1]
                if p in inv:
                    out.add(p)
        win32gui.EnumWindows(see, None)
        return out

    def running(self):
        """(app, pid, visible) of every Inventor in the running object table.

        All instances register under one name and Windows hands out the first, so an instance can be out of reach
        while another one runs. attach_owner then says so instead of taking the wrong one.
        """
        rot, ctx = self.com.GetRunningObjectTable(), self.com.CreateBindCtx(0)
        seen = {}
        for mon in rot:
            try:
                name = mon.GetDisplayName(ctx, None)
            except Exception:
                continue
            up = name.upper()
            is_app = self.CLSID in up
            if not is_app and not up.endswith((".IPT", ".IAM", ".IDW", ".DWG", ".IPN")):
                continue
            try:
                obj = self._dynamic(rot.GetObject(mon).QueryInterface(self.com.IID_IDispatch))
                app = obj if is_app else self._dynamic(obj.Parent)
                pid = self.pid_of(app)
                seen.setdefault(pid, (app, pid, bool(app.Visible)))
            except Exception:
                continue
        if not seen:
            try:
                app = self._dynamic(self.client.GetActiveObject("Inventor.Application"))
                pid = self.pid_of(app)
                seen[pid] = (app, pid, bool(app.Visible))
            except Exception:
                pass
        return list(seen.values())


def attach_owner(com, want_pid: int = 0):
    """The visible running Inventor. Never starts one, never picks one of several."""
    found = com.running()
    shown = com.on_screen()
    hidden_by = sorted(f[1] for f in found if not f[2])
    lost = shown - {f[1] for f in found}
    if lost and (not want_pid or want_pid in lost) and not any(f[2] for f in found):
        raise ToolError("not_reachable", f"The visible Inventor {sorted(lost)} cannot be reached: Windows hands out hidden instance {hidden_by} "
                        "instead, because it registered first. Try again when that one has ended. Nothing was started or changed.")
    vis = [f for f in found if f[2]]
    if want_pid:
        hit = [f for f in found if f[1] == want_pid]
        if not hit:
            raise ToolError("not_found", f"No Inventor with pid {want_pid} can be reached. Reachable: "
                            f"{[f[1] for f in found] or 'none'}. Nothing was started.")
        return hit[0][:2]
    if not vis:
        hidden = sorted(winproc.inventor_pids())
        raise ToolError("not_found", "No visible Inventor is running"
                        + (f" (hidden or unreachable ones: {hidden}, left alone)" if hidden else "")
                        + ". Nothing was started. Ask the owner to open Inventor, or use session(action='open') for a private one.")
    if len(vis) > 1:
        raise ToolError("ambiguous", f"{len(vis)} visible Inventors: pids {[f[1] for f in vis]}. Name one with pid=.")
    return vis[0][:2]


class Worker:
    def __init__(self, cfg: dict, out):
        self.cfg, self.out = cfg, out
        self.q: queue.Queue = queue.Queue()
        self.lock = threading.Lock()
        self.closing = False
        self.in_op = False
        self.closed_reports: list[str] = []

    def send(self, obj: dict) -> None:
        with self.lock:
            self.out.write(json.dumps(obj, ensure_ascii=True, default=str) + "\n")
            self.out.flush()

    # ---------- threads ----------

    def reader(self, stream) -> None:
        for line in stream:
            if not line.strip():
                continue
            req = json.loads(line)
            if req["op"] == "_where":  # answered here: the main thread is busy or hangs
                self.send({"event": "where", "text": self.where()})
            else:
                self.q.put(req)
        self.closing = True
        self.q.put(None)
        time.sleep(float(self.cfg.get("exit_wait_s", 40)))
        self.force_end()  # the main thread hangs in a COM call
        os._exit(3)

    @staticmethod
    def where() -> str:
        """The code lines the main thread is in, innermost last."""
        fr = sys._current_frames().get(threading.main_thread().ident)
        st = traceback.extract_stack(fr)[-6:]
        return " > ".join(f"{os.path.basename(f.filename)}:{f.lineno} {f.name}" for f in st)

    def force_end(self) -> None:
        if C.kind == "private" and C.pid:
            winproc.terminate(C.pid, C.born)
            winproc.close_crash_reports(C.pid)

    def watch(self) -> None:
        """Private instance only: nothing of it may sit on the owner's screen. Crash reports are ended; any other window is
        hidden and reported, because the call that opened it now waits for an answer that nobody can give."""
        k = 0
        while not self.closing:
            time.sleep(0.25)
            k += 1
            if not C.pid:
                continue
            if k % 6 == 0:
                self.closed_reports += winproc.close_crash_reports(C.pid)
            for title in self.com.windows(C.pid):
                self.send({"event": "dialog", "title": title, "in_call": self.in_op})

    # ---------- life cycle ----------

    def start(self, com) -> None:
        cfg = self.cfg
        self.com = com
        C.name, C.kind, C.dir = cfg["name"], cfg["kind"], cfg["dir"]
        os.makedirs(C.dir, exist_ok=True)
        if C.kind == "private":
            C.app, C.pid = com.start()
            C.born = winproc.created(C.pid)
            self.send({"event": "started", "pid": C.pid, "born": C.born})
            winproc.tie_to_me(C.pid)
            C.app.Visible = False
            C.app.SilentOperation = True
            threading.Thread(target=self.watch, daemon=True).start()
            end = time.time() + 120
            while not C.app.Ready and time.time() < end:  # add-ins still load: a document call now can hang for good
                time.sleep(0.3)
            if not cfg.get("keep_vault"):
                com.leave_vault(C.app)
            winproc.limit_cpu(C.pid, int(cfg.get("cpu_cores", 0)))
        else:
            C.app, C.pid = attach_owner(com, int(cfg.get("pid", 0)))
            C.born = winproc.created(C.pid)
        registry.load()
        from . import inventor_api
        C.inv = inventor_api.InventorConnection()
        C.inv._app = C.app
        try:
            ver = C.app.SoftwareVersion.DisplayVersion
        except Exception:
            ver = "?"
        self.send({"event": "ready", "pid": C.pid, "born": C.born, "version": ver})

    def verify(self) -> None:
        """The pinned Inventor is still there. Never look for another one."""
        if not winproc.alive(C.pid, C.born):
            raise ToolError("inventor_gone", self.gone_text())

    def gone_text(self) -> str:
        last = ", ".join(list(safety.recent)[-5:])
        what = "The owner's Inventor" if C.kind == "owner" else "This session's private Inventor"
        text = f"{what} (pid {C.pid}) is no longer running (RPC server unavailable)."
        if self.in_op and last:
            text += f" Last API members used: {last}. If one of them caused it, record it with blocklist(action='add')."
        if self.closed_reports:
            text += " Its crash report window was closed."
        return text + f" No other Inventor was touched or started. Restart with session(action='restart', name='{C.name}')."

    def cleanup(self, recover: bool = True) -> list[str]:
        """Close documents and quit the private Inventor. Unsaved documents are kept as recovery copies."""
        saved: list[str] = []
        if C.kind != "private" or not C.pid:
            C.app = None
            return saved
        try:
            if winproc.alive(C.pid, C.born):
                docs = C.app.Documents
                for i in range(docs.Count, 0, -1):
                    try:
                        d = docs.Item(i)
                        if recover and d.Dirty and d.DocumentType in (12290, 12291):
                            ext = ".ipt" if d.DocumentType == 12290 else ".iam"
                            name = os.path.splitext(os.path.basename(d.DisplayName))[0]
                            p = C.path("recovered", f"{name}_{time.strftime('%m%d_%H%M%S')}{ext}")
                            d.SaveAs(p, True)
                            saved.append(p)
                    except Exception:
                        pass
                try:
                    C.app.Documents.CloseAll(False)
                except Exception:
                    pass
                C.app.Quit()
        except Exception:
            pass
        C.app = C.inv = None
        C.ns.clear()
        end = time.time() + 20
        while winproc.alive(C.pid, C.born) and time.time() < end:
            time.sleep(0.3)
        self.force_end()
        return saved

    # ---------- requests ----------

    def handle(self, req: dict) -> dict:
        t0 = time.time()
        C.notes = []
        C.depth = 0
        C.emit = lambda text: self.send({"event": "progress", "id": req["id"], "text": text})
        err = None
        try:
            self.verify()
            name = req["op"]
            self.in_op = True
            if name == "_info":
                res = self.info()
            elif name == "_unlock":
                C.unlocked = bool(req["args"].get("on", True))
                res = f"owner session {'UNLOCKED for writes' if C.unlocked else 'read-only again'}"
            elif name == "_reload":
                res = self.reload()
            else:
                res = self.run(name, req)
            if C.notes and isinstance(res, str):
                res += "\n" + "\n".join(C.notes)
            elif C.notes and isinstance(res, dict):
                res["notes"] = C.notes
            return {"id": req["id"], "ok": True, "result": res, "s": round(time.time() - t0, 2)}
        except ToolError as e:
            err = {"kind": e.kind, "message": " ".join([str(e), *getattr(e, "__notes__", [])])}
        except Exception as e:
            traceback.print_exc(file=sys.stderr)
            dead = core.is_gone(e)
            if not dead and hasattr(e, "hresult"):
                time.sleep(0.2)
                dead = not winproc.alive(C.pid, C.born)
            if dead:
                time.sleep(1.0)  # let the crash reporter appear so that it can be closed
                self.closed_reports += winproc.close_crash_reports(C.pid) if C.kind == "private" else []
                err = {"kind": "inventor_gone", "message": self.gone_text()}
            elif core.is_busy(e):
                err = {"kind": "inventor_busy", "message": "Inventor is busy, often because a window waits for an answer. Try again later."}
            else:
                text = core.describe(e)
                err = {"kind": "failed", "message": "; ".join([text, *getattr(e, "__notes__", [])])}
        finally:
            self.in_op = False
        return {"id": req["id"], "ok": False, "error": err, "s": round(time.time() - t0, 2)}

    def run(self, name: str, req: dict):
        o = core.OPS.get(name)
        for k in range(3):
            try:
                return core.run_op(name, req.get("args") or {}, req.get("guard", ""), bool(req.get("unlock")))
            except Exception as e:
                # a read that Inventor turned away because it was busy is safe to repeat
                if k < 2 and core.is_busy(e) and o is not None and not o.write:
                    time.sleep(1.5)
                    continue
                raise

    def info(self) -> dict:
        docs = []
        ds = C.app.Documents
        act = C.app.ActiveDocument
        an = act.DisplayName if act is not None else None
        for i in range(1, ds.Count + 1):
            d = ds.Item(i)
            p = d.FullFileName
            docs.append({"name": d.DisplayName, "path": p, "active": d.DisplayName == an, "unsaved": bool(d.Dirty),
                         **({"copy_of": C.copies[p]} if p in C.copies else {})})
        return {"pid": C.pid, "documents": docs, "unlocked": C.unlocked if C.kind == "owner" else True}

    def reload(self) -> str:
        """Load the edited modules from disk again; the connection stays."""
        done = registry.load(reload=True)
        C.inv = sys.modules[f"{__package__}.inventor_api"].InventorConnection()
        C.inv._app = C.app
        C.ns.clear()
        return f"reloaded {', '.join(done)} (connection preserved, execute_python variables cleared)"

    def loop(self) -> None:
        idle = float(self.cfg.get("idle_s", 1800))
        while True:
            try:
                req = self.q.get(timeout=idle)
            except queue.Empty:
                self.closing = True
                self.send({"event": "closed", "reason": f"idle for {idle / 60:.0f} min", "recovered": self.cleanup()})
                return
            if req is None:
                self.cleanup()
                return
            if req["op"] == "_close":
                self.closing = True
                saved = self.cleanup(recover=not req["args"].get("discard", False))
                self.send({"id": req["id"], "ok": True, "result": {"recovered": saved}})
                return
            self.send(self.handle(req))


def main() -> None:
    proto = os.fdopen(os.dup(1), "w", encoding="utf-8")
    os.dup2(2, 1)  # stray prints of libraries must not break the protocol
    sys.stdout = sys.stderr
    # The protocol gets its own handle and fd 0 becomes NUL. A DLL that looks at stdin while the reader thread waits
    # on it (numpy, scipy) would otherwise wait forever, and child processes would inherit the protocol pipe.
    inp = os.fdopen(os.dup(0), "r", encoding="utf-8")
    nul = os.open(os.devnull, os.O_RDONLY)
    os.dup2(nul, 0)
    os.close(nul)
    cfg = json.loads(inp.readline())
    w = Worker(cfg, proto)
    threading.Thread(target=w.reader, args=(inp,), daemon=True).start()
    try:
        if cfg.get("com"):
            mod, cls = cfg["com"].split(":")
            com = getattr(importlib.import_module(mod), cls)()
        else:
            com = RealCom()
        safety.install_runtime_guard()
        w.start(com)
    except Exception as e:
        traceback.print_exc(file=sys.stderr)
        kind = e.kind if isinstance(e, ToolError) else "failed"
        w.closing = True
        w.cleanup(recover=False)
        w.send({"event": "failed", "error": {"kind": kind, "message": str(e) if isinstance(e, ToolError) else core.describe(e)}})
        os._exit(2)
    w.loop()
    sys.stderr.flush()
    os._exit(0)


if __name__ == "__main__":
    main()
