"""Windows process helpers used to act only on processes this server started.

A process is always identified by (pid, creation time): Windows reuses pids, so a pid alone is never
enough to end a process. No psutil: ctypes covers the few calls needed.
"""

import ctypes
import os
from ctypes import wintypes

_k32 = ctypes.WinDLL("kernel32", use_last_error=True)
_k32.OpenProcess.restype = wintypes.HANDLE
_k32.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
_k32.CloseHandle.argtypes = [wintypes.HANDLE]
_k32.GetExitCodeProcess.argtypes = [wintypes.HANDLE, ctypes.POINTER(wintypes.DWORD)]
_k32.GetProcessTimes.argtypes = [wintypes.HANDLE] + [ctypes.POINTER(wintypes.FILETIME)] * 4
_k32.TerminateProcess.argtypes = [wintypes.HANDLE, wintypes.UINT]
_k32.SetPriorityClass.argtypes = [wintypes.HANDLE, wintypes.DWORD]
_k32.SetProcessAffinityMask.argtypes = [wintypes.HANDLE, ctypes.c_size_t]
_k32.CreateToolhelp32Snapshot.restype = wintypes.HANDLE
_k32.CreateToolhelp32Snapshot.argtypes = [wintypes.DWORD, wintypes.DWORD]
_k32.WaitForSingleObject.argtypes = [wintypes.HANDLE, wintypes.DWORD]

_QUERY, _TERMINATE, _SET, _SYNC = 0x1000, 0x0001, 0x0200, 0x00100000
_BELOW_NORMAL = 0x4000

# Autodesk crash report programs. They are ended only when their parent is a pid we started.
CRASH_REPORTERS = {"senddmp.exe", "cer_dialog.exe", "cer_service.exe", "dialogprocess.exe", "werfault.exe"}


class _ENTRY(ctypes.Structure):
    _fields_ = [
        ("dwSize", wintypes.DWORD), ("cntUsage", wintypes.DWORD), ("th32ProcessID", wintypes.DWORD),
        ("th32DefaultHeapID", ctypes.c_size_t), ("th32ModuleID", wintypes.DWORD), ("cntThreads", wintypes.DWORD),
        ("th32ParentProcessID", wintypes.DWORD), ("pcPriClassBase", wintypes.LONG), ("dwFlags", wintypes.DWORD),
        ("szExeFile", wintypes.WCHAR * 260),
    ]


_k32.Process32FirstW.argtypes = [wintypes.HANDLE, ctypes.POINTER(_ENTRY)]
_k32.Process32NextW.argtypes = [wintypes.HANDLE, ctypes.POINTER(_ENTRY)]


def processes() -> list[tuple[int, int, str]]:
    """(pid, parent pid, exe name in lower case) of every process."""
    snap = _k32.CreateToolhelp32Snapshot(2, 0)
    out, e = [], _ENTRY()
    e.dwSize = ctypes.sizeof(_ENTRY)
    try:
        ok = _k32.Process32FirstW(snap, ctypes.byref(e))
        while ok:
            out.append((e.th32ProcessID, e.th32ParentProcessID, e.szExeFile.lower()))
            ok = _k32.Process32NextW(snap, ctypes.byref(e))
    finally:
        _k32.CloseHandle(snap)
    return out


def inventor_pids() -> set[int]:
    return {p for p, _, n in processes() if n == "inventor.exe"}


def created(pid: int) -> int:
    """Creation time of a running process (100 ns units), 0 when it does not run."""
    h = _k32.OpenProcess(_QUERY, False, pid)
    if not h:
        return 0
    try:
        code = wintypes.DWORD()
        if not _k32.GetExitCodeProcess(h, ctypes.byref(code)) or code.value != 259:
            return 0
        t = [wintypes.FILETIME() for _ in range(4)]
        if not _k32.GetProcessTimes(h, *(ctypes.byref(x) for x in t)):
            return 0
        return (t[0].dwHighDateTime << 32) | t[0].dwLowDateTime
    finally:
        _k32.CloseHandle(h)


def alive(pid: int, born: int = 0) -> bool:
    """True if pid runs and, when born is given, is still the same process."""
    c = created(pid)
    return bool(c) and (not born or c == born)


def terminate(pid: int, born: int) -> bool:
    """End exactly the process (pid, born). born is required; pid 0 and this process are refused."""
    if not born or pid in (0, os.getpid()) or not alive(pid, born):
        return False
    h = _k32.OpenProcess(_TERMINATE | _SYNC, False, pid)
    if not h:
        return False
    try:
        ok = bool(_k32.TerminateProcess(h, 1))
        _k32.WaitForSingleObject(h, 5000)
        return ok
    finally:
        _k32.CloseHandle(h)


class _BASIC(ctypes.Structure):
    _fields_ = [("PerProcessUserTimeLimit", ctypes.c_int64), ("PerJobUserTimeLimit", ctypes.c_int64), ("LimitFlags", wintypes.DWORD),
                ("MinimumWorkingSetSize", ctypes.c_size_t), ("MaximumWorkingSetSize", ctypes.c_size_t), ("ActiveProcessLimit", wintypes.DWORD),
                ("Affinity", ctypes.c_size_t), ("PriorityClass", wintypes.DWORD), ("SchedulingClass", wintypes.DWORD)]


class _EXT(ctypes.Structure):
    _fields_ = [("Basic", _BASIC), ("Io", ctypes.c_uint64 * 6), ("ProcessMemoryLimit", ctypes.c_size_t), ("JobMemoryLimit", ctypes.c_size_t),
                ("PeakProcessMemoryUsed", ctypes.c_size_t), ("PeakJobMemoryUsed", ctypes.c_size_t)]


_k32.CreateJobObjectW.restype = wintypes.HANDLE
_k32.CreateJobObjectW.argtypes = [ctypes.c_void_p, wintypes.LPCWSTR]
_k32.SetInformationJobObject.argtypes = [wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p, wintypes.DWORD]
_k32.AssignProcessToJobObject.argtypes = [wintypes.HANDLE, wintypes.HANDLE]


def tie_to_me(pid: int) -> bool:
    """Windows ends pid (and what it starts, such as a crash report) as soon as this process ends, however it ends."""
    h = _k32.OpenProcess(_TERMINATE | 0x0100, False, pid)
    if not h:
        return False
    try:
        job = _k32.CreateJobObjectW(None, None)  # the handle is kept open on purpose: closing it ends the process
        x = _EXT()
        x.Basic.LimitFlags = 0x2000  # JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
        return bool(_k32.SetInformationJobObject(job, 9, ctypes.byref(x), ctypes.sizeof(x))) and bool(_k32.AssignProcessToJobObject(job, h))
    finally:
        _k32.CloseHandle(h)


def limit_cpu(pid: int, cores: int = 0) -> None:
    """Below normal priority, and at most `cores` CPU cores when cores > 0 (the last ones)."""
    h = _k32.OpenProcess(_SET | _QUERY, False, pid)
    if not h:
        return
    try:
        _k32.SetPriorityClass(h, _BELOW_NORMAL)
        n = os.cpu_count() or 1
        cores = max(cores, 2) if cores > 0 else 0  # on one core Inventor's own threads can starve each other
        if 0 < cores < n and n <= 64:
            _k32.SetProcessAffinityMask(h, ((1 << cores) - 1) << (n - cores))
    finally:
        _k32.CloseHandle(h)


class DialogWatch:
    """Keeps dialogs of a private hidden instance off the owner's screen and tells which of them wait for an answer.

    A dialog has the standard dialog class, or a caption and a title; Inventor's untitled helper windows are left alone.
    Every dialog is hidden at once. Nothing is clicked. It counts as waiting when it stays open with the same title for
    `modal_s` while the main window is disabled or it is a standard dialog, or for `any_s` in any case. A progress
    window changes its title or goes away, so it is only hidden.
    """

    def __init__(self, pid: int, modal_s: float = 4, any_s: float = 30):
        self.pid, self.modal_s, self.any_s = pid, modal_s, any_s
        self.seen: dict[int, list] = {}  # window -> [title, since, standard dialog, reported]

    def tick(self, now: float) -> list[str]:
        import win32gui
        import win32process
        main_off = []

        def see(h, _):
            try:
                if win32process.GetWindowThreadProcessId(h)[1] != self.pid:
                    return
                cls, title = win32gui.GetClassName(h), win32gui.GetWindowText(h)
                if cls.startswith("AfxMDIFrame"):
                    if not win32gui.IsWindowEnabled(h):
                        main_off.append(h)
                    return
                if not win32gui.IsWindowVisible(h):
                    return
                x0, y0, x1, y1 = win32gui.GetWindowRect(h)
                caption = win32gui.GetWindowLong(h, -16) & 0x00C00000 == 0x00C00000  # WS_CAPTION
                if x1 - x0 > 1 and y1 - y0 > 1 and (cls == "#32770" or (title and caption)):
                    win32gui.ShowWindow(h, 0)
                    self.seen.setdefault(h, [title, now, cls == "#32770", False])
            except Exception:
                pass  # the window closed meanwhile

        win32gui.EnumWindows(see, None)
        out = []
        for h, w in list(self.seen.items()):
            if not win32gui.IsWindow(h):
                del self.seen[h]
                continue
            t = win32gui.GetWindowText(h)
            if t != w[0]:
                w[0], w[1] = t, now
            age = now - w[1]
            if not w[3] and (age >= self.any_s or (age >= self.modal_s and (w[2] or main_off))):
                w[3] = True
                out.append(t or "untitled dialog")
        return out


def close_crash_reports(inventor_pid: int) -> list[str]:
    """End crash report programs whose parent is inventor_pid (an instance we started). Returns their names."""
    done = []
    for pid, parent, name in processes():
        if parent == inventor_pid and name in CRASH_REPORTERS and terminate(pid, created(pid)):
            done.append(name)
    return done
