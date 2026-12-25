# SPDX-FileCopyrightText: 2026 jsiovn
#
# SPDX-License-Identifier: GPL-3.0-or-later

"""Running a program already on the computer, for external.py: an argument list (no shell), stdin closed, no console
window, the program's own folder as working directory, a reduced environment, a timeout and a capped output."""
import os
import subprocess
import sys
import threading
import time

_WATCH_EVERY = 0.5
_POLL = 0.05
_WINDOWS = os.name == "nt"


def _system32():
    if _WINDOWS:
        try:
            import ctypes
            buf = ctypes.create_unicode_buffer(520)
            n = ctypes.windll.kernel32.GetSystemDirectoryW(buf, len(buf))
            if 0 < n < len(buf):
                return buf.value
        except (OSError, AttributeError):
            pass
    return os.path.join(os.environ.get("SystemRoot", r"C:\Windows"), "System32")


class ToolFailed(Exception):
    """A program ended without doing its job; the next program may do better. code: its exit code, when it ended by
    itself while unpacking."""

    def __init__(self, tool_label, detail, output="", code=None):
        super().__init__("%s: %s" % (tool_label, detail))
        self.tool_label = tool_label
        self.detail = detail
        self.output = output
        self.code = code
        self.names = ()     # paths the program was asked for, which its output may repeat


def _environment():
    if _WINDOWS:
        env = {k: os.environ[k] for k in ("SystemRoot", "SystemDrive", "WINDIR", "TEMP", "TMP") if k in os.environ}
        env["PATH"] = _system32()
        return env
    return {"PATH": "/usr/bin:/bin", "LC_ALL": "en_US.UTF-8" if sys.platform == "darwin" else "C.UTF-8"}


def _windows_job(proc):
    """A job object that ends the process and every child it starts when closed or terminated."""
    try:
        import ctypes
        from ctypes import wintypes

        class Basic(ctypes.Structure):
            _fields_ = [("PerProcessUserTimeLimit", ctypes.c_int64), ("PerJobUserTimeLimit", ctypes.c_int64),
                        ("LimitFlags", wintypes.DWORD), ("MinimumWorkingSetSize", ctypes.c_size_t),
                        ("MaximumWorkingSetSize", ctypes.c_size_t), ("ActiveProcessLimit", wintypes.DWORD),
                        ("Affinity", ctypes.c_size_t), ("PriorityClass", wintypes.DWORD),
                        ("SchedulingClass", wintypes.DWORD)]

        class Extended(ctypes.Structure):
            _fields_ = [("Basic", Basic), ("Io", ctypes.c_ulonglong * 6), ("ProcessMemoryLimit", ctypes.c_size_t),
                        ("JobMemoryLimit", ctypes.c_size_t), ("PeakProcessMemoryUsed", ctypes.c_size_t),
                        ("PeakJobMemoryUsed", ctypes.c_size_t)]

        k32 = ctypes.WinDLL("kernel32", use_last_error=True)
        k32.CreateJobObjectW.restype = wintypes.HANDLE
        k32.CreateJobObjectW.argtypes = [ctypes.c_void_p, wintypes.LPCWSTR]
        k32.SetInformationJobObject.argtypes = [wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p, wintypes.DWORD]
        k32.AssignProcessToJobObject.argtypes = [wintypes.HANDLE, wintypes.HANDLE]
        k32.TerminateJobObject.argtypes = [wintypes.HANDLE, wintypes.UINT]
        k32.CloseHandle.argtypes = [wintypes.HANDLE]
        job = k32.CreateJobObjectW(None, None)
        if not job:
            return None
        info = Extended()
        info.Basic.LimitFlags = 0x2000  # JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
        if (k32.SetInformationJobObject(job, 9, ctypes.byref(info), ctypes.sizeof(info))
                and k32.AssignProcessToJobObject(job, int(proc._handle))):
            return (k32, job)
        k32.CloseHandle(job)
    except (OSError, AttributeError, ValueError):
        pass
    return None


def _kill(proc, job):
    if job is not None:
        job[0].TerminateJobObject(job[1], 1)
    elif not _WINDOWS:
        try:
            os.killpg(proc.pid, 9)
        except OSError:
            pass
    try:
        proc.kill()
    except OSError:
        pass


def run(args, timeout, cap, watch=None, overflow_fatal=False, encoding="utf-8", label=None):
    """Run a program; (exit code, stdout, stderr), each at most cap bytes, decoded with surrogateescape. stderr is
    kept apart so that a warning never reads as a listed name. watch() is called while it runs and may raise to
    stop it. On a timeout, or more output than cap when overflow_fatal, the program and its children are ended
    and ToolFailed is raised."""
    label = label or os.path.basename(args[0])
    kwargs = dict(stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                  cwd=os.path.dirname(args[0]), env=_environment(), close_fds=True)
    if _WINDOWS:
        kwargs["creationflags"] = subprocess.CREATE_NO_WINDOW
    else:
        kwargs["start_new_session"] = True
    try:
        proc = subprocess.Popen(args, **kwargs)
    except (OSError, ValueError) as e:
        raise ToolFailed(label, "could not be started (%s)" % e) from None
    # A child started before the assignment would escape the job; these programs start none.
    job = _windows_job(proc) if _WINDOWS else None
    bufs = (bytearray(), bytearray())
    overflow = threading.Event()

    def reader(stream, buf):
        while True:
            chunk = stream.read1(65536) if hasattr(stream, "read1") else stream.read(65536)
            if not chunk:
                return
            room = cap - len(buf)
            if room > 0:
                buf.extend(chunk[:room])
            if len(chunk) > room:
                overflow.set()

    threads = [threading.Thread(target=reader, args=(s, b), daemon=True) for s, b in zip((proc.stdout, proc.stderr), bufs)]
    for t in threads:
        t.start()
    deadline = time.monotonic() + max(timeout, 0.0)
    next_watch = 0.0
    reason = None
    try:
        while proc.poll() is None:
            now = time.monotonic()
            if now > deadline:
                reason = "did not finish within %d seconds" % timeout
                break
            if overflow_fatal and overflow.is_set():
                reason = "wrote more output than %d bytes" % cap
                break
            if watch is not None and now >= next_watch:
                watch()
                next_watch = now + _WATCH_EVERY
            try:
                proc.wait(_POLL)
            except subprocess.TimeoutExpired:
                pass
        if reason is not None:
            _kill(proc, job)
    except BaseException:
        _kill(proc, job)
        raise
    finally:
        try:
            proc.wait(10)
        except subprocess.TimeoutExpired:
            pass
        for t, stream in zip(threads, (proc.stdout, proc.stderr)):
            t.join(5)
            if not t.is_alive():
                stream.close()
        if job is not None:
            job[0].CloseHandle(job[1])
    out, err = (bytes(b).decode(encoding, "surrogateescape").lstrip("\ufeff") for b in bufs)
    if reason is None and overflow_fatal and overflow.is_set():
        reason = "wrote more output than %d bytes" % cap
    if reason is not None:
        raise ToolFailed(label, reason, _joined(out, err))
    return proc.returncode, out, err


def _joined(out, err):
    return "\n".join(t for t in (err, out) if t.strip())
