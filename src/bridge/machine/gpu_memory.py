"""The GPU memory that each process uses, from the Windows performance counters.

The HScript command gpumem reads it from inside Houdini, and it crashed a
Houdini with a window. These counters are read from outside the process.
"""
import ctypes
import os
import re
from ctypes import wintypes

COUNTERS = {"dedicated_mb": "Dedicated Usage", "shared_mb": "Shared Usage"}
FORMAT_LARGE = 0x400   # PDH_FMT_LARGE: the value as a 64-bit integer


class _Value(ctypes.Structure):
    _fields_ = [("status", wintypes.DWORD), ("value", ctypes.c_longlong)]


class _Item(ctypes.Structure):
    _fields_ = [("name", wintypes.LPWSTR), ("value", _Value)]


def by_process() -> dict:
    """{pid: {"dedicated_mb", "shared_mb"}} for every process that holds GPU
    memory, summed over the GPUs. Empty when the counters cannot be read, or
    on a system that is not Windows."""
    if os.name != "nt":
        return {}
    pdh = ctypes.windll.pdh
    query = wintypes.HANDLE()
    if pdh.PdhOpenQueryW(None, 0, ctypes.byref(query)) != 0:
        return {}
    found = {}
    try:
        handles = {}
        for key, counter in COUNTERS.items():
            handle = wintypes.HANDLE()
            if pdh.PdhAddEnglishCounterW(query, f"\\GPU Process Memory(*)\\{counter}", 0,
                                         ctypes.byref(handle)) == 0:
                handles[key] = handle
        # These counters are gauges, so one sample holds the value.
        if pdh.PdhCollectQueryData(query) != 0:
            return {}
        for key, handle in handles.items():
            for name, value in _items(pdh, handle):
                match = re.match(r"pid_(\d+)_", name)
                if match:
                    usage = found.setdefault(int(match.group(1)), dict.fromkeys(COUNTERS, 0))
                    usage[key] += round(value / 2**20)
    finally:
        pdh.PdhCloseQuery(query)
    return found


def _items(pdh, handle) -> list:
    """Every instance of one counter, as (name, value)."""
    size, count = wintypes.DWORD(0), wintypes.DWORD(0)
    pdh.PdhGetFormattedCounterArrayW(handle, FORMAT_LARGE, ctypes.byref(size),
                                     ctypes.byref(count), None)
    if not size.value:
        return []
    buffer = (ctypes.c_byte * size.value)()
    if pdh.PdhGetFormattedCounterArrayW(handle, FORMAT_LARGE, ctypes.byref(size),
                                        ctypes.byref(count), buffer) != 0:
        return []
    items = ctypes.cast(buffer, ctypes.POINTER(_Item))
    return [(items[index].name, items[index].value.value) for index in range(count.value)]
