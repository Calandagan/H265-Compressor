"""Run ffmpeg: follow its progress, pause it, stop it."""
from __future__ import annotations

import collections
import ctypes
import subprocess
import sys
import threading
from dataclasses import dataclass
from typing import Callable

_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)
_BELOW_NORMAL = getattr(subprocess, "BELOW_NORMAL_PRIORITY_CLASS", 0)
_LINES_KEPT = 30
_CHARACTERS_KEPT = 3000


@dataclass(frozen=True)
class Progress:
    """How far ffmpeg has got, as it tells with -progress."""
    frame: int = 0
    fps: float = 0.0
    seconds: float = 0.0  # of film written so far
    size: int = 0  # bytes written so far
    dup: int = 0  # frames ffmpeg repeated
    drop: int = 0  # frames ffmpeg threw away
    speed: float = 0.0
    done: bool = False


class ToolFailed(Exception):
    """The tool ended badly; `said` is the end of what it wrote."""

    def __init__(self, code: int, said: str):
        super().__init__(f"exit code {code}: {said}")
        self.code = code
        self.said = said


class Stopped(Exception):
    """The tool was stopped because somebody asked."""


class ProgressReader:
    """Turns the key=value lines ffmpeg writes into a report per block."""

    def __init__(self) -> None:
        self._known: dict[str, str] = {}

    def feed(self, line: str) -> Progress | None:
        key, equals, value = line.strip().partition("=")
        if not equals:
            return None
        if key != "progress":
            self._known[key] = value
            return None
        known = self._known.get
        return Progress(
            frame=_int(known("frame")), fps=_float(known("fps")),
            seconds=_int(known("out_time_us")) / 1_000_000, size=_int(known("total_size")),
            dup=_int(known("dup_frames")), drop=_int(known("drop_frames")),
            speed=_float((known("speed") or "").rstrip("x")), done=value == "end")


class Control:
    """Pauses, resumes and stops whatever tool is running, from another thread."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._process: subprocess.Popen | None = None
        self._paused = False
        self._stopped = False

    @property
    def paused(self) -> bool:
        return self._paused

    @property
    def stopped(self) -> bool:
        return self._stopped

    def pause(self) -> None:
        with self._lock:
            if not self._paused:
                self._paused = True
                _suspend(self._process, True)

    def resume(self) -> None:
        with self._lock:
            if self._paused:
                self._paused = False
                _suspend(self._process, False)

    def stop(self) -> None:
        """End the running tool, and any that starts until `clear`."""
        with self._lock:
            self._stopped = True
            if self._process is not None:
                self._process.kill()

    def clear(self) -> None:
        with self._lock:
            self._stopped = False

    def attach(self, process: subprocess.Popen) -> None:
        with self._lock:
            self._process = process
            if self._stopped:
                process.kill()
            elif self._paused:
                _suspend(process, True)

    def detach(self) -> None:
        with self._lock:
            self._process = None


def run(command: list[str], cwd: str | None = None,
        on_progress: Callable[[Progress], None] | None = None, control: Control | None = None,
        low_priority: bool = False) -> Progress | None:
    """Run a tool to its end and give the last progress it told, if any.

    Raises ToolFailed when it ends badly and Stopped when it was stopped.
    """
    if control is not None and control.stopped:
        raise Stopped()
    flags = _NO_WINDOW | (_BELOW_NORMAL if low_priority else 0)
    try:
        process = subprocess.Popen(
            command, cwd=cwd, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
            stderr=subprocess.PIPE, text=True, encoding="utf-8", errors="replace",
            creationflags=flags)
    except OSError as error:
        raise ToolFailed(-1, f"{command[0]}: {error}") from None
    _tie(process)
    said: collections.deque[str] = collections.deque(maxlen=_LINES_KEPT)
    listener = threading.Thread(target=lambda: said.extend(process.stderr), daemon=True)
    listener.start()
    reader = ProgressReader()
    last = None
    try:
        if control is not None:
            control.attach(process)
        for line in process.stdout:
            report = reader.feed(line)
            if report is not None:
                last = report
                if on_progress is not None:
                    on_progress(report)
        code = process.wait()
    finally:
        if control is not None:
            control.detach()
        if process.poll() is None:
            process.kill()
            process.wait()
        listener.join(5)
        process.stdout.close()
        process.stderr.close()
    if control is not None and control.stopped:
        raise Stopped()
    if code:
        raise ToolFailed(code, "".join(said)[-_CHARACTERS_KEPT:].strip())
    return last


class _BasicLimits(ctypes.Structure):  # JOBOBJECT_BASIC_LIMIT_INFORMATION
    _fields_ = [("PerProcessUserTimeLimit", ctypes.c_int64),
                ("PerJobUserTimeLimit", ctypes.c_int64), ("LimitFlags", ctypes.c_uint32),
                ("MinimumWorkingSetSize", ctypes.c_size_t),
                ("MaximumWorkingSetSize", ctypes.c_size_t),
                ("ActiveProcessLimit", ctypes.c_uint32), ("Affinity", ctypes.c_size_t),
                ("PriorityClass", ctypes.c_uint32), ("SchedulingClass", ctypes.c_uint32)]


class _Limits(ctypes.Structure):  # JOBOBJECT_EXTENDED_LIMIT_INFORMATION
    _fields_ = [("BasicLimitInformation", _BasicLimits), ("IoInfo", ctypes.c_uint64 * 6),
                ("ProcessMemoryLimit", ctypes.c_size_t), ("JobMemoryLimit", ctypes.c_size_t),
                ("PeakProcessMemoryUsed", ctypes.c_size_t),
                ("PeakJobMemoryUsed", ctypes.c_size_t)]


_job_lock = threading.Lock()
_job: list = []  # the job of this program, once asked for: a handle, or None


def _tie(process: subprocess.Popen) -> None:
    """Make Windows end the tool when this program ends, however it ends.

    A tool left alone would go on writing its file, or stay frozen for ever if
    it was paused, with nobody to stop it. Windows ends everything in a job
    when the last handle to the job closes, and only this program holds one.
    """
    if sys.platform != "win32":
        return
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.CreateJobObjectW.restype = ctypes.c_void_p
    kernel32.CreateJobObjectW.argtypes = [ctypes.c_void_p, ctypes.c_wchar_p]
    kernel32.SetInformationJobObject.argtypes = [ctypes.c_void_p, ctypes.c_int,
                                                 ctypes.c_void_p, ctypes.c_uint32]
    kernel32.AssignProcessToJobObject.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
    with _job_lock:
        if not _job:
            extended_limits, end_all_when_closed = 9, 0x2000
            limits = _Limits()
            limits.BasicLimitInformation.LimitFlags = end_all_when_closed
            job = kernel32.CreateJobObjectW(None, None)
            if job and not kernel32.SetInformationJobObject(
                    job, extended_limits, ctypes.byref(limits), ctypes.sizeof(limits)):
                job = None
            _job.append(job)
    if _job[0]:
        # If Windows refuses, the tool runs all the same: only this care is lost.
        kernel32.AssignProcessToJobObject(_job[0], int(process._handle))  # noqa: SLF001


def _suspend(process: subprocess.Popen | None, suspend: bool) -> None:
    """Freeze or thaw every thread of a process (Windows keeps no signal for it)."""
    if process is None or process.poll() is not None or sys.platform != "win32":
        return
    ntdll = ctypes.windll.ntdll
    call = ntdll.NtSuspendProcess if suspend else ntdll.NtResumeProcess
    call.argtypes = [ctypes.c_void_p]
    call(int(process._handle))  # noqa: SLF001 - the standard library keeps the handle here


def _int(value) -> int:
    try:
        return int(value)
    except (TypeError, ValueError):
        return 0


def _float(value) -> float:
    try:
        return float(value)
    except (TypeError, ValueError):
        return 0.0
