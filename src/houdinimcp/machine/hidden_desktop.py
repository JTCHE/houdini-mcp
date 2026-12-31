"""Start a program with windows that nobody sees, on a Windows desktop of its own.

A window there has the GPU and draws as usual, but it never shows on the screen
of the user and never takes the focus: each desktop has its own foreground.
Nobody can close such a window by hand, so the program ends with its starter.
"""
import ctypes
import os
import subprocess
from ctypes import wintypes

AVAILABLE = os.name == "nt"
NAME = "HoudiniMCP"
GENERIC_ALL = 0x10000000
CREATE_UNICODE_ENVIRONMENT = 0x00000400
CREATE_SUSPENDED = 0x00000004
STILL_ACTIVE = 259
EXTENDED_LIMITS = 9
# KILL_ON_JOB_CLOSE, and SILENT_BREAKAWAY_OK: a render that the program starts
# goes on without it.
JOB_LIMITS = 0x2000 | 0x1000


class _StartupInfo(ctypes.Structure):
    _fields_ = [("size", wintypes.DWORD), ("reserved", wintypes.LPWSTR),
                ("desktop", wintypes.LPWSTR), ("title", wintypes.LPWSTR),
                ("numbers", wintypes.DWORD * 8), ("show_window", wintypes.WORD),
                ("reserved_size", wintypes.WORD), ("reserved_bytes", ctypes.c_void_p),
                ("standard_handles", wintypes.HANDLE * 3)]


class _ProcessInformation(ctypes.Structure):
    _fields_ = [("process", wintypes.HANDLE), ("thread", wintypes.HANDLE),
                ("process_id", wintypes.DWORD), ("thread_id", wintypes.DWORD)]


class _JobLimits(ctypes.Structure):
    _fields_ = [("process_time", ctypes.c_int64), ("job_time", ctypes.c_int64),
                ("flags", wintypes.DWORD), ("smallest_set", ctypes.c_size_t),
                ("largest_set", ctypes.c_size_t), ("process_count", wintypes.DWORD),
                ("affinity", ctypes.c_size_t), ("priority", wintypes.DWORD),
                ("scheduling", wintypes.DWORD), ("counters", ctypes.c_uint64 * 6),
                ("memory", ctypes.c_size_t * 4)]


def _windows():
    """user32 and kernel32. A handle is a pointer, and the default type cuts it."""
    user32 = ctypes.WinDLL("user32", use_last_error=True)
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    user32.CreateDesktopW.restype = wintypes.HANDLE
    kernel32.CreateJobObjectW.restype = wintypes.HANDLE
    return user32, kernel32


class HiddenProcess:
    """The part of subprocess.Popen that the callers read."""
    stdout = None

    def __init__(self, process, job, desktop, process_id):
        self.process = process
        self.job = job
        # Windows drops a desktop that nobody holds, also while the program
        # still loads: it then stops with STATUS_DLL_INIT_FAILED.
        self.desktop = desktop
        self.pid = process_id
        self.code = None

    def poll(self):
        if self.code is None:
            code = wintypes.DWORD()
            _windows()[1].GetExitCodeProcess(wintypes.HANDLE(self.process), ctypes.byref(code))
            if code.value != STILL_ACTIVE:
                self.code = code.value
        return self.code

    def close(self):
        """End the program when it still runs, and give the handles back."""
        self.poll()
        user32, kernel32 = _windows()
        for handle in (self.job, self.process):
            kernel32.CloseHandle(wintypes.HANDLE(handle))
        user32.CloseDesktop(wintypes.HANDLE(self.desktop))
        if self.code is None:
            self.code = 1


def start(command: list, environment: dict) -> HiddenProcess:
    """Start `command` on the hidden desktop."""
    user32, kernel32 = _windows()

    def checked(result):
        if not result:
            raise ctypes.WinError(ctypes.get_last_error())
        return result

    desktop = checked(user32.CreateDesktopW(NAME, None, None, 0, GENERIC_ALL, None))
    job = checked(kernel32.CreateJobObjectW(None, None))
    limits = _JobLimits(flags=JOB_LIMITS)
    checked(kernel32.SetInformationJobObject(wintypes.HANDLE(job), EXTENDED_LIMITS,
                                             ctypes.byref(limits), ctypes.sizeof(limits)))
    startup = _StartupInfo(desktop=f"WinSta0\\{NAME}")
    startup.size = ctypes.sizeof(startup)
    started = _ProcessInformation()
    block = "".join(f"{name}={value}\0" for name, value in sorted(
        environment.items(), key=lambda item: item[0].upper())) + "\0"
    checked(kernel32.CreateProcessW(
        command[0], ctypes.create_unicode_buffer(subprocess.list2cmdline(command)),
        None, None, False,
        CREATE_SUSPENDED | CREATE_UNICODE_ENVIRONMENT | subprocess.CREATE_NEW_PROCESS_GROUP
        | subprocess.DETACHED_PROCESS,
        ctypes.create_unicode_buffer(block, len(block) + 1), None,
        ctypes.byref(startup), ctypes.byref(started)))
    program = HiddenProcess(started.process, job, desktop, started.process_id)
    joined = kernel32.AssignProcessToJobObject(wintypes.HANDLE(job),
                                               wintypes.HANDLE(started.process))
    if not joined:
        error = ctypes.WinError(ctypes.get_last_error())
        kernel32.TerminateProcess(wintypes.HANDLE(started.process), 1)
        raise error
    kernel32.ResumeThread(wintypes.HANDLE(started.thread))
    kernel32.CloseHandle(wintypes.HANDLE(started.thread))
    return program
