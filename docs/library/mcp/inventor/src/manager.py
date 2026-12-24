"""Sessions and jobs, seen from the MCP server process. No COM here.

Each session is one worker process (src.worker) that owns one Inventor. The manager sends requests, applies the
time limit, and ends only processes whose (pid, creation time) it was told by its own worker. A register file lets
the next server end private instances that a killed server left behind.
"""

import json
import os
import re
import subprocess
import sys
import threading
import time
from concurrent.futures import Future, TimeoutError as FutureTimeout

from . import winproc
from .safety import ToolError, home

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))


def _env_num(name: str, default: float) -> float:
    try:
        return float(os.environ.get(name, default))
    except ValueError:
        return default


class Session:
    def __init__(self, name: str, kind: str, cfg: dict):
        self.name, self.kind, self.cfg = name, kind, cfg
        self.state = "starting"      # starting | ready | dead | closed
        self.pid = self.born = 0
        self.version = ""
        self.why = ""                # why it is dead or closed
        self.busy = ""               # what runs now
        self.since = 0.0
        self.progress = ""
        self.late = None             # answer that came after the time limit
        self.lock = threading.Lock()
        self.pending: dict[int, Future] = {}
        self.timed_out: set[int] = set()
        self.ready: Future = Future()
        self.proc: subprocess.Popen | None = None
        self.log = ""
        self.where = ""
        self.dialog = ""             # title of a window that waits for an answer
        self.job = ""


class Manager:
    def __init__(self, com: str = "", limits: dict | None = None):
        lim = limits or {}
        self.com = com or os.environ.get("INVENTOR_MCP_COM", "")
        self.timeout = lim.get("timeout", _env_num("INVENTOR_MCP_TIMEOUT_S", 120))
        self.start_timeout = lim.get("start", _env_num("INVENTOR_MCP_START_S", 300))
        self.idle = lim.get("idle", _env_num("INVENTOR_MCP_IDLE_S", 1800))
        self.exit_wait = lim.get("exit_wait", 40)
        self.cores = int(lim.get("cores", _env_num("INVENTOR_MCP_CPU_CORES", 0)))
        self.max_private = int(lim.get("max_private", _env_num("INVENTOR_MCP_MAX_PRIVATE", 3)))
        self.sessions: dict[str, Session] = {}
        self.jobs: dict[str, dict] = {}
        self._id = 0
        self._lock = threading.RLock()
        self.register = os.path.join(home(), "instances.json")
        self.born = winproc.created(os.getpid())

    # ---------- register of private instances ----------

    def _reg(self, change=None) -> list[dict]:
        with self._lock:
            items = []
            try:
                with open(self.register, encoding="utf-8") as f:
                    items = json.load(f)
            except (OSError, ValueError):
                pass
            if change:
                items = change(items)
                tmp = f"{self.register}.{os.getpid()}"
                with open(tmp, "w", encoding="utf-8") as f:
                    json.dump(items, f)
                os.replace(tmp, self.register)
            return items

    def reap(self) -> list[int]:
        """End private instances left by a server that no longer runs."""
        ended = []
        for i in self._reg():
            if not winproc.alive(i["server"], i["server_born"]) and winproc.alive(i["pid"], i["born"]):
                # its worker may still be closing it properly
                if i.get("worker") and winproc.alive(i["worker"], i.get("worker_born", 0)):
                    continue
                if winproc.terminate(i["pid"], i["born"]):
                    ended.append(i["pid"])
        self._reg(lambda items: [i for i in items if winproc.alive(i["pid"], i["born"])])
        return ended

    # ---------- sessions ----------

    def open(self, name: str = "", kind: str = "private", pid: int = 0) -> Session:
        with self._lock:
            name = name or ("owner" if kind == "owner" else self._free_name())
            if not re.fullmatch(r"[A-Za-z][\w-]{0,30}", name):
                raise ToolError("bad_input", "a session name is a letter, then letters, digits, - or _")
            if (name == "owner") != (kind == "owner"):
                raise ToolError("bad_input", "the name 'owner' is only for the owner's visible Inventor (use connect)")
            old = self.sessions.get(name)
            if old and old.state in ("ready", "starting"):
                if kind == "owner":
                    return old
                raise ToolError("exists", f"session '{name}' is open already ({old.state})")
            private = [s for s in self.sessions.values() if s.kind == "private" and s.state in ("ready", "starting")]
            if kind == "private" and len(private) >= self.max_private:
                raise ToolError("limit", f"{len(private)} private sessions are open: {[s.name for s in private]}. Close one first.")
            s = Session(name, kind, {
                "name": name, "kind": kind, "pid": pid, "idle_s": self.idle, "exit_wait_s": self.exit_wait, "cpu_cores": self.cores, "keep_vault": os.environ.get("INVENTOR_MCP_KEEP_VAULT") == "1", "com": self.com,
                "dir": os.path.join(home(), "sessions", f"{name}_{time.strftime('%Y%m%d_%H%M%S')}"),
            })
            self.sessions[name] = s
        self._launch(s)
        return s

    def _free_name(self) -> str:
        k = 1
        while f"p{k}" in self.sessions and self.sessions[f"p{k}"].state in ("ready", "starting"):
            k += 1
        return f"p{k}"

    def _launch(self, s: Session) -> None:
        os.makedirs(s.cfg["dir"], exist_ok=True)
        s.log = os.path.join(s.cfg["dir"], "worker.log")
        env = dict(os.environ, PYTHONUTF8="1", OMP_NUM_THREADS="1", OPENBLAS_NUM_THREADS="1", PYTHONPATH=ROOT)
        with open(s.log, "a", encoding="utf-8") as log:
            # CREATE_NEW_PROCESS_GROUP: a Ctrl+C at the server must not end the worker before it closed its Inventor
            s.proc = subprocess.Popen(
                [sys.executable, "-u", "-m", "src.worker"], cwd=ROOT, env=env, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                stderr=log, text=True, encoding="utf-8",
                creationflags=subprocess.CREATE_NO_WINDOW | subprocess.CREATE_NEW_PROCESS_GROUP)
        s.proc.stdin.write(json.dumps(s.cfg) + "\n")
        s.proc.stdin.flush()
        threading.Thread(target=self._read, args=(s, s.proc), daemon=True).start()
        try:
            err = s.ready.result(self.start_timeout)
        except FutureTimeout:
            self._kill(s, f"did not start within {self.start_timeout:.0f} s")
            raise ToolError("start_failed", f"Session '{s.name}' did not start within {self.start_timeout:.0f} s. Log: {s.log}") from None
        if err:
            s.state, s.why = "dead", err["message"]
            raise ToolError(err["kind"], err["message"])

    def _read(self, s: Session, proc: subprocess.Popen) -> None:
        for line in proc.stdout:
            try:
                m = json.loads(line)
            except ValueError:
                continue
            ev = m.get("event")
            if ev == "started":
                s.pid, s.born = m["pid"], m["born"]
                rec = {"pid": s.pid, "born": s.born, "session": s.name, "server": os.getpid(), "server_born": self.born,
                       "worker": proc.pid, "worker_born": winproc.created(proc.pid)}
                self._reg(lambda items: items + [rec])
            elif ev == "ready":
                s.pid, s.born, s.version, s.state = m["pid"], m["born"], m["version"], "ready"
                s.ready.set_result(None)
            elif ev == "failed":
                s.state = "dead"
                if not s.ready.done():
                    s.ready.set_result(m["error"])
            elif ev == "progress":
                s.progress = m["text"]
            elif ev == "dialog":
                s.dialog = m["title"]
                for n, fut in list(s.pending.items()):
                    if m["in_call"] and not fut.done():
                        s.timed_out.add(n)
                        fut.set_result({"ok": False, "error": {"kind": "dialog", "message": self._dialog_text(s)}})
            elif ev == "where":
                s.where = m["text"]
            elif ev == "closed":
                s.state, s.why = "closed", m["reason"]
                if m.get("recovered"):
                    s.why += f"; unsaved work kept in {m['recovered']}"
            elif "id" in m:
                if m["id"] in s.timed_out:
                    s.timed_out.discard(m["id"])
                    s.late = m
                    s.busy = ""
                fut = s.pending.pop(m["id"], None)
                if not m["ok"] and m["error"]["kind"] == "inventor_gone":
                    s.state, s.why = "dead", m["error"]["message"]
                if fut and not fut.done():
                    fut.set_result(m)
        # end of the worker process
        if s.proc is not proc:
            return
        if s.state in ("ready", "starting"):
            s.state, s.why = "dead", f"its worker process ended. Log: {s.log}"
        if not s.ready.done():
            s.ready.set_result({"kind": "start_failed", "message": f"worker ended at start. Log: {s.log}"})
        for f in list(s.pending.values()):
            if not f.done():
                f.set_result({"ok": False, "error": {"kind": "worker_gone", "message": f"the worker of session '{s.name}' ended. "
                              f"Log: {s.log}. Use session(action='restart', name='{s.name}')."}})
        s.pending.clear()
        if s.kind == "private" and s.pid:
            self._reg(lambda items: [i for i in items if not (i["pid"] == s.pid and i["born"] == s.born and not winproc.alive(s.pid, s.born))])

    def pick(self, name: str = "") -> Session:
        """The named session, or the only open one. With several open the name is required, so that agents sharing
        this server never act on each other's model."""
        with self._lock:
            if name:
                s = self.sessions.get(name)
                if not s:
                    raise ToolError("no_session", f"no session '{name}'. Open: {self._open_names() or 'none'}")
            else:
                live = self._open_names()
                if len(live) > 1:
                    raise ToolError("ambiguous", f"several sessions are open, pass session= one of {live}")
                if not live:
                    dead = [f"{s.name}: {s.why}" for s in self.sessions.values()]
                    raise ToolError("no_session", "No session. session(action='open') starts a private hidden Inventor; "
                                    "connect() attaches to the owner's visible one (read-only)."
                                    + (f" Ended: {'; '.join(dead[-2:])}" if dead else ""))
                s = self.sessions[live[0]]
        if s.state != "ready":
            raise ToolError("session_" + s.state, f"session '{s.name}' is {s.state}: {s.why} "
                            f"Restart with session(action='restart', name='{s.name}').")
        return s

    def _open_names(self) -> list[str]:
        return [n for n, s in self.sessions.items() if s.state in ("ready", "starting")]

    def call(self, session: str, op: str, args: dict, timeout: float = 0, guard: str = "", unlock: bool = False, job: str = ""):
        """Send one request and wait for its answer. Past the limit the call keeps running and the session is busy."""
        s = self.pick(session)
        limit = timeout or self.timeout
        if s.job and s.job != job:
            raise ToolError("busy", f"session '{s.name}' runs job {s.job} ({s.progress or 'no progress yet'}). "
                            f"See job(action='status', id='{s.job}').")
        if not s.lock.acquire(timeout=limit):
            raise ToolError("busy", f"session '{s.name}' is busy with {s.busy}")
        try:
            if s.timed_out and s.dialog:
                raise ToolError("dialog", self._dialog_text(s))
            if s.timed_out:
                raise ToolError("busy", f"session '{s.name}' still runs {s.busy} ({time.time() - s.since:.0f} s). Wait with "
                                f"session(action='wait', name='{s.name}') or end it with action='restart'.")
            with self._lock:
                self._id += 1
                n = self._id
            fut: Future = Future()
            s.pending[n] = fut
            s.busy, s.since, s.progress, s.dialog = op, time.time(), "", ""
            try:
                s.proc.stdin.write(json.dumps({"id": n, "op": op, "args": args, "guard": guard, "unlock": unlock}) + "\n")
                s.proc.stdin.flush()
            except OSError:
                time.sleep(0.5)
                raise ToolError("session_dead", f"session '{s.name}' ended: {s.why}") from None
            try:
                m = fut.result(limit)
            except FutureTimeout:
                s.timed_out.add(n)
                s.late = None
                extra = f" Progress: {s.progress}." if s.progress else ""
                where = self._where(s)
                extra += f" It is at: {where}." if where else ""
                raise ToolError("timeout", f"{op} did not finish in {limit:.0f} s and still runs in session '{s.name}'.{extra} "
                                f"session(action='wait', name='{s.name}') waits for the answer; action='restart' ends "
                                + ("this private Inventor and starts a clean one." if s.kind == "private" else "the connection (the owner's Inventor stays).")) from None
            if n not in s.timed_out:
                s.busy = ""
        finally:
            s.lock.release()
        return self._answer(m)

    @staticmethod
    def _dialog_text(s: Session) -> str:
        return (f"{s.busy} is BLOCKED in session '{s.name}': Inventor opened the window '{s.dialog}' and waits for an answer. The window was "
                f"taken off the screen; nothing was clicked. Use session(action='restart', name='{s.name}') and a call that shows no window "
                "(for exports: export_checked).")

    @staticmethod
    def _where(s: Session) -> str:
        """Ask the worker's reader thread where the main thread is."""
        s.where = ""
        try:
            s.proc.stdin.write('{"op": "_where"}\n')
            s.proc.stdin.flush()
        except OSError:
            return ""
        end = time.time() + 2
        while not s.where and time.time() < end:
            time.sleep(0.05)
        return s.where

    @staticmethod
    def _answer(m: dict):
        if not m["ok"]:
            raise ToolError(m["error"]["kind"], m["error"]["message"])
        return m["result"]

    def wait(self, name: str, timeout: float = 0):
        s = self.pick(name)
        end = time.time() + (timeout or self.timeout)
        while s.timed_out and s.state == "ready" and time.time() < end:
            time.sleep(0.2)
        if s.late is not None:
            m, s.late = s.late, None
            return self._answer(m)
        if s.timed_out and s.dialog:
            raise ToolError("dialog", self._dialog_text(s))
        if s.timed_out:
            raise ToolError("timeout", f"{s.busy} still runs after {time.time() - s.since:.0f} s. {s.progress}")
        return "nothing is running"

    def _kill(self, s: Session, why: str) -> None:
        """Hard end: the worker, then its own private Inventor. An owner Inventor is never ended."""
        s.state, s.why = "dead", why
        if s.proc and s.proc.poll() is None:
            s.proc.kill()
            s.proc.wait(10)
        if s.kind == "private" and s.pid:
            winproc.terminate(s.pid, s.born)
            winproc.close_crash_reports(s.pid)
            self._reg(lambda items: [i for i in items if not (i["pid"] == s.pid and i["born"] == s.born)])

    def close(self, name: str, discard: bool = False) -> str:
        with self._lock:
            s = self.sessions.get(name)
        if not s:
            raise ToolError("no_session", f"no session '{name}'. Open: {self._open_names() or 'none'}")
        rec: list = []
        if s.state == "ready" and not s.timed_out and not s.busy:
            try:
                rec = self.call(name, "_close", {"discard": discard}, timeout=90, job=s.job)["recovered"]
                s.proc.wait(30)
            except (ToolError, subprocess.TimeoutExpired):
                pass
        self._kill(s, "closed")
        s.state = "closed"
        self.sessions.pop(name, None)
        what = f"private Inventor {s.pid} ended" if s.kind == "private" else "detached, the owner's Inventor keeps running"
        return f"Session '{name}' closed: {what}." + (f" Unsaved work kept in {rec}" if rec else "")

    def restart(self, name: str) -> Session:
        s = self.sessions.get(name)
        if not s:
            raise ToolError("no_session", f"no session '{name}'")
        kind, pid = s.kind, s.cfg.get("pid", 0)
        if s.state == "ready" and not s.timed_out and not s.busy:
            self.close(name)
        else:
            self._kill(s, "restarted")
            self.sessions.pop(name, None)
        return self.open(name, kind, pid if kind == "owner" else 0)

    def listing(self) -> list[dict]:
        out = []
        for s in list(self.sessions.values()):
            d = {"name": s.name, "kind": s.kind, "state": s.state, "pid": s.pid}
            if s.why:
                d["why"] = s.why
            if s.dialog and s.timed_out:
                d["blocked_by_window"] = s.dialog
            if s.busy or s.job:
                d["busy"] = f"{s.job or s.busy} {time.time() - s.since:.0f} s {s.progress}".strip()
            elif s.state == "ready":
                try:
                    d["documents"] = self.call(s.name, "_info", {}, timeout=20)["documents"]
                except ToolError as e:
                    d["why"] = str(e)
                    d["state"] = s.state
            out.append(d)
        return out

    def close_all(self) -> None:
        """At server exit. The end of stdin tells every worker to close its documents and quit; stragglers are ended."""
        live = [s for s in self.sessions.values() if s.proc and s.proc.poll() is None]
        for s in live:
            try:
                s.proc.stdin.close()
            except OSError:
                pass
        end = time.time() + 45
        for s in live:
            try:
                s.proc.wait(max(0.1, end - time.time()))
            except subprocess.TimeoutExpired:
                self._kill(s, "server exit")
        self._reg(lambda items: [i for i in items if winproc.alive(i["pid"], i["born"])])

    # ---------- jobs ----------

    def job_start(self, session: str, op: str, args: dict, guard: str = "", unlock: bool = False, timeout: float = 0) -> dict:
        s = self.pick(session)
        with self._lock:
            if s.job:
                raise ToolError("busy", f"session '{s.name}' already runs job {s.job}")
            jid = f"j{len(self.jobs) + 1}"
            j = {"id": jid, "session": s.name, "op": op, "state": "running", "t0": time.time(), "result": None, "s": 0.0}
            self.jobs[jid] = j
            s.job = jid

        def run():
            try:
                j["result"] = self.call(s.name, op, args, timeout or 4 * 3600, guard, unlock, job=jid)
                j["state"] = "done"
            except ToolError as e:
                j["result"], j["state"] = f"[{e.kind}] {e}", "failed"
            except Exception as e:  # a job must always reach an end state
                j["result"], j["state"] = f"[failed] {e}", "failed"
            finally:
                j["s"] = round(time.time() - j["t0"], 1)
                s.job = ""

        threading.Thread(target=run, daemon=True).start()
        return j

    def job_view(self, jid: str, wait: float = 0) -> dict:
        j = self.jobs.get(jid)
        if not j:
            raise ToolError("not_found", f"no job '{jid}'. Known: {list(self.jobs)}")
        end = time.time() + wait
        while j["state"] == "running" and time.time() < end:
            time.sleep(0.2)
        d = {k: j[k] for k in ("id", "session", "op", "state")}
        d["s"] = j["s"] or round(time.time() - j["t0"], 1)
        s = self.sessions.get(j["session"])
        if j["state"] == "running" and s and s.progress:
            d["progress"] = s.progress
        return d
